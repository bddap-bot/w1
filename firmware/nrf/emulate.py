"""Run the D2 Thumb clock on a Cortex-M4 with scripted nRF52840 responses."""
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC, Uc
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_CPU_ARM_CORTEX_M4


RTC = 0x40024000
SPI = 0x40023000
TWIM = 0x40003000
ADC = 0x40007000
PPI = 0x4001f000
TIMER3 = 0x4001a000
GPIOTE = 0x40006000
KEYS = 0x50000810
MASK = 0xffffff
P0, P1 = 0x50000000, 0x50000300
# Physical D4 cathodes in package pin order (2, 3, 4).
CATHODES = [(P0, 24, 'red'), (P1, 8, 'blue'), (P1, 0, 'green')]


class Machine:
    def __init__(self, image, poison, fitted=True):
        self.fitted = fitted
        self.sensors = None
        self.divider = False
        self.short_spi = False
        self.short_line = False
        self.rgb_events = []
        self.samples = 0
        self.adc_code = 1792 if fitted else 0
        self.screen = [bytes([255]*16)]*128
        self.wire = bytearray()
        self.selected_at = None
        self.pulses = []
        self.capture_skew = 0
        self.timer_powered = False
        self.rtc2_ready = False
        self.motion = bytearray(64)
        self.motion[0x0f] = 0x33
        self.motion_fault = None
        self.converter = None
        self.motion_writes = []
        self.motion_reads = []
        self.edges = 0
        self.cpu = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        u.mem_map(0, 0x100000, UC_PROT_READ | UC_PROT_EXEC)
        u.mem_map(0x10001000, 4096, UC_PROT_READ)
        u.mem_map(0x20000000, 0x40000)
        u.mem_map(0x40000000, 0x25000)
        u.mem_map(0x50000000, 4096)
        u.mem_map(0xe000e000, 4096)
        u.mem_write(0, image)
        u.mem_write(0x20000000, bytes([poison])*0x40000)
        for addr in (0x10001200, 0x10001204):
            self.set(addr, 18 if fitted else 0xffffffff)
        self.set(KEYS, 7 << 10)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=0x40000000, end=TWIM + 0xfff)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=ADC, end=ADC + 0xfff)
        for port in (P0, P1):
            u.hook_add(UC_HOOK_MEM_WRITE, self.gpio, port, begin=port + 0x508, end=port + 0x50f)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=PPI + 0x504, end=PPI + 0x50b)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=TIMER3, end=TIMER3+0x13)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=SPI, end=RTC + 0xfff)
        u.reg_write(UC_ARM_REG_SP, self.read(0))

    def read(self, addr):
        return int.from_bytes(self.cpu.mem_read(addr, 4), 'little')

    def set(self, addr, value):
        self.cpu.mem_write(addr, value.to_bytes(4, 'little'))

    def rgb(self):
        return [name for port, bit, name in CATHODES
                if self.read(port + 0x700 + bit*4) & 1 and not self.read(port + 0x504) & (1 << bit)]

    def lcd_size(self):
        return 20 if self.edges else 2

    def gpio(self, cpu, access, addr, size, mask, port):
        assert size == 4
        before = self.read(port + 0x504)
        output = before | mask if addr == port + 0x508 else before & ~mask
        self.set(port + 0x504, output)
        if port == P1:
            if mask & (1 << 13):
                enabled = bool(output & (1 << 13))
                if self.sensors is None:
                    assert not enabled
                else:
                    self.sensors.power(enabled)
            self.divider = bool(output & (1 << 15))
            assert not output & (1 << 14)  # IR receiver enable
        else:
            assert not output & ((1 << 21) | (1 << 23))  # IR TX and flashlight
            # The GPIO latch stays low even while GPIOTE drives the pad.
            assert not output & (1 << 8)
        for bank, bit, name in CATHODES:
            if port == bank and before & ~output & (1 << bit):
                assert self.rgb() == [name]  # old cathode released first
                self.rgb_events.append((self.edges, name))

    def scs(self, high):
        if high:
            assert self.selected_at is None
            self.selected_at = len(self.wire)
        else:
            assert self.selected_at is not None
            assert len(self.wire) - self.selected_at in (0, self.lcd_size())
            self.selected_at = None

    def pulse(self, cpu, access):
        # Consume the scheduled edges without retiring a single CPU
        # instruction. The SPI fault hooks may suppress END indefinitely.
        assert self.read(TIMER3 + 0x200) == 1 << 10
        assert self.read(TIMER3 + 0x504) == self.read(TIMER3 + 0x508) == 0
        assert self.read(TIMER3 + 0x510) == 4
        assert self.read(GPIOTE + 0x518) == 0x10803
        assert self.read(PPI + 0x500) & 30 == 30
        assert not self.read(P0 + 0x504) & 256
        assert self.read(TIMER3 + 0x54c) == 0xffff
        for i, target in enumerate((GPIOTE+0x38, SPI+0x10, GPIOTE+0x68, TIMER3+0x4c)):
            src = TIMER3 + 0x140 + i*4 if i < 3 else SPI + 0x118
            assert self.read(PPI + 0x518 + i*8) == src and not self.read(src)
            assert self.read(PPI + 0x51c + i*8) == target
            assert not self.read(PPI + 0x914 + i*4)
        rise, start, fall = (self.read(TIMER3 + 0x540 + 4*i) for i in range(3))
        end = start + 16*self.read(SPI + 0x548)
        assert 0 < rise <= start-6 and end+2 <= fall and (fall-rise)*128 < 1_000_000
        self.set(TIMER3 + 0x140, 1)
        self.scs(True)
        self.set(TIMER3 + 0x144, 1)
        self.write(cpu, access, SPI + 0x10, 4, 1, 'ppi')
        if self.read(SPI + 0x118):
            self.set(TIMER3 + 0x54c, min(fall, end+self.capture_skew))
        self.set(TIMER3 + 0x148, 1)
        self.scs(False)
        self.pulses.append((rise, start, end, fall))

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        if addr == TIMER3:
            assert value == 1 and not self.timer_powered
            self.timer_powered = True
            self.pulse(cpu, access)
        elif addr == TIMER3 + 0x10:
            assert value == 1 and not self.read(PPI + 0x500) & 30
            self.timer_powered = False
        elif addr == PPI + 0x504:
            self.set(PPI + 0x500, self.read(PPI + 0x500) | value)
        elif addr == PPI + 0x508:
            self.set(PPI + 0x500, self.read(PPI + 0x500) & ~value)
        elif addr == 0x40000000:
            self.set(0x40000100, 1)
            self.set(0x4000040c, 0x10001)
        elif addr == 0x40000008:
            assert self.read(0x40000518) == 1
            self.set(0x40000104, 1)
            self.set(0x40000418, 0x10001)
        elif addr == RTC + 4 and value == 0:
            assert self.read(0x40000418) & 0x10003 == 0x10001
            self.rtc2_ready = True
        elif addr == RTC + 0x508:
            assert self.rtc2_ready
        elif addr == RTC:
            assert self.wire == b'\x20\0'
            assert self.selected_at is None and self.read(SPI + 0x500) == 0
            assert not self.read(P0 + 0x504) & ((1 << 25) | (1 << 8) | (1 << 6) | (1 << 4))
            assert not self.read(P1 + 0x504) & (1 << 9)
            assert not self.read(RTC + 0x100)
            self.wire.clear()
            self.advance(1)
        elif addr == SPI + 0x10:
            assert data == 'ppi'
            assert not self.read(P1 + 0x504) & (1 << 13)
            assert not self.rgb()  # shut off even before a failed exit transfer
            size = self.read(SPI + 0x548)
            assert self.read(SPI + 0x500) == 7 and size == self.lcd_size()
            assert self.read(SPI + 0x524) == 0x08000000 and self.read(SPI + 0x554) == 0
            assert self.selected_at == len(self.wire) and not self.read(SPI + 0x118)
            self.wire.extend(cpu.mem_read(self.read(SPI + 0x544), size))
            short = self.short_spi or (self.short_line and size == 20)
            self.set(SPI + 0x54c, size - int(short))
            self.set(SPI + 0x118, 1)
        elif addr == ADC:
            assert self.divider and self.read(0x50000770) == 2
            assert self.read(ADC + 0x500) == 1
            assert self.read(ADC + 0x510) == 5 and self.read(ADC + 0x514) == 0
            assert self.read(ADC + 0x518) == 0x50500 and self.read(ADC + 0x5f0) == 2
            assert self.read(ADC + 0x630) == 1
            self.set(ADC + 0x100, 1)
        elif addr == ADC + 4:
            assert self.divider and self.read(ADC + 0x100) == 1
            ptr = self.read(ADC + 0x62c)
            assert 0x20000000 <= ptr <= 0x2003fffc and ptr % 4 == 0
            cpu.mem_write(ptr, self.adc_code.to_bytes(2, 'little', signed=True))
            self.set(ADC + 0x634, 1)
            self.set(ADC + 0x104, 1)
            self.samples += 1
        elif addr == ADC + 8:
            self.set(ADC + 0x114, 1)
        elif addr == TWIM + 8:
            assert self.read(TWIM + 0x588) == 0x19
            if not self.fitted:
                self.set(TWIM + 0x124, 1)
                return
            n = self.read(TWIM + 0x548)
            tx = cpu.mem_read(self.read(TWIM + 0x544), n)
            fault = self.motion_fault
            reg = tx[0] & 0x7f
            count = self.read(TWIM + 0x538)
            assert (len(tx) <= 2 and count <= 1) or tx[0] & 0x80
            rx = b''
            if n > 1:
                assert not count and reg in (0x1f, 0x20, 0x23, 0x2e, 0x3e)
                stopping = reg == 0x1f and self.motion[0x20] == 0x1f
                self.motion_writes.append(reg)
                if reg == 0x20:
                    assert not self.motion[0x2e] and not self.motion[0x3e]
                    assert self.motion[0x1f:0x26] == bytes([0,7,0,0,128,0,0])
                if stopping and fault in ('ignore once', 'ignore always'):
                    if fault == 'ignore once':
                        self.motion_fault = None
                elif not (reg == 0x3e and fault == 'automatic'):
                    if self.converter is None or self.converter.write(tx):
                        self.motion[reg:reg+n-1] = tx[1:]
                if reg == 0x20 and fault == 'lost ack':
                    # U7 enabled sampling even though TWIM reports failure.
                    self.set(TWIM + 0x124, 1)
                    return
            else:
                assert count == {0x0f:1, 0x1f:8, 0x27:1, 0x28:6, 0x2e:1, 0x3e:1}[reg]
                self.motion_reads.append(reg)
                rx = bytes(self.motion[reg:reg+count])
                if self.converter is not None:
                    rig = self.converter
                    rx = rig.read(reg, rx)
                    if reg == 0x28 and rig.fault == 'short sample' and rig.count[1] == 2:
                        count -= 1
                if reg == 0x1f and rx[1] == 0x1f:
                    if fault == 'adc':
                        rx = bytes([0x80]) + rx[1:]
                    elif fault == 'short':
                        count -= 1
            assert len(rx) == self.read(TWIM + 0x538)
            if rx:
                cpu.mem_write(self.read(TWIM + 0x534), rx)
            self.set(TWIM + 0x54c, n)
            self.set(TWIM + 0x53c, count)
            self.set(TWIM + 0x104, 1)
        elif addr == TWIM + 0x14:
            self.set(TWIM + 0x104, 1)

    def advance(self, ticks):
        assert self.read(RTC + 0x508) == 255 and self.read(RTC + 0x344) == 1
        assert self.read(PPI + 0x500) == 1 and self.read(PPI + 0x510) == RTC + 0x100
        assert self.read(PPI + 0x514) == GPIOTE and self.read(PPI + 0x910) == GPIOTE + 0x34
        assert self.read(GPIOTE + 0x510) == 0x32903 and self.read(GPIOTE + 0x514) == 0x11903
        self.set(RTC + 0x504, (self.read(RTC + 0x504) + ticks) & MASK)
        self.set(RTC + 0x100, 1)
        self.edges += ticks

    def execute(self, entry=None, limit=4_000_000):
        u = self.cpu
        u.emu_start(entry or (u.reg_read(UC_ARM_REG_PC) | 1), 0x100000, count=limit)
        pc = u.reg_read(UC_ARM_REG_PC)
        assert u.mem_read(pc - 2, 2) == b'\x30\xbf', f'no WFI at {pc:#x}'
        assert u.reg_read(UC_ARM_REG_PRIMASK) == 1

    def resume(self, entry=None):
        self.execute(entry)
        self.check_clock()

    def check_clock(self):
        assert not self.divider and self.read(ADC + 0x500) == 0
        assert all(self.read(port + 0x700 + bit*4) == 0x103 for port, bit, _ in CATHODES)
        assert self.read(0xe000e100) == 1 << 6 and self.read(0xe000e104) == 1 << 4
        assert self.read(RTC + 0x304) == 1 << 16 and self.read(GPIOTE + 0x304) == 1 << 31
        assert self.read(RTC + 0x140) == self.read(GPIOTE + 0x17c) == 0
        self.delay = (self.read(RTC + 0x540) - self.read(RTC + 0x504)) & MASK
        assert 3 <= self.delay <= 7680
        self.receive_lcd()

    def receive_lcd(self):
        """Update the panel from LCD serial bytes in either boot mode."""
        assert self.selected_at is None
        self.dirty = 0
        assert len(self.wire) % 20 == 0
        previous = -1
        for i in range(0, len(self.wire), 20):
            assert self.wire[i] == 128 and self.wire[i+18:i+20] == b'\0\0'
            x = int(f'{self.wire[i+1]:08b}'[::-1], 2) - 1
            assert previous < x < 128
            previous = x
            self.screen[x] = bytes(self.wire[i+2:i+18])
            self.dirty += 1
        self.wire.clear()

    def pixel(self, x, y):
        return not (self.screen[x][15 - y//8] & (1 << (y % 8)))

    def voltage_glyphs(self):
        # Decode the four 5x7 characters from the actual LCD wire image.
        return [[sum(self.pixel(45 + 6*k + x, 117 + y) << (4-x) for x in range(5))
                 for y in range(7)] for k in range(4)]

    def pending_wakes(self, *, keys):
        """Inject pending bits and model write-one-to-clear registers."""
        clear = {0xe000e184: 0xe000e104, 0xe000e284: 0xe000e204, RTC + 0x308: RTC + 0x304}
        self.set(0xe000e204, 16)
        assert self.read(0xe000e104) == 16 and self.read(RTC + 0x304) == 1 << 16
        if keys:
            clear.update({0xe000e180: 0xe000e100, 0xe000e280: 0xe000e200,
                          GPIOTE + 0x308: GPIOTE + 0x304})
            self.set(0xe000e200, 64)
            self.set(GPIOTE + 0x17c, 1)
            assert self.read(0xe000e100) == 64 and self.read(GPIOTE + 0x304) == 1 << 31

        def clear_bits(cpu, access, addr, size, value, data):
            target = clear[addr]
            assert size == 4
            self.set(target, self.read(target) & ~value)

        for addr in clear:
            self.cpu.hook_add(UC_HOOK_MEM_WRITE, clear_bits, begin=addr, end=addr+3)

    def check_parked(self, *, keys):
        for addr in (0xe000e104, 0xe000e204, RTC + 0x304, RTC + 0x140):
            assert not self.read(addr), hex(addr)
        if keys:
            for addr in (0xe000e100, 0xe000e200, GPIOTE + 0x304, GPIOTE + 0x17c,
                         P1 + 0x728, P1 + 0x72c, P1 + 0x730):
                assert not self.read(addr), hex(addr)
        assert not self.timer_powered and not self.read(RTC + 4)
        self.advance(128)  # RTC TICK and inversion survive the terminal fault.

    def compare(self):
        self.advance(self.delay)
        self.set(RTC + 0x140, 1)
        self.resume()

    def raw_edge(self, key):
        mask = 1 << (10 + key)
        value = self.read(KEYS) ^ mask
        assert self.read(0x50000a28 + 4*key) >> 16 == (2 if value & mask else 3)
        self.set(KEYS, value)
        self.set(GPIOTE + 0x17c, 1)
        self.resume()

    def edge(self, key):
        self.raw_edge(key)
        assert self.delay == 4
        self.compare()


class SensorRig:
    """Observe the clock's switched bus. Respond only to the three ID reads."""
    BASE = 0x40004000

    def __init__(self, u):
        self.u = u
        self.cycles = 0
        self.probes = []
        self.stops = []
        self.faults = {}
        self.busy = False
        self.stalled = False
        u.sensors = self
        u.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=self.BASE, end=self.BASE + 0xfff)

    def power(self, on):
        u = self.u
        if self.stalled:
            assert not on and self.busy and u.read(self.BASE + 0x500) == 6
        else:
            assert not self.busy and not u.read(self.BASE + 0x500)
            for offset in (0x508, 0x50c):
                assert u.read(self.BASE + offset) == 1 << 31
            for offset in (0x738, 0x740):
                assert u.read(P0 + offset) == 2
        if on:
            assert not u.rgb() and not u.divider
            assert u.read(P0 + 0x750) == 3 and not u.read(P0 + 0x504) & (1 << 20)
            assert u.read(P0 + 0x758) == 2
            self.cycles += 1
        lines = (1 << 14) | (1 << 16) if on and 'low' not in self.faults else 0
        u.set(P0 + 0x510, lines)

    def write(self, cpu, access, addr, size, value, data):
        u, base = self.u, self.BASE
        reg = addr - base
        if reg == 0x500 and value == 0:
            assert not self.busy  # never disable an unacknowledged STOP
        if reg not in (8, 0x14):
            return
        assert size == 4 and value == 1 and u.read(base + 0x500) == 6
        assert u.read(P1 + 0x504) & (1 << 13)
        address = u.read(base + 0x588)
        fault = self.faults.get(address)
        if reg == 0x14:
            assert self.busy and fault in ('nack', 'stall', 'timeout')
            self.stops.append(address)
            if fault == 'stall':
                self.stalled = True
                return
            u.set(base + 0x104, 1)
            self.busy = False
            return
        assert not self.busy
        self.busy = True
        assert u.read(base + 0x104) == u.read(base + 0x124) == 0
        assert (u.read(base + 0x508), u.read(base + 0x50c)) == (14, 16)
        assert u.read(P0 + 0x738) == u.read(P0 + 0x740) == 0x700
        assert u.read(base + 0x524) == 0x01980000 and u.read(base + 0x200) == 0x1080
        tx, rx = u.read(base + 0x544), u.read(base + 0x534)
        assert 0x20000000 <= tx <= 0x2003ffe0 and rx == tx + 16
        # U12's reserved high byte is deliberately nonzero.
        register, reply = {0x1e: (0x4f, b'\x40'), 0x5c: (0x0f, b'\xb1'),
                           0x10: (0x0c, b'\x28\xa5')}[address]
        assert u.read(base + 0x548) == 1 and cpu.mem_read(tx, 1)[0] == register
        assert u.read(base + 0x538) == len(reply)
        self.probes.append(address)
        if fault in ('nack', 'stall', 'timeout'):
            if fault != 'timeout':
                u.set(base + 0x124, 1)
            return
        if fault == 'wrong':
            reply = bytes([0xee]) + reply[1:]
        if fault == 'error':
            u.set(base + 0x124, 1)  # even with complete counts and STOPPED
        if fault == 'drop':
            u.set(P1 + 0x504, u.read(P1 + 0x504) & ~(1 << 13))
        cpu.mem_write(rx, reply)
        u.set(base + 0x54c, 1)
        u.set(base + 0x53c, len(reply) - int(fault == 'short'))
        u.set(base + 0x104, 1)
        self.busy = False


def check_glyph(u, x, y, key):
    font = {'0': '0e11111111110e', '1': '040c040404040e', '2': '0e11010204081f',
        '4': '02060a121f0202', '8': '0e11110e11110e', 'B': '1e11111e11111e',
        'E': '1f10101e10101f', '3': '1e01010e01011e', '5': '1f10101e01011e',
        '6': '0e10101e11110e', '7': '1f010204080808', '9': '0e11110f01010e',
        'X': '11110a040a1111', 'y': '11110a04040404', 'Z': '1f01020408101f',
        ' ': '00000000000000', '-': '0000001f000000',
        'Y': '00010102121408', 'N': '11110a040a1111'}
    for r, bits in enumerate(bytes.fromhex(font[key])):
        for col in range(5):
            for dx in range(2):
                for dy in range(2):
                    assert u.pixel(x+2*col+dx, y+2*r+dy) == bool(bits & (16 >> col))


class MotionRig:
    """Synthetic normal-mode converter. Never infer physical timing from this."""
    def __init__(self, machine, fault):
        self.u = machine
        self.fault = fault
        self.count = [0, 0]
        self.status = 0
        self.closed = 0
        self.polls = 0
        machine.converter = self

    def write(self, tx):
        reg = tx[0] & 0x7f
        if reg == 0x20:
            assert tx[1:] == b'\x47'
        if reg == 0x23:
            assert self.count == [6, 0] and tx[1:] == b'\x82'
            assert self.status == -1
            self.status = 0  # first conversion after the new settling delay
            assert self.u.motion[0x20:0x24] == bytes([0x47, 0, 0, 0x80])
        if reg == 0x1f and not any(tx[1:]):
            self.closed += 1
            if self.fault == 'shutdown' and self.closed == 1:
                return False
        return True

    def read(self, reg, rx):
        active = self.u.motion[0x23] == 0x82
        if reg == 0x1f and active and self.fault == 'lost mode' and self.count[1] == 6:
            return rx[:4] + b'\x80' + rx[5:]
        if reg not in (0x27, 0x28) or self.u.motion[0x20] != 0x47:
            return rx
        slot = self.count[active]
        assert self.u.motion[0x20:0x24] == bytes([0x47, 0, 0, 0x82 if active else 0x80])
        if reg == 0x27:
            self.polls += 1
            if active and self.fault == 'timeout':
                return b'\x00'
            if self.status < 0:
                self.status += 1
                return b'\x08' if active and self.fault == 'stale' else b'\x00'
            assert not self.status and slot < 6
            self.status = 1
            return b'\x88' if not slot or (active and self.fault == 'overrun') else b'\x08'
        assert self.status == 1, (self.fault, self.status, active, slot)
        self.status = -2
        self.count[active] += 1
        sample = [-100, 200, -250] if not active else [-83, -160, 0]
        if self.fault == 'limits' and active:
            sample = [-83 - (slot == 4), -160 - (slot == 3), -250]
        if self.fault == 'extremes':
            sample = [511, -512, 40] if active else [-512, 511, 5]
        if slot == 0:
            sample = [-512, 511, 511] if active else [511, -512, -512]
        return b''.join((v << 6).to_bytes(2, 'little', signed=True) for v in sample)


def check_motion_test(u):
    for key in (1, 1, 2, 2, 2):
        u.edge(key)
        u.edge(key)
    assert u.screen == [b'\xaa'*16, b'\x55'*16]*64
    good = ['  170Y', ' 3600Y', ' 2500Y']
    missing = ['-----N'] * 3
    for fault, labels in [
        (None, good), ('limits', ['  168N', ' 3602N', '   00N']),
        ('extremes', ['10230N', '10230N', '  350Y']),
        ('timeout', missing), ('stale', missing), ('overrun', missing),
        ('short sample', missing), ('lost mode', missing), ('shutdown', missing),
        ('identity', missing), (None, good),
    ]:
        rig = MotionRig(u, fault)
        u.motion[0x0f] = 0x32 if fault == 'identity' else 0x33
        u.motion_writes.clear()
        u.motion_reads.clear()
        u.edge(0)
        u.compare()  # holding the key through a minute does not start U7
        u.edge(0)
        assert u.delay == 128 and not u.motion_reads and not u.motion_writes
        u.advance(u.delay)
        u.set(RTC + 0x140, 1)
        u.execute(limit=42_000_000)
        u.check_clock()
        assert not u.read(TWIM + 0x500)
        assert not any(u.motion[0x1f:0x26]) and u.samples == 1 and not u.rgb_events
        if fault == 'identity':
            assert not u.motion_writes and u.motion_reads == [0x0f]
        else:
            assert rig.closed == 1 + (fault == 'shutdown')
            assert u.motion_reads[-1] == 0x1f
            assert rig.count[0] == 6 and rig.polls < 60
            assert rig.count[1] == {'timeout':0, 'stale':1, 'overrun':1,
                                    'short sample':2}.get(fault, 6)
        for row, label in enumerate(labels):
            y = 38 + row * 32
            check_glyph(u, 10, y, 'XyZ'[row])
            for x, key in zip((32, 44, 56, 68, 84, 106), label, strict=True):
                check_glyph(u, x, y, key)
            assert u.pixel(80, y+12) == (labels != missing)
        previous = u.motion_reads.copy()
        u.compare()
        assert previous == u.motion_reads and not u.dirty
    u.edge(2)
    u.edge(2)
    assert u.screen == [b'\x55'*16, b'\xaa'*16]*64


def check_sensors(u, stall=False):
    for key in (1, 1, 2, 2):  # diagnostics, white, then black
        u.edge(key)
        u.edge(key)
    assert u.screen == [bytes(16)]*128
    rig = SensorRig(u)
    all_parts = [0x1e, 0x5c, 0x10]

    def scan(faults, labels, probes, stops, power=True):
        rig.faults = faults
        rig.probes.clear()
        rig.stops.clear()
        cycles = rig.cycles + int(power)
        u.raw_edge(0)
        assert u.delay == 4
        u.advance(4)
        u.set(RTC + 0x140, 1)
        u.execute(limit=16_000_000)  # includes the 55 ms power cycle
        u.check_clock()
        assert u.delay == 7680 - u.edges % 7680
        assert not u.read(P1 + 0x504) & (1 << 13)
        assert rig.probes == probes and rig.stops == stops
        # Decode the ID pairs, reference suffix and pass/fail marks from SPI.
        for row, label in enumerate(labels):
            y = 38 + row * 32
            for x, key in zip((33, 59, 71, 102), str(row) + label, strict=True):
                check_glyph(u, x, y, key)
        u.compare()  # held through a minute boundary
        assert not u.dirty
        u.edge(0)
        assert not u.dirty and rig.cycles == cycles and not u.rgb_events
        assert rig.probes == probes and rig.stops == stops

    missing = ['--N']*3
    if stall:
        scan({0x1e: 'stall'}, missing, [0x1e], [0x1e])
        scan({}, missing, [], [], power=False)
        assert rig.stalled and u.read(rig.BASE + 0x500) == 6
    else:
        good = ['40Y', 'B1Y', '28Y']
        scan({}, good, all_parts, [])
        scan({0x1e: 'nack', 0x5c: 'wrong'}, ['--N', 'EEN', '28Y'], all_parts, [0x1e])
        scan({0x5c: 'error', 0x10: 'short'}, ['40Y', '--N', '--N'], all_parts, [])
        scan({0x1e: 'timeout'}, ['--N', 'B1Y', '28Y'], all_parts, [0x1e])
        scan({0x5c: 'drop'}, ['40Y', '--N', '--N'], all_parts[:2], [])
        scan({'low': True}, missing, [], [])
        scan({}, good, all_parts, [])
        u.edge(2)
        u.edge(2)
        assert u.screen == [b'\xaa'*16, b'\x55'*16]*64
    u.edge(1)
    u.edge(1)
    assert u.delay == 128 - u.edges % 128 and not u.pixel(2, 2)
    u.compare()
    assert u.delay == 128 and u.dirty and u.samples == 1


def check_static_rewrite(u):
    """Damage a static diagnostic image and recover from the RAM copy."""
    for key in (1, 1, 2, 2):
        u.edge(key)
        u.edge(key)
    black = [bytes(16)] * 128
    assert u.screen == black and u.samples == 1
    motion = u.motion_reads.copy()
    u.screen[0] = b'\xff'*16
    u.screen[-1] = b'\xff'*16
    for _ in range(59):
        u.compare()
        assert u.dirty == 0
    assert u.edges == 59*60*128 and u.screen != black
    u.compare()
    assert u.dirty == 128 and u.screen == black and u.delay == 7680
    u.compare()
    assert u.dirty == 0 and u.samples == 1
    assert u.motion_reads == motion and not u.rgb_events and not u.sensors


def check_factory_pages(u, clock):
    """Exit each page after a minute and compare to a second clock with no diagnostics."""
    # On the rotated panel one transmitted line is an upright column.
    # A black top-left pixel clears bit zero of the first column's last byte.
    white, black = b'\xff'*16, bytes(16)
    even, odd = b'\xaa'*16, b'\x55'*16
    pages = ([white]*128, [black]*128, [even, odd]*64, [odd, even]*64)
    for index, expected in enumerate((*pages, None)):
        for _ in range(4):  # two center taps
            u.edge(1)
        assert u.samples == index + 1
        diagnostic = u.screen.copy()
        if index == 0:
            u.raw_edge(2)
            assert u.dirty == 0 and u.delay == 4
            u.advance(2)  # release at 15.625 ms, before the 20 ms debounce threshold
            u.raw_edge(2)
            assert u.dirty == 0 and u.delay == 7680 - u.edges

        for _ in range(index):
            u.edge(2)
            u.edge(2)
            assert u.dirty == 0  # releasing on a static page sends nothing
        u.raw_edge(2)
        assert u.delay == 4 and u.dirty == 0
        u.compare()
        assert u.dirty == 128 and u.delay == 7680 - u.edges % 7680
        if expected is None:
            assert u.pixel(103, 110)  # back on diagnostics, lower key still down
        else:
            assert u.screen == expected, f'factory page {index + 1}'
        u.compare()  # hold through a regular minute wake, with no auto-repeat
        assert u.delay == 7680 and u.dirty == 0 and u.samples == index + 1
        if expected is None:
            u.edge(2)
            assert u.screen == diagnostic  # including the cached voltage

        u.edge(1)  # leave static pages while still holding the lower key
        u.edge(1)
        if expected is not None:
            u.edge(2)
        clock.edge(2)  # increment the reference minute in normal time-setting mode
        clock.edge(2)
        assert u.screen == clock.screen and u.delay == 128 - u.edges % 128
        u.compare()
        assert u.delay == 128 and u.pixel(4, 111) and u.samples == index + 1


def check_rgb(u, exit_key, short_spi=False):
    for _ in range(4):
        u.edge(1)
    u.edge(0)  # voltage refresh on overview
    u.edge(2)  # keep upper held on entry to white
    u.edge(2)
    u.edge(0)
    assert not u.rgb_events and not u.rgb() and u.samples == 2
    assert u.screen == [b'\xff'*16]*128

    u.edge(0)
    start = u.edges
    for color in ('red', 'green', 'blue'):
        assert u.rgb() == [color] and u.delay == 32 and not u.dirty
        u.compare()
    assert u.rgb_events == [(start, 'red'), (start + 32, 'green'), (start + 64, 'blue')]
    assert not u.rgb() and not u.dirty and u.delay == 7680 - u.edges
    u.compare()  # held until the next minute, no repeat
    assert not u.rgb() and not u.dirty and len(u.rgb_events) == 3
    u.edge(0)  # release

    u.edge(0)
    u.edge(0)
    u.edge(0)  # second tap while active cannot extend the deadline
    assert u.rgb() == ['red'] and u.delay == 24
    u.compare()
    assert u.rgb() == ['green']
    if short_spi:
        u.raw_edge(exit_key)
        u.advance(u.delay)
        u.set(RTC + 0x140, 1)
        u.short_spi = True
        u.pending_wakes(keys=True)
        u.execute(limit=45_000_000)
        assert u.rgb_events[5:] == [(u.edges, 'red')]*3
        assert len(u.wire) == 20 and u.wire[0] == 0x80 and u.read(SPI + 0x500) == 0
        assert u.selected_at is None
        u.check_parked(keys=True)
    else:
        u.edge(exit_key)
        assert u.dirty and u.delay == 128 - u.edges % 128
    assert not u.rgb() and u.samples == 2 and len(u.rgb_events) == (8 if short_spi else 5)


def check_display_drift(image):
    """Interrupt the first tick or a running line without breaking SPI END."""
    for at_tick, register, value, pulses in [
        (True, PPI + 0x910, 0, 2),
        (False, GPIOTE + 0x510, 0, 2),
        (False, RTC + 0x344, 0, 2),
        (False, P0 + 0x720, 0, 3),
        (False, SPI + 0x510, 6, 3),
    ]:
        u = Machine(image, 0xa5)

        def drift(cpu, access, addr, size, word, data):
            if u.edges == 1 and (at_tick or u.wire):
                u.set(register, value)

        addr = RTC + 0x100 if at_tick else SPI + 0x118
        u.cpu.hook_add(UC_HOOK_MEM_READ, drift, begin=addr, end=addr+3)
        u.execute(u.read(4), limit=45_000_000)
        assert u.rgb_events == [(1, 'red')]*pulses and not u.rgb()
        assert len(u.wire) == (0 if at_tick else 20)
        assert u.selected_at is None and not u.read(SPI + 0x500)
        assert not u.read(P0 + 0x504) & (1 << 8)


def check_page_repair(u, reference):
    # A retained CPU can have an intact RAM copy and entirely wrong glass.
    u.screen[:] = [bytes(16)]*128
    for watch in (u, reference):
        watch.raw_edge(1)
        assert not watch.dirty and watch.delay == 4
        watch.compare()
        assert watch.dirty == 128
    assert u.screen == reference.screen and not u.pixel(2, 2)
    u.edge(1)
    assert not u.dirty and not u.samples
    u.compare()
    assert 0 < u.dirty < 128 and not u.samples


def main():
    root = Path(__file__).resolve().parents[1]
    image = (root / 'target/clock/standalone.bin').read_bytes()

    def boot(poison, fitted=True):
        u = Machine(image, poison, fitted)
        u.resume(u.read(4))
        return u

    broken = Machine(image, 0xa5)
    broken.short_spi = True
    broken.execute(broken.read(4), limit=45_000_000)
    assert broken.rgb_events == [(0, 'red')]*3 and not broken.rgb()
    assert broken.wire == b'\x20\0' and not broken.edges and broken.selected_at is None
    assert not broken.read(SPI + 0x500) and not broken.read(PPI + 0x500)
    assert not broken.read(GPIOTE + 0x510) and not broken.read(GPIOTE + 0x514)

    # Clear succeeds, the first actual clock line is short. Signal
    # the fault, release the bus and keep inversion running until reset.
    blank = Machine(image, 0xa5)
    blank.short_line = True
    blank.execute(blank.read(4), limit=45_000_000)
    assert blank.edges == 1 and len(blank.wire) == 20 and blank.wire[0] == 0x80
    assert blank.rgb_events == [(1, 'red')]*3 and not blank.rgb()
    assert blank.selected_at is None and not blank.read(SPI + 0x500)
    blank.advance(128)

    # A running RC source or a previously requested but stopped
    # LFCLK must never be accepted as a working crystal.
    for register, state in [(0x40000418, 0x10000), (0x40000414, 1)]:
        no_clock = Machine(image, 0xa5)
        no_clock.set(register, state)
        no_clock.execute(no_clock.read(4), limit=32_000_000)
        assert no_clock.rgb_events == [(0, 'red')]*2 and not no_clock.rgb()
        assert not no_clock.wire and not no_clock.edges and not no_clock.samples
        assert not no_clock.read(0x40000008) and not no_clock.read(0x40000518)
    print('Startup faults signaled twice for LFCLK and three times for LCD, then D4 off.')

    idle = bytes([0,7,0,0,128,0,0])
    for fault in (None, 'wrong id', 'automatic', 'lost ack', 'short', 'adc',
                  'ignore once', 'ignore always'):
        u = Machine(image, 0xa5)
        # Simulate an app reset with the converter, FIFO and IRQs active.
        u.motion[0x1f:0x27] = bytes([0xc0,0x47,0x11,0x10,8,0x40,0x20,0x55])
        u.motion[0x2e] = 0x80
        u.motion[0x3e] = 2
        if fault == 'wrong id':
            u.motion[0x0f] = 0x32
        u.motion_fault = fault
        u.resume(u.read(4))
        assert u.pixel(2, 2) == bool(fault), fault
        assert not u.read(TWIM + 0x500)
        if fault == 'wrong id':
            assert not u.motion_writes and u.motion_reads == [0x0f]
            continue
        assert u.motion_writes[:2] == [0x2e, 0x3e]
        assert (0x20 in u.motion_writes) == (fault != 'automatic')
        assert u.motion_reads[-1] == 0x1f
        attempts = {'automatic':1, 'ignore once':3, 'ignore always':3}
        assert u.motion_writes.count(0x1f) == attempts.get(fault, 2)
        if fault == 'ignore always':
            assert u.motion[0x20] == 0x1f
        else:
            assert u.motion[0x1f:0x26] == idle, fault
    print('Motion warm start, enable fault, readback and bounded shutdown retry passed.')

    u = boot(0xa5)
    assert u.screen == boot(0x5a).screen
    assert u.delay == 127 and u.motion[0x1f:0x26] == idle
    assert not u.pixel(2, 2) and not u.pixel(4, 111)
    u.compare()
    assert u.pixel(4, 111) and u.delay == 128
    u.edge(0)
    u.edge(0)
    assert u.pixel(44, 40) and not u.pixel(39, 40)
    u.edge(2)
    u.edge(2)
    assert u.pixel(108, 40) and not u.pixel(103, 40)
    u.edge(1)
    u.edge(1)
    u.compare()
    assert u.delay == 7680 and not u.pixel(4, 120)
    before = u.edges
    u.compare()
    assert u.edges - before == 7680
    assert u.samples == 0
    dash = [0, 0, 0, 31, 0, 0, 0]
    zero = [14, 17, 17, 17, 17, 17, 14]
    full = [[2, 6, 10, 18, 31, 2, 2], [14, 17, 1, 2, 4, 8, 31], zero, zero]
    for fitted in [True, False]:
        u = boot(255, fitted)
        assert u.pixel(2, 2) != fitted
        for _ in range(3):
            u.edge(1)
        assert [u.pixel(13 + k*18, 110) for k in range(6)] == [fitted, True, fitted, False, True, False]
        assert u.samples == 1 and u.voltage_glyphs() == (full if fitted else [dash]*4)
        u.edge(1)  # release the middle button
        u.compare()  # ordinary minute wake
        assert u.samples == 1
        u.adc_code = -1 if fitted else 1792
        u.edge(0)
        assert u.samples == 2 and u.voltage_glyphs() == ([dash]*4 if fitted else full)
        u.edge(0)
        assert u.samples == 2

    def stale(cpu, access, addr, size, value, data):
        cpu.mem_write(addr, (1).to_bytes(4, 'little'))

    # Reuse the same overview. A refresh with any stale event must
    # remove the previous voltage without starting another sample.
    u = boot(0xa5)
    for _ in range(4):
        u.edge(1)
    for addr in (ADC + 0x100, ADC + 0x104, ADC + 0x114):
        before = u.samples
        assert u.voltage_glyphs() == full
        hook = u.cpu.hook_add(UC_HOOK_MEM_READ, stale, begin=addr, end=addr+3)
        u.edge(0)
        u.edge(0)
        u.cpu.hook_del(hook)
        assert u.samples == before and u.voltage_glyphs() == [dash]*4
        u.edge(0)
        u.edge(0)
        assert u.samples == before + 1 and u.voltage_glyphs() == full
    print('Stale ADC flags suppressed prior voltage and allowed a clean retry.')
    check_motion_test(boot(0xa5))
    print('U7 self-test passed 11 synthetic conversions and faults with LCD readback.')
    check_sensors(boot(0xa5))
    check_sensors(boot(0x5a), stall=True)
    print('Switched IDs, missing or wrong parts, bus errors, power loss and stuck STOP passed.')
    check_display_drift(image)
    check_page_repair(boot(0xa5), boot(0x5a))
    print('Five LCD path faults rejected and whole-panel upset repaired on mode change.')
    check_static_rewrite(boot(0x5a))
    print('Repaired two simulated panel upsets at the hourly deadline without repeating sensors.')
    check_factory_pages(boot(0xa5), boot(0x5a))
    check_rgb(boot(0xa5), 1)
    check_rgb(boot(0x5a), 2, short_spi=True)
    print('Standalone Thumb image passed cold boot, key wake, clock, sleep plan, switched ADC, '
          'factory LCD and RGB checks, early exit, short DMA and missing-device cases.')


if __name__ == '__main__':
    main()
