"""Exercise planned D2 LCD shutdown in isolation, with scripted MMIO."""
from pathlib import Path

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0

from emulate import GPIOTE, Machine, P0, P1, PPI, RTC, SPI

TICK, COMPARE = RTC + 0x100, RTC + 0x140
CHENSET, CHENCLR = PPI + 0x504, PPI + 0x508
ISER1, ICER1, ISPR1, ICPR1 = 0xe000e104, 0xe000e184, 0xe000e204, 0xe000e284
VCOM, DISP = GPIOTE + 0x510, GPIOTE + 0x514
OK, CLOCK, TRANSFER, STALLED = 0x600d, 0xdead, 0xbad, 0xdead0001


class Probe(Machine):
    final = False

    def lcd_size(self):
        return 2 if self.final else super().lcd_size()

    def exercise(self, fault):
        self.fault = fault
        self.execute(self.read(4))
        self.receive_lcd()
        assert self.dirty == 1 and self.pixel(0, 0)
        assert self.read(ISER1) == 16 and self.read(RTC + 0x304) == 1 << 16
        assert self.read(RTC + 0x540) == 460801
        self.advance(460800)
        self.set(COMPARE, 1)
        self.final = True
        self.ticks_read = self.count = 0
        self.steps = {}
        self.short_spi = fault == 'short'
        if fault == 'fork':
            self.set(PPI + 0x910, 0)
        if fault == 'latch':
            self.set(P1 + 0x504, self.read(P1 + 0x504) | (1 << 9))
        if fault == 'frequency':
            self.set(SPI + 0x524, 0x10000000)
        if fault is None:
            self.cpu.hook_add(UC_HOOK_CODE, self.instruction)
        for addr in (TICK, DISP, SPI + 0x508, COMPARE):
            self.cpu.hook_add(UC_HOOK_MEM_READ, self.sample, begin=addr, end=addr+3)
        for addr in (CHENCLR, ICER1, ICPR1, VCOM, DISP, SPI + 0x10):
            self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.observe, begin=addr, end=addr+3)
        self.execute(limit=15_000_000)
        return self.cpu.reg_read(UC_ARM_REG_R0)

    def instruction(self, cpu, addr, size, data):
        self.count += 1

    def sample(self, cpu, access, addr, size, value, data):
        if addr == TICK and not self.steps:
            self.ticks_read += 1
            if self.fault == 'stale':
                self.set(TICK, 1)
            elif self.ticks_read == 3 and self.fault != 'frozen':
                assert not self.read(TICK)
                self.advance(1)
        elif addr == DISP and self.fault == 'disp' and DISP in self.steps:
            self.set(DISP, 0x11903)
        elif addr == SPI + 0x508 and self.fault == 'disconnect' and self.wire:
            self.set(addr, 4)
        elif addr == COMPARE and self.fault == 'compare' and ICER1 in self.steps:
            self.set(COMPARE, 1)

    def observe(self, cpu, access, addr, size, value, data):
        if addr == ICPR1 and CHENCLR not in self.steps:
            return  # wait_for_refresh rechecks the deadline
        self.steps[addr] = self.count
        if addr == SPI + 0x10:
            assert self.read(CHENSET) == 1 and self.read(VCOM) and self.read(DISP)
            assert self.ticks_read >= 3
        elif addr == CHENCLR:
            assert value == 1 and self.selected_at is None
            assert self.wire == b'\x20\0' and self.read(SPI + 0x54c) == 2
            assert not self.read(SPI + 0x500) and not self.read(SPI + 0x544)
            assert not self.read(SPI + 0x548) and not self.read(SPI + 0x118)
            assert self.read(SPI + 0x508) == self.read(SPI + 0x50c) == 1 << 31
            # Simulate a last rising edge racing the route disable.
            self.advance(1)
            assert self.edges & 1
            self.set(CHENSET, 0x80 | int(self.fault == 'ppi'))
            self.set(ISPR1, 0x30)
            self.set(ISER1, 0x30)
            self.set(COMPARE, 1)
        elif addr in (ICER1, ICPR1):
            assert value == 16 and self.read(CHENSET) == 0x80
            if addr == ICPR1:
                assert self.read(RTC + 4) == 1 and not self.read(TICK)
            if self.fault != 'pending' or addr != ICPR1:
                reg = ISER1 if addr == ICER1 else ISPR1
                self.set(reg, self.read(reg) & ~value)
        elif addr in (VCOM, DISP):
            assert ICPR1 in self.steps and value == 0
            assert bool(self.read(VCOM)) == (addr == VCOM) and self.read(DISP)
            assert not self.read(P0 + 0x504) & ((1 << 25) | (1 << 8) | (1 << 6) | (1 << 4))
            assert not self.read(P1 + 0x504) & (1 << 9)

    def write(self, cpu, access, addr, size, value, data):
        if self.final:
            if addr == SPI + 0x10 and self.fault in ('timeout', 'stalled'):
                return
            if addr == SPI + 0x14 and self.fault == 'timeout':
                self.set(SPI + 0x104, 1)
            if addr in (RTC + 0x308, RTC + 0x348):
                assert self.read(CHENSET) == 0x80
                assert value == (1 if addr == RTC + 0x348 else 1 << 16)
                self.set(addr - 4, self.read(addr - 4) & ~value)
            if addr == RTC + 4:
                assert value == 1 and ICER1 in self.steps and self.read(VCOM)
        super().write(cpu, access, addr, size, value, data)


def main():
    image = (Path(__file__).resolve().parents[1] / 'target/clock/lcd-probe.bin').read_bytes()
    u = Probe(image, 0xa5)
    assert u.exercise(None) == OK
    assert u.read(CHENSET) == 0x80 and u.read(ISER1) == u.read(ISPR1) == 0x20
    assert not any(u.read(reg) for reg in (VCOM, DISP, TICK, COMPARE, RTC + 0x304, RTC + 0x344))
    assert u.read(0x40000418) == 0x10001 and not u.read(0x4000000c)
    # Count retired instructions in the CPU delay loops. These are regression
    # checks on the emitted code, not elapsed times or pin measurements.
    assert u.steps[CHENCLR] - u.steps[SPI + 0x10] >= 41*64*2
    assert u.steps[VCOM] - u.steps[ICER1] >= 64*64*2
    assert u.count - u.steps[DISP] >= 35*64*2

    faults = dict(fork=CLOCK, latch=TRANSFER, frequency=TRANSFER, stale=CLOCK, frozen=CLOCK,
                  short=TRANSFER, timeout=TRANSFER, stalled=STALLED, disconnect=TRANSFER,
                  ppi=CLOCK, compare=CLOCK, pending=CLOCK, disp=CLOCK)
    for fault, expected in faults.items():
        u = Probe(image, 0x5a)
        status = u.exercise(fault)
        assert status == expected, (fault, hex(status))
        assert u.selected_at is None
        if fault in ('fork', 'latch', 'frequency', 'stale', 'frozen'):
            assert not u.steps and not u.wire
        if fault == 'stalled':
            assert not u.read(SPI + 0x104) and u.read(SPI + 0x544)
        if fault not in ('compare', 'pending', 'disp'):
            assert u.read(CHENSET) & 1 and u.read(VCOM) and u.read(DISP)
            assert not u.read(RTC + 4)
    print(f'Planned LCD stop passed in Thumb emulation with final tick, pending wake and {len(faults)} faults.')


if __name__ == '__main__':
    main()
