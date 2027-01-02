"""The W1 around a Cortex-M4 in Unicorn, with scripted nRF52840 peripherals.

Registers hold what was written. Peripherals finish at once, and time passes
only when the program reads a clock or a test calls advance(). Timed busy loops
are skipped and cost no virtual time.
"""
import csv
from pathlib import Path
import re
import struct

from unicorn import (UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS,
                     UC_MODE_THUMB, UC_PROT_EXEC, UC_PROT_READ, Uc)
from unicorn.arm_const import (UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0, UC_ARM_REG_SP,
                               UC_CPU_ARM_CORTEX_M4)

FIRMWARE = Path(__file__).resolve().parents[1]
CLOCK, RADIO, TWIM, GPIOTE = 0x40000000, 0x40001000, 0x40003000, 0x40006000
TIMER1, TIMER2, PWM0, PDM = 0x40009000, 0x4000a000, 0x4001c000, 0x4001d000
PPI, SPI, RTC, PWM3 = 0x4001f000, 0x40023000, 0x40024000, 0x4002d000
RESETREAS, SYSTEMOFF, LFCLKSTAT = 0x40000400, 0x40000500, 0x40000418
GPIO = (0x50000000, 0x50000300)
MASK = 0xffffff
TICK = 15625  # half microseconds in 1/128 s
MINUTE = 60*128


class Pin:
    def __init__(self, name):
        bank, bit = name[1:].split('.')
        self.bank, self.bit = int(bank), int(bit)
        self.port, self.mask = GPIO[self.bank], 1 << self.bit
        self.config = self.port + 0x700 + 4*self.bit
        self.psel = 32*self.bank + self.bit


with open(FIRMWARE.parent / 'hardware/pins.csv') as f:
    PINS = {row['net']: Pin(row['pin']) for row in csv.DictReader(f)
            if re.fullmatch(r'P\d\.\d+', row['pin']) and row['net'] not in ('-', 'GND')}
KEYS = ('KEY1', 'KEY2', 'KEY3')
LIGHTS = ('FLASH', 'RGB_R', 'RGB_G', 'RGB_B')
AUX = ('AUX1', 'AUX2', 'AUX3', 'AUX4')
WAKES = (*KEYS, 'USB_N', 'STAT1', 'STAT2')

# 0 and O share a shape. The digit comes first in the font and last here.
FONT = {tuple(map(int, bits.split(','))): {'PASS': '✓', 'FAIL': '✗'}.get(name, name.strip("'"))
        for name, bits in reversed(re.findall(r"\(('.'|PASS|FAIL), \[([\d, ]+)\]\)",
                                              (FIRMWARE / 'bsp/src/font.rs').read_text()))}


class Parts:
    """Registers of the five parts on the sensor bus."""

    def __init__(self):
        self.missing = set()
        self.regs = {address: bytearray(256) for address in (0x19, 0x5c, 0x1e, 0x10, 0x36)}
        self.writes = []
        self.push = 600  # self-test response in mg
        motion, air, field = self.regs[0x19], self.regs[0x5c], self.regs[0x1e]
        motion[0x0f], air[0x0f], field[0x4f] = 0x44, 0xb3, 0x40
        # Left running by whatever came before.
        motion[0x20], air[0x10], field[0x60] = 0x94, 0x50, 0x8c
        self.words = {0x10: {0: 0, 0x0c: 0xa528, 4: 900, 5: 300, 6: 400, 7: 200, 8: 50},
                      0x36: {2: 0xc800, 4: 0x4800, 8: 0x0012}}  # 4000 mV, 80 % of a 4.1 V charge
        self.ready = False

    def parked(self):
        return (not self.regs[0x19][0x20] and not self.regs[0x5c][0x10]
                and self.regs[0x1e][0x60] == 3 and self.words[0x10][0] == 0x8001)

    def interrupt(self):
        return bool(self.regs[0x19][0x23] & 1 and self.ready)

    def transfer(self, address, tx, count):
        """Return the reply, or None without an acknowledge."""
        if address in self.missing or address not in self.regs:
            return None
        register = tx[0] & (0x7f if address == 0x1e else 0xff)
        if len(tx) > 1:
            self.writes.append((address, bytes(tx)))
            self.write(address, register, tx[1:])
            return b''
        if address in self.words:
            value = self.words[address].get(register, 0)
            return value.to_bytes(2, 'little' if address == 0x10 else 'big')[:count]
        return self.fetch(address, register, count)

    def write(self, address, register, data):
        regs = self.regs[address]
        if address == 0x10:
            value = int.from_bytes(data, 'little')
            self.words[0x10][register] = value
            return
        assert address != 0x36, 'nothing may change the gauge'
        value, = data
        reset = {0x19: (0x21, 0x40), 0x5c: (0x11, 4), 0x1e: (0x60, 0x20)}[address]
        if register == reset[0] and value & reset[1]:
            first, last = {0x19: (0x20, 0x40), 0x5c: (0x10, 0x15), 0x1e: (0x60, 0x64)}[address]
            regs[first:last] = bytes(last-first)
            default = {0x19: 4, 0x5c: 0x10, 0x1e: 3}[address]
            regs[register] = default
            return
        regs[register] = value
        if (address, register) == (0x19, 0x20):
            self.ready = bool(value >> 4)
        if address == 0x5c and register == 0x11 and value & 1:
            regs[0x11] = 0x10
            regs[0x27] = 3
            regs[0x28:0x2d] = (1013*4096).to_bytes(3, 'little') + (2150).to_bytes(2, 'little')
        if address == 0x1e and register == 0x60 and value & 3 == 1:
            regs[0x60] = value | 3
            regs[0x67] = 0x0f
            regs[0x68:0x6e] = b''.join(v.to_bytes(2, 'little', signed=True) for v in (120, -80, 300))

    def fetch(self, address, register, count):
        regs = self.regs[address]
        if address == 0x19 and register == 0x27:
            self.ready = self.ready or bool(regs[0x20] >> 4)
            regs[0x27] = int(self.ready)
        if address == 0x19 and register == 0x28:
            mg = self.push if regs[0x22] & 0x40 else 0
            axes = [round(v/0.122) & ~3 for v in (mg, -mg, 1000 + mg)]
            regs[0x28:0x2e] = b''.join(v.to_bytes(2, 'little', signed=True) for v in axes)
            self.ready = False
        reply = bytes(regs[register:register+count])
        if register in (0x28, 0x68):
            regs[0x27 if register == 0x28 else 0x67] = 0
        return reply

    def after(self, address, register):
        """Let a light exposure finish once the driver has seen it start."""
        if (address, register) == (0x10, 0) and self.words[0x10][0] & 4:
            self.words[0x10][0] &= ~4


class Glass:
    """The display, decoded from each select independently of the firmware."""

    def __init__(self):
        self.screen = [b'\xff'*16]*128
        self.dirty = 0
        self.frames = []

    def receive(self, data):
        """Update the glass from one select, as its data sheet describes."""
        self.frames.append(data)
        if data == b'\x20\0':
            self.screen = [b'\xff'*16]*128
            return
        # At most 26 lines, which end before COM rises again.
        assert len(data) % 18 == 2 and len(data) <= 470 and data[0] == 0x80 and data[-1] == 0, data
        for at in range(1, len(data) - 1, 18):
            x = int(f'{data[at]:08b}'[::-1], 2) - 1
            assert 0 <= x < 128 and data[at+17] == 0
            self.screen = self.screen[:x] + [data[at+1:at+17]] + self.screen[x+1:]
            self.dirty += 1

    def pixel(self, x, y):
        return not (self.screen[x][15 - y//8] & (1 << (y % 8)))

    def text(self, left, top, scale, count):
        """Read characters of the firmware's own font off the glass."""
        line = ''
        for n in range(count):
            x = left + 6*n*scale
            if x + 5*scale > 128:
                break
            glyph = tuple(sum(self.pixel(x + c*scale, top + r*scale) << 4-c for c in range(5))
                          for r in range(7))
            line += FONT.get(glyph, '□')
        return line.rstrip()

    def big(self):
        """The time as shown."""
        digits = ''.join(self.text(x, 40, 5, 1) for x in (5, 34, 69, 98))
        return digits[:2] + ':' + digits[2:]

    def small(self):
        return self.text(52, 89, 2, 1) + self.text(66, 89, 2, 1)

    def charge(self):
        return self.text(40, 98, 2, 5).strip()


class Machine(Glass):
    def __init__(self, image, poison=0xa5):
        super().__init__()
        self.parts = Parts()
        self.selected = None
        self.lcd_fault = None  # 'short', 'hang' or 'stuck'
        self.sagging = False  # V3 stays below the comparator's threshold
        self.held = 270_000  # us waited at which U18 lets go of the display's inputs
        self.waited = 0  # us in Io::wait_us and asleep
        self.com = 0  # reads of its level since DISP rose
        self.com_runs = True
        self.lit = set()
        self.pressed = 0
        self.usb = False
        self.stat = (True, True)
        self.reflect = True
        self.hears = True
        self.short = None  # two AUX pins joined
        self.time = 0
        self.read_cost = 2
        self.crystal_error = 0
        self.hfxo = True
        self.light_log = []
        self.adverts = []
        self.off = False
        self.last_transfer = None
        self.pending_end = False
        self.cpu = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        u.mem_map(0, 0x100000, UC_PROT_READ | UC_PROT_EXEC)
        u.mem_map(0x10000000, 0x2000, UC_PROT_READ)
        u.mem_map(0x20000000, 0x40000)
        u.mem_map(0x40000000, 0x2e000)
        u.mem_map(0x50000000, 4096)
        u.mem_map(0xe000e000, 4096)
        u.mem_write(0, image)
        u.mem_write(0x20000000, bytes([poison])*0x40000)
        self.set(0x100000a4, 0x12345678)
        self.set(0x100000a8, 0x9abc)
        for base in (CLOCK, RADIO, TWIM, GPIOTE, TIMER1, TIMER2, PWM0, PDM, SPI, PWM3):
            u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=base, end=base + 0xfff)
        for bank, port in enumerate(GPIO):
            u.hook_add(UC_HOOK_MEM_WRITE, self.gpio, bank, begin=port + 0x508, end=port + 0x50f)
            u.hook_add(UC_HOOK_MEM_READ, self.sense, bank, begin=port + 0x510, end=port + 0x513)
        u.hook_add(UC_HOOK_MEM_READ, self.end, begin=PDM + 0x108, end=PDM + 0x10b)
        u.hook_add(UC_HOOK_MEM_READ, self.count, begin=RTC + 0x504, end=RTC + 0x507)
        # `subs rN, #1` and a branch back to it, as in Io::wait_us.
        for loop in re.finditer(rb'\x01([\x38-\x3f])\xfd\xd1', image):
            if loop.start() % 2 == 0:
                u.hook_add(UC_HOOK_CODE, self.finish_loop, loop[1][0] - 0x38,
                           begin=loop.start(), end=loop.start())
        u.reg_write(UC_ARM_REG_SP, self.read(0))

    def read(self, addr):
        return int.from_bytes(self.cpu.mem_read(addr, 4), 'little')

    def set(self, addr, value):
        self.cpu.mem_write(addr, value.to_bytes(4, 'little'))

    # Pins

    def high(self, net):
        pin = PINS[net]
        if net in LIGHTS:
            channel = LIGHTS.index(net)
            if self.read(GPIOTE + 0x510 + 4*channel):  # GPIOTE owns the pin
                return net in self.lit
        return bool(self.read(pin.port + 0x504) & pin.mask) and self.read(pin.config) & 1 == 1

    def level(self, net):
        pin = PINS[net]
        config = self.read(pin.config)
        if config & 2:
            return False  # input buffer disconnected
        if net in KEYS:
            return not self.pressed & 1 << KEYS.index(net)
        if net == 'USB_N':
            return not self.usb
        if net in ('STAT1', 'STAT2'):
            return self.stat[net == 'STAT2']
        if net == 'COM_SENSE':
            return self.shown() and self.com // 8 % 2 == 0
        if net == 'MOTION_INT':
            return self.parts.interrupt()
        if net == 'IR_RX':
            marking = self.reflect and self.running(PWM0)
            return self.high('IR_EN') and not marking
        if net in AUX:
            pair = self.short if self.short and net in self.short else (net,)
            return (any(self.high(pin) for pin in pair)
                    or all(self.read(PINS[pin].config) & 12 == 12 for pin in pair))
        return True

    def sense(self, cpu, access, addr, size, value, bank):
        if bank == PINS['COM_SENSE'].bank and self.com_runs and self.shown():
            self.com += 1
        levels = sum(pin.mask for net, pin in PINS.items()
                     if pin.bank == bank and self.level(net))
        self.set(GPIO[bank] + 0x510, levels)

    def shown(self):
        """Whether the panel sees DISP high. U18 gates all five of its inputs."""
        return self.high('LCD_DISP') and not self.sagging and self.waited >= self.held

    def rgb(self):
        return ''.join(c for c in 'RGB' if self.high('RGB_' + c))

    def gpio(self, cpu, access, addr, size, mask, bank):
        assert size == 4
        out = GPIO[bank] + 0x504
        before = self.read(out)
        displayed = self.high('LCD_DISP')
        lit = self.rgb()
        self.set(out, before | mask if addr & 15 == 8 else before & ~mask)
        if self.rgb() != lit:
            self.light_log.append(self.rgb())
        if self.high('LCD_DISP') and not displayed:
            self.com = 0
        if bank == PINS['LCD_SCS'].bank and mask & PINS['LCD_SCS'].mask:
            self.select(self.high('LCD_SCS'))

    # Display

    def select(self, high):
        if high:
            assert self.selected is None, 'display selected twice'
            if self.com_runs and self.shown():
                assert self.com % 16 == 0 and self.com, 'selected as COM rises, but not with DISP'
            self.selected = bytearray()
        elif self.selected is not None:
            data, self.selected = bytes(self.selected), None
            if data and not self.sagging and self.waited >= self.held:
                self.receive(data)

    # Time

    def finish_loop(self, cpu, addr, size, register):
        self.waited += cpu.reg_read(UC_ARM_REG_R0 + register)/22
        cpu.reg_write(UC_ARM_REG_R0 + register, 1)

    def now(self):
        return self.time // TICK & MASK

    def count(self, cpu, access, addr, size, value, data):
        if self.read(RTC):
            self.time += self.read_cost
        self.set(RTC + 0x504, self.now())

    def advance(self, ticks):
        self.time = (self.time // TICK + ticks) * TICK
        self.waited += ticks*TICK/2

    def running(self, pwm):
        return bool(self.read(pwm + 0x500)) and bool(self.read(pwm + 8))

    # Peripherals

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        base, offset = addr & ~0xfff, addr & 0xfff
        if base == CLOCK:
            self.system(offset, value)
        elif base == GPIOTE:
            self.light(offset, value)
        elif base in (TIMER1, TIMER2):
            if offset == 0x0c:
                self.epoch = self.time
            elif offset == 0x40:
                self.time += 6
                micros = (self.time - self.epoch) // 2
                self.set(base + 0x540, micros + micros * self.crystal_error // 1_000_000)
        elif base in (PWM0, PWM3):
            self.wave(base, offset, value)
        elif base == PDM:
            self.listen(offset, value)
        elif base == SPI:
            self.spi(offset)
        elif base == TWIM:
            self.twim(offset)
        elif base == RADIO and offset == 0:
            packet = bytes(cpu.mem_read(self.read(RADIO + 0x504), 2 + 37))
            self.adverts.append((self.read(RADIO + 0x554), self.read(RADIO + 0x508),
                                 packet[:2 + packet[1]]))
            assert self.read(CLOCK + 0x40c) == 0x10001, 'the radio needs the crystal'
            assert self.read(RADIO + 0x50c) == 0 and self.read(CLOCK + 0x578) == 1, 'to spare the supply'
            self.set(RADIO + 0x110, 1)

    def system(self, offset, value):
        if offset == 0 and self.hfxo:
            self.set(CLOCK + 0x100, 1)
            self.set(CLOCK + 0x40c, 0x10001)
            self.compare()
        elif offset == 4:
            self.set(CLOCK + 0x40c, 0)
        elif offset == 8:
            assert self.read(CLOCK + 0x518) == 1, 'the crystal, not the RC source'
            self.set(CLOCK + 0x104, 1)
            self.set(LFCLKSTAT, 0x10001)
        elif offset == 0x500:
            assert value == 1
            self.off = True
            self.cpu.emu_stop()
        elif offset == 0x510:
            self.set(CLOCK + 0x510, value)
            self.compare()

    def light(self, offset, value):
        for task, change in ((0x30, self.lit.add), (0x60, self.lit.discard)):
            if task <= offset < task + 16:
                change(LIGHTS[(offset - task)//4])
                if self.rgb() != (self.light_log or [''])[-1]:
                    self.light_log.append(self.rgb())
        if offset & ~0xf == 0x510:
            net = LIGHTS[(offset & 0xf)//4]
            assert value == PINS[net].psel << 8 | 3
            self.lit.discard(net)

    def compare(self):
        """Switched on with V3 already low, the comparator fires as if V3 had just fallen."""
        if self.sagging and self.read(CLOCK + 0x510) == 0x19 and self.read(CLOCK + 0x40c) == 0x10001:
            self.fail_power()

    def fail_power(self):
        """V3 falls below the comparator's threshold."""
        assert self.read(CLOCK + 0x510) == 0x19
        assert self.read(CLOCK + 0x40c) == 0x10001, 'the comparator sleeps without HFCLK'
        self.set(CLOCK + 0x108, 1)
        self.held, self.com = self.waited + 270_000, 0
        for channel in range(20):
            if self.read(PPI + 0x504) & 1 << channel:
                assert self.read(PPI + 0x510 + 8*channel) == CLOCK + 0x108
                task = self.read(PPI + 0x514 + 8*channel)
                self.set(task, 1)
                self.write(None, None, task, 4, 1, None)

    def wave(self, base, offset, value):
        if offset == 8:
            pins = ('IR_TX', None) if base == PWM0 else ('BUZZ_A', 'BUZZ_B')
            for reg, net in zip((0x560, 0x568), pins):
                expected = PINS[net].psel if net else 1 << 31
                assert self.read(base + reg) == expected
                assert not net or not self.high(net), 'pins must rest low'
            top = self.read(base + 0x508)
            assert top <= 50*16, 'a power failure ends the wave within 50 us'
            assert self.read(base + 0x514) == 0xffff and self.read(base + 0x200) == 0
            count = self.read(base + 0x524)
            for reg in (0x520, 0x524, 0x528, 0x52c):
                assert self.read(base + reg) == self.read(base + reg + 0x20)
            words = struct.unpack(f'<{count}H', self.cpu.mem_read(self.read(base + 0x520), 2*count))
            assert all(word >> 15 for word in words), 'high first'
            steps = [word & 0x7fff for word in words]
            if base == PWM0:
                assert (top, steps) == (421, [105, 0])
            else:
                assert (top, steps) == (500, [500, 0]*4 + [0, 500]*4)
        elif offset == 4:
            self.set(base + 8, 0)
            self.set(base + 0x104, 1)

    def listen(self, offset, value):
        if offset == 0:
            assert self.high('MIC_EN'), 'the microphone needs its supply'
            self.set(PDM + 0x100, 1)
            self.set(PDM + 0x108, 1)
        elif offset == 4:
            self.set(PDM, 0)
            self.set(PDM + 0x104, 1)
        elif offset == 0x108 and self.read(PDM):
            size = self.read(PDM + 0x564)
            level = 700 if self.hears and self.running(PWM3) else 0
            hum = [3, -2, 1, -4, 2]
            samples = [(level, 0, -level, 0)[n % 4] + hum[n % 5] for n in range(size)]
            self.cpu.mem_write(self.read(PDM + 0x560),
                               b''.join(s.to_bytes(2, 'little', signed=True) for s in samples))
            self.pending_end = True

    def end(self, cpu, access, addr, size, value, data):
        if self.pending_end and self.read(PDM):
            self.pending_end = False
            self.set(addr, 1)

    def spi(self, offset):
        if offset == 0x14 and self.lcd_fault != 'stuck':
            self.set(SPI + 0x104, 1)
        if offset != 0x10:
            return
        assert self.read(SPI + 0x500) == 7 and self.selected == b''
        assert self.read(SPI + 0x524) == 0x08000000 and self.read(SPI + 0x554) == 0
        assert self.read(SPI + 0x508) == PINS['LCD_SCLK'].psel
        assert self.read(SPI + 0x50c) == PINS['LCD_SI'].psel
        if self.lcd_fault in ('hang', 'stuck'):
            return
        size = self.read(SPI + 0x548)
        self.selected += self.cpu.mem_read(self.read(SPI + 0x544), size)
        self.set(SPI + 0x54c, size - (self.lcd_fault == 'short'))
        if self.lcd_fault == 'short':
            self.selected.clear()
        self.set(SPI + 0x118, 1)

    def twim(self, offset):
        if offset == 0x14:
            self.set(TWIM + 0x104, 1)
        if offset != 8:
            return
        assert self.read(TWIM + 0x500) == 6 and self.read(TWIM + 0x524) == 0x01980000
        assert self.read(TWIM + 0x508) == PINS['SCL_MCU'].psel
        assert self.read(TWIM + 0x50c) == PINS['SDA_MCU'].psel
        assert all(self.read(PINS[net].config) == 7 << 8 for net in ('SCL_MCU', 'SDA_MCU'))
        address, size = self.read(TWIM + 0x588), self.read(TWIM + 0x548)
        wanted = self.read(TWIM + 0x538)
        tx = bytes(self.cpu.mem_read(self.read(TWIM + 0x544), size))
        if self.last_transfer:
            self.parts.after(*self.last_transfer)
        # A light exposure ends after the driver has read its trigger back.
        self.last_transfer = (address, tx[0]) if size == 1 else None
        reply = self.parts.transfer(address, tx, wanted)
        if reply is None:
            self.set(TWIM + 0x124, 1)
            return
        assert len(reply) == wanted, (hex(address), tx, wanted)
        if reply:
            self.cpu.mem_write(self.read(TWIM + 0x534), reply)
        self.set(TWIM + 0x54c, size)
        self.set(TWIM + 0x53c, wanted)
        self.set(TWIM + 0x104, 1)

    # Control

    def execute(self, entry=None):
        """Run to the next WFI or System OFF, for at most two minutes.

        An instruction limit would make Unicorn count each one, at a tenth of
        its speed.
        """
        u = self.cpu
        u.emu_start(entry or (u.reg_read(UC_ARM_REG_PC) | 1), 0x100000, timeout=120_000_000)
        if not self.off:
            pc = u.reg_read(UC_ARM_REG_PC)
            assert u.mem_read(pc - 2, 2) == b'\x30\xbf', f'no WFI at {pc:#x}'
        assert u.reg_read(UC_ARM_REG_PRIMASK) == 1

    def boot(self):
        self.execute(self.read(4))
        return self


class Watch(Machine):
    """A machine that runs the clock."""

    def settle(self, **kwargs):
        """Run to sleep, then check that every wake-up is armed."""
        self.dirty = 0
        self.execute(**kwargs)
        if self.off:
            return self
        assert self.read(0xe000e100) == 1 << 6 and self.read(0xe000e104) == 1 << 4
        assert self.read(RTC + 0x304) == 1 << 16 and self.read(GPIOTE + 0x304) == 1 << 31
        for net in WAKES:
            config = self.read(PINS[net].config)
            assert config == 0xc | (3 if self.level(net) else 2) << 16, net
        assert self.selected is None and not self.read(SPI + 0x500) and self.high('LCD_DISP')
        assert not self.rgb() and not self.high('IR_EN') and not self.high('MIC_EN')
        self.delay = (self.read(RTC + 0x540) - self.now()) & MASK
        assert 1 <= self.delay <= MINUTE, self.delay
        return self

    def sleep(self):
        """Wake at the armed time."""
        self.advance(self.delay)
        return self.settle()

    def press(self, mask):
        """Change the keys and let them debounce."""
        self.pressed = mask
        self.settle()
        assert self.delay <= 4
        return self.sleep()

    def tap(self, key):
        self.press(1 << KEYS.index(key))
        return self.press(0)
