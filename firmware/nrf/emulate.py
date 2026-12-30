"""Run the D2 Thumb clock on a Cortex-M4 with scripted nRF52840 responses."""
from pathlib import Path

from unicorn import UC_ARCH_ARM, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, UC_PROT_READ, UC_PROT_EXEC, Uc
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_CPU_ARM_CORTEX_M4


RTC = 0x40024000
SPI = 0x40023000
TWIM = 0x40003000
PPI = 0x4001f000
GPIOTE = 0x40006000
KEYS = 0x50000810
MASK = 0xffffff


class Machine:
    def __init__(self, image, poison, fitted=True):
        self.fitted = fitted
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
        assert self.read(0xe000e100) == 1 << 6 and self.read(0xe000e104) == 1 << 4
        assert self.read(RTC + 0x304) == 1 << 16 and self.read(GPIOTE + 0x304) == 1 << 31
        assert self.read(RTC + 0x140) == self.read(GPIOTE + 0x17c) == 0
        self.delay = (self.read(RTC + 0x540) - self.read(RTC + 0x504)) & MASK
        assert 3 <= self.delay <= 7680
        self.dirty = 0
        if self.wire:
            assert self.wire[0] == 128 and self.wire[-1] == 0 and len(self.wire) % 18 == 2
            for i in range(1, len(self.wire)-1, 18):
                x = int(f'{self.wire[i]:08b}'[::-1], 2) - 1
                assert 0 <= x < 128 and self.wire[i + 17] == 0
                self.screen[x] = bytes(self.wire[i+1:i+17])
                self.dirty += 1
            self.wire.clear()

    def pixel(self, x, y):
        return not (self.screen[x][15 - y//8] & (1 << (y % 8)))

    def compare(self):
        self.advance(self.delay)
        self.set(RTC + 0x140, 1)
        self.resume()

    def edge(self, key):
        mask = 1 << (10 + key)
        value = self.read(KEYS) ^ mask
        assert self.read(0x50000a28 + 4*key) >> 16 == (2 if value & mask else 3)
        self.set(KEYS, value)
        self.set(GPIOTE + 0x17c, 1)
        self.resume()
        assert self.delay == 4
        self.compare()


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
    for fitted in [True, False]:
        u = boot(255, fitted)
        assert u.pixel(2, 2) != fitted
        for _ in range(3):
            u.edge(1)
        assert [u.pixel(13 + k*18, 110) for k in range(6)] == [fitted, True, fitted, False, True, False]
    print('Standalone Thumb image passed cold boot, key wake, clock, sleep plan and missing-device cases.')


if __name__ == '__main__':
    main()
