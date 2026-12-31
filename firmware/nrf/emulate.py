"""Run the D2 Thumb clock on a Cortex-M4 with scripted nRF52840 responses."""
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC, Uc
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_CPU_ARM_CORTEX_M4


RTC = 0x40024000
SPI = 0x40023000
TWIM = 0x40003000
ADC = 0x40007000
PPI = 0x4001f000
GPIOTE = 0x40006000
KEYS = 0x50000810
MASK = 0xffffff


class Machine:
    def __init__(self, image, poison, fitted=True):
        self.fitted = fitted
        self.divider = False
        self.samples = 0
        self.adc_code = 1792 if fitted else 0
        self.screen = [bytes([255]*16)]*128
        self.wire = bytearray()
        self.ctrl = bytearray(6)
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
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=0x50000808, end=0x5000080f)
        u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=SPI, end=RTC + 0xfff)
        u.reg_write(UC_ARM_REG_SP, self.read(0))

    def read(self, addr):
        return int.from_bytes(self.cpu.mem_read(addr, 4), 'little')

    def set(self, addr, value):
        self.cpu.mem_write(addr, value.to_bytes(4, 'little'))

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        if addr == 0x40000000:
            self.set(0x40000100, 1)
            self.set(0x4000040c, 0x10001)
        elif addr == 0x40000008:
            assert self.read(0x40000518) == 1
            self.set(0x40000104, 1)
            self.set(0x40000418, 0x10001)
        elif addr == RTC:
            assert self.wire == b'\x20\0'
            self.wire.clear()
            self.advance(1)
        elif addr == SPI + 0x10:
            size = self.read(SPI + 0x548)
            assert self.read(SPI + 0x500) == 7 and 1 <= size <= 18
            self.wire.extend(cpu.mem_read(self.read(SPI + 0x544), size))
            self.set(SPI + 0x54c, size)
            self.set(SPI + 0x118, 1)
        elif addr in (0x50000808, 0x5000080c) and value & (1 << 15):
            self.divider = addr == 0x50000808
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
            rx = {0x0f: b'\x33', 0xa8: bytes(6), 0xa0: bytes(self.ctrl)}[tx[0]] if n == 1 else b''
            if n > 1:
                offset = (tx[0] & 127) - 0x20
                for i, b in enumerate(tx[1:], offset):
                    if i >= 0:
                        self.ctrl[i] = b
            assert len(rx) == self.read(TWIM + 0x538)
            if rx:
                cpu.mem_write(self.read(TWIM + 0x534), rx)
            self.set(TWIM + 0x54c, n)
            self.set(TWIM + 0x53c, len(rx))
            self.set(TWIM + 0x104, 1)
        elif addr == TWIM + 0x14:
            self.set(TWIM + 0x104, 1)

    def advance(self, ticks):
        assert self.read(RTC + 0x508) == 255 and self.read(RTC + 0x344) == 1
        assert self.read(PPI + 0x504) == 1 and self.read(PPI + 0x510) == RTC + 0x100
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
        assert self.read(0xe000e100) == 1 << 6 and self.read(0xe000e104) == 1 << 4
        assert self.read(RTC + 0x304) == 1 << 16 and self.read(GPIOTE + 0x304) == 1 << 31
        assert self.read(RTC + 0x140) == self.read(GPIOTE + 0x17c) == 0
        self.delay = (self.read(RTC + 0x540) - self.read(RTC + 0x504)) & MASK
        assert 3 <= self.delay <= 7680
        self.receive_lcd()

    def receive_lcd(self):
        """Update the panel from LCD serial bytes in either boot mode."""
        self.dirty = 0
        if self.wire:
            assert self.wire[0] == 128 and self.wire[-1] == 0
            assert len(self.wire) >= 20 and len(self.wire) % 18 == 2
            previous = -1
            for i in range(1, len(self.wire)-1, 18):
                x = int(f'{self.wire[i]:08b}'[::-1], 2) - 1
                assert previous < x < 128 and self.wire[i + 17] == 0
                previous = x
                self.screen[x] = bytes(self.wire[i+1:i+17])
                self.dirty += 1
            self.wire.clear()

    def pixel(self, x, y):
        return not (self.screen[x][15 - y//8] & (1 << (y % 8)))

    def voltage_glyphs(self):
        # Decode the four 5x7 characters from the actual LCD wire image.
        return [[sum(self.pixel(45 + 6*k + x, 117 + y) << (4-x) for x in range(5))
                 for y in range(7)] for k in range(4)]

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


def main():
    root = Path(__file__).resolve().parents[1]
    image = (root / 'target/clock/standalone.bin').read_bytes()

    def boot(poison, fitted=True):
        u = Machine(image, poison, fitted)
        u.resume(u.read(4))
        return u

    u = boot(0xa5)
    assert u.screen == boot(0x5a).screen
    assert u.delay == 127 and u.ctrl == bytes([7, 0, 0, 128, 0, 0])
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
    for fitted in [True, False]:
        u = boot(255, fitted)
        assert u.pixel(2, 2) != fitted
        for _ in range(3):
            u.edge(1)
        assert [u.pixel(13 + k*18, 110) for k in range(6)] == [fitted, True, fitted, False, True, False]
        dash = [0, 0, 0, 31, 0, 0, 0]
        zero = [14, 17, 17, 17, 17, 17, 14]
        full = [[2, 6, 10, 18, 31, 2, 2], [14, 17, 1, 2, 4, 8, 31], zero, zero]
        assert u.samples == 1 and u.voltage_glyphs() == (full if fitted else [dash]*4)
        u.edge(1)  # release the middle button
        u.compare()  # ordinary minute wake
        assert u.samples == 1
        u.adc_code = -1 if fitted else 1792
        u.edge(0)
        assert u.samples == 2 and u.voltage_glyphs() == ([dash]*4 if fitted else full)
        u.edge(0)
        assert u.samples == 2
    check_factory_pages(boot(0xa5), boot(0x5a))
    print('Standalone Thumb image passed cold boot, key wake, clock, sleep plan, switched ADC, '
          'factory LCD pages and missing-device cases.')


if __name__ == '__main__':
    main()
