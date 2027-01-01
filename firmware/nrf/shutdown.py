"""Exercise planned D2 LCD shutdown in isolation, with scripted MMIO."""
from pathlib import Path

from unicorn import UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE
from unicorn.arm_const import UC_ARM_REG_R0

from emulate import GPIOTE, Machine, P0, P1, PPI, RTC, SPI, TIMER3

TICK, COMPARE = RTC + 0x100, RTC + 0x140
CHEN, CHENCLR = PPI + 0x500, PPI + 0x508
SCS_CONFIG = GPIOTE + 0x518
ISER1, ICER1, ISPR1, ICPR1 = 0xe000e104, 0xe000e184, 0xe000e204, 0xe000e284
VCOM, DISP = GPIOTE + 0x510, GPIOTE + 0x514
OK, CLOCK, TRANSFER, STALLED = 0x600d, 0xdead, 0xbad, 0xdead0001


class Probe(Machine):
    final = False

    def lcd_size(self):
        return 2 if self.final else super().lcd_size()

    def exercise(self, fault):
        self.fault = fault
        self.release_attempts = 0
        self.stopped = False
        self.count = 0
        if fault is None:
            # Install before the first translation of the shared delay loop.
            self.cpu.hook_add(UC_HOOK_CODE, self.instruction)
        self.execute(self.read(4))
        self.receive_lcd()
        assert self.dirty == 1 and self.pixel(0, 0)
        assert self.read(ISER1) == 16 and self.read(RTC + 0x304) == 1 << 16
        assert self.read(RTC + 0x540) == 460801
        self.advance(460800)
        if fault == 'wrap':
            self.set(RTC + 0x504, 0xffffff)
        self.set(COMPARE, 1)
        self.final = True
        self.ticks_read = self.count = 0
        self.steps = {}
        self.short_spi = fault == 'short'
        if fault == 'fork':
            self.set(PPI + 0x910, 0)
        if fault == 'latch':
            self.set(P1 + 0x504, self.read(P1 + 0x504) | (1 << 9))
        if fault == 'shorts':
            self.set(SPI + 0x200, 1 << 17)
        if fault == 'frequency':
            self.set(SPI + 0x524, 0x10000000)
        self.capture_skew = {'early_end': -2, 'late_end': 9}.get(fault, 0)
        for addr in (TICK, SCS_CONFIG, DISP, SPI + 0x508, SPI + 0x50c, COMPARE, RTC + 0x508):
            self.cpu.hook_add(UC_HOOK_MEM_READ, self.sample, begin=addr, end=addr+3)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=SCS_CONFIG, end=SCS_CONFIG+3)
        for addr in (CHENCLR, ICER1, ICPR1, VCOM, DISP, TIMER3):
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
            elif self.fault == 'race' and self.ticks_read == 1:
                self.advance(1)
            elif self.ticks_read == 3 and self.fault != 'frozen':
                assert not self.read(TICK)
                if self.fault == 'false_tick':
                    self.set(TICK, 1)
                    return
                self.advance(1)
                # Inject after the initial checks, while waiting to clear.
                faults = {
                    'counter_reset': (RTC + 0x504, 0),
                    'late_mosi': (SPI + 0x50c, 4),
                    'late_miso': (SPI + 0x510, 6),
                    'late_frequency': (SPI + 0x524, 0x10000000),
                    'late_rx': (SPI + 0x538, 1),
                    'late_fork': (PPI + 0x910, 0),
                    'late_latch': (P1 + 0x504, self.read(P1 + 0x504) | (1 << 9)),
                }
                if self.fault in faults:
                    self.set(*faults[self.fault])
        elif addr == RTC + 0x508 and not self.stopped:
            self.set(addr, 255)
        elif addr == SCS_CONFIG and self.release_attempts:
            if self.fault == 'release' or (self.fault == 'retry' and self.release_attempts == 1):
                self.set(SCS_CONFIG, 0x10803)
        elif addr == DISP and self.fault == 'disp' and DISP in self.steps:
            self.set(DISP, 0x11903)
        elif addr == SPI + 0x50c and self.fault == 'drift' and self.wire:
            self.set(addr, 4)  # route changed before disconnect
        elif addr == SPI + 0x508 and self.fault == 'disconnect' and self.wire:
            self.set(addr, 4)
        elif addr == COMPARE and self.fault == 'compare' and ICER1 in self.steps:
            self.set(COMPARE, 1)

    def observe(self, cpu, access, addr, size, value, data):
        if addr == CHENCLR and value == 30:
            return  # release the four pulse routes, preserve inversion
        if addr in (ICER1, ICPR1) and CHENCLR not in self.steps:
            # wait_for_refresh consumes its own deadline before T5.
            assert value == 16
            reg = ISER1 if addr == ICER1 else ISPR1
            self.set(reg, self.read(reg) & ~value)
            return
        self.steps[addr] = self.count
        if addr == TIMER3:
            assert self.read(CHEN) & 1 == 1 and self.read(VCOM) and self.read(DISP)
            assert self.ticks_read >= 3
            assert not self.read(ISER1) and not self.read(RTC + 0x304)
        elif addr == CHENCLR:
            assert value == 1 and self.selected_at is None
            assert self.wire == b'\x20\0' and self.read(SPI + 0x54c) == 2
            assert not self.read(SPI + 0x500) and not self.read(SPI + 0x544)
            assert not self.read(SPI + 0x548) and not self.read(SPI + 0x118)
            assert self.read(SPI + 0x508) == self.read(SPI + 0x50c) == 1 << 31
            # Simulate a last rising edge racing the route disable.
            self.advance(1)
            assert self.edges & 1 == int(self.fault != 'race')
            self.set(CHEN, 0x80 | int(self.fault == 'ppi'))
            self.set(ISPR1, 0x30)
            self.set(ISER1, 0x30)
            self.set(COMPARE, 1)
        elif addr in (ICER1, ICPR1):
            assert value == 16 and self.read(CHEN) == 0x80
            if addr == ICPR1:
                assert not self.read(TICK)
            if self.fault != 'pending' or addr != ICPR1:
                reg = ISER1 if addr == ICER1 else ISPR1
                self.set(reg, self.read(reg) & ~value)
        elif addr in (VCOM, DISP):
            assert ICPR1 in self.steps and value == 0
            assert bool(self.read(VCOM)) == (addr == VCOM) and self.read(DISP)
            assert not self.read(P0 + 0x504) & ((1 << 25) | (1 << 8) | (1 << 6) | (1 << 4))
            assert not self.read(P1 + 0x504) & (1 << 9)

    def scs(self, high):
        super().scs(high)
        if self.final and not high:
            self.release_at = self.count

    def write(self, cpu, access, addr, size, value, data):
        if self.final:
            if addr == CHENCLR and value == 1:
                return  # observe() injects the racing last tick
            if addr == PPI + 0x504 and self.fault == 'select':
                self.set(SCS_CONFIG, 0)
            if addr == SCS_CONFIG and not value:
                self.release_attempts += 1
            if addr == SPI + 0x118 and not self.wire:
                # After staging and before any descriptor readback, model
                # a bad pointer or the length retained from the last line.
                assert self.read(SPI + 0x548) == 2
                if self.fault == 'ptr':
                    self.set(SPI + 0x544, self.read(SPI + 0x544) + 4)
                if self.fault == 'length':
                    self.set(SPI + 0x548, 20)
            if addr == SPI + 0x10 and self.fault in ('timeout', 'stalled'):
                return
            if addr == SPI + 0x14 and self.fault == 'timeout':
                self.set(SPI + 0x104, 1)
            if addr in (RTC + 0x308, RTC + 0x348):
                if CHENCLR in self.steps:
                    assert self.read(CHEN) == 0x80
                else:
                    assert addr == RTC + 0x308 and self.read(CHEN) == 1
                assert value == (1 if addr == RTC + 0x348 else 1 << 16)
                self.set(addr - 4, self.read(addr - 4) & ~value)
            if addr == RTC + 4:
                assert value == 1 and ICER1 in self.steps and self.read(VCOM)
                self.stop_at = self.count
                self.stopped = self.fault != 'stop'
        super().write(cpu, access, addr, size, value, data)


def main():
    image = (Path(__file__).resolve().parents[1] / 'target/clock/lcd-probe.bin').read_bytes()
    u = Probe(image, 0xa5)
    assert u.exercise(None) == OK
    assert u.read(CHEN) == 0x80 and u.read(ISER1) == u.read(ISPR1) == 0x20
    assert not any(u.read(reg) for reg in (VCOM, DISP, TICK, COMPARE, RTC + 0x304, RTC + 0x344))
    assert u.read(0x40000418) == 0x10001 and not u.read(0x4000000c)
    # Count retired instructions in the CPU delay loops. These are regression
    # checks on the emitted code, not elapsed times or pin measurements.
    assert u.stopped and not u.read(RTC + 0x508)
    assert u.pulses == [(4, 16, 48, 60), (4, 16, 336, 348), (4, 16, 48, 60)]
    assert not u.read(SCS_CONFIG) and not u.timer_powered
    assert u.steps[CHENCLR] - u.release_at >= 38*64*2
    assert u.steps[VCOM] - u.stop_at >= 64*64*2
    assert u.count - u.steps[DISP] >= 35*64*2

    for case in ('race', 'wrap'):
        u = Probe(image, 0x5a)
        assert u.exercise(case) == OK and u.stopped and u.wire == b'\x20\0'
        assert u.read(RTC + 0x504) == (1 if case == 'wrap' else 460804)

    faults = dict(false_tick=CLOCK, counter_reset=CLOCK, late_mosi=TRANSFER, late_miso=TRANSFER,
                  late_frequency=TRANSFER, late_rx=TRANSFER, late_fork=CLOCK, late_latch=TRANSFER,
                  drift=TRANSFER, fork=CLOCK, latch=TRANSFER, frequency=TRANSFER, stale=CLOCK, frozen=CLOCK,
                  short=TRANSFER, timeout=TRANSFER, stalled=STALLED, disconnect=TRANSFER,
                  early_end=TRANSFER, late_end=TRANSFER,
                  select=TRANSFER, release=STALLED, retry=TRANSFER, ptr=TRANSFER, length=TRANSFER, shorts=TRANSFER,
                  ppi=CLOCK, compare=CLOCK, pending=CLOCK, disp=CLOCK, stop=CLOCK)
    for fault, expected in faults.items():
        u = Probe(image, 0x5a)
        status = u.exercise(fault)
        assert status == expected, (fault, hex(status), u.steps, u.wire, u.ticks_read,
                                    u.read(SPI + 0x548), u.read(SPI + 0x54c), u.selected_at)
        assert u.selected_at is None and not u.timer_powered, fault
        if fault in ('stalled', 'timeout', 'release', 'retry', 'early_end', 'late_end'):
            # The final pulse ended under timer control even with no SPI
            # completion or with a failed return to the GPIO latch.
            assert len(u.pulses) == 3 and u.pulses[-1][-1] == 60
        if fault in ('release', 'retry'):
            assert u.release_attempts == 2 and not u.read(SPI + 0x500)
            assert u.wire == b'\x20\0' and CHENCLR not in u.steps
        if fault in ('late_mosi', 'late_miso', 'late_frequency', 'late_rx', 'late_fork',
                     'late_latch', 'false_tick', 'counter_reset', 'fork', 'latch', 'frequency',
                     'stale', 'frozen', 'select', 'ptr', 'length', 'shorts'):
            assert not u.steps and not u.wire, (fault, u.steps, u.wire)
        if fault in ('early_end', 'late_end'):
            assert u.wire == b'\x20\0' and CHENCLR not in u.steps
        if fault == 'drift':
            assert u.wire == b'\x20\0' and CHENCLR not in u.steps
            assert u.read(SPI + 0x50c) == 4
        if fault == 'stalled':
            assert not u.read(SPI + 0x104) and u.read(SPI + 0x544)
        if fault not in ('compare', 'pending', 'disp', 'stop'):
            assert u.read(CHEN) & 1 and u.read(VCOM) and u.read(DISP)
            assert not u.stopped
    print(f'Planned LCD stop passed in Thumb emulation with final tick, pending wake and {len(faults)} faults.')


if __name__ == '__main__':
    main()
