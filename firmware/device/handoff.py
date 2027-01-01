"""Exercise the signed clock, reset and fallback against scripted nRF registers."""
import subprocess
import sys

from unicorn import UcError, UC_HOOK_BLOCK, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_ALL, UC_PROT_READ
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_MSP, UC_ARM_REG_PC,
                               UC_ARM_REG_PRIMASK, UC_ARM_REG_R0)

from fixture import (CLOCK, INPUT, MAILBOX, RNG, ROOT, SECOND, SEED, TARGET, VECTORS,
                     blank, inputs, link_samples, unowned_snapshot, update)

sys.path.insert(0, str(ROOT / 'nrf'))
from emulate import KEYS, Machine, P0, P1, PPI, SPI, RTC, TIMER3


READY = 0x4001e400
CONFIG = 0x4001e504
ERASEPAGE = 0x4001e508
VTOR = 0xe000ed08
WDT = 0x40010000
RUNSTATUS = WDT + 0x400
ACL = 0x4001e800
# Independent nRF52840 register map in programming order.
LOCKS = ((ACL, 0), (ACL+4, 0x80000), (ACL+8, 1),
         (ACL+16, 0x80000), (ACL+20, 0x63000), (ACL+24, 1))
RTC1 = 0x40011000

# Each pair is (exclusive end tick, active-low keys pressed as a bit mask).
# Initially KEY2 alone, release all, stagger the two outside keys, then
# release them after 5.2 seconds. The nRF firmware judges the gesture.
ACTIVATE_KEYS = ((64, 2), (140, 0), (1400, 2))
WIPE_KEYS = ((64, 2), (140, 0), (190, 1), (5520, 5))
CANCEL_KEYS = ((64, 2), (140, 0), (200, 2))


class PowerCut(Exception):
    """The simulated battery disconnected during a flash operation."""


class Board(Machine):
    """Reset CPU, RAM and registers. External LCD pixels can outlive the MCU."""

    def __init__(self, flash, *, stall=False, cut_after=None, watchdog_fault=False,
                 rng=None, pixels=None, stall_clear=False):
        super().__init__(flash, 0xa5)
        if pixels is not None:
            self.screen = pixels.copy()
        self.rtc1_ready = False
        self.pending_clears = []
        self.observed_idle = False
        self.stall_clear = stall_clear
        self.stall_qr = False
        self.missing_tick = False
        self.lose_power_on_tick = False
        self.lose_power_on_scrub = False
        self.pof_at_scrub = None
        self.lose_power_on_lock = False
        self.lose_power_on_page = None
        self.lose_power_on_word = None
        self.rng = rng
        self.link_rng = False
        self.draws = 0
        self.lose_power_on_draw = None
        self.acl_writes = []
        self.acl_fault = None
        self.stall = stall
        self.watchdog_fault = watchdog_fault
        self.cut_after = cut_after
        self.ticks = 0
        self.running = False
        self.transfers = 0
        self.pages = []
        self.words = 0
        self.entered = None
        self.cpu.mem_map(MAILBOX, 4096)
        self.cpu.mem_map(0x10000000, 4096, UC_PROT_READ)
        self.entry_hook = self.cpu.hook_add(UC_HOOK_BLOCK, self.enter, begin=0x40000, end=0xdffff)
        self.cpu.mem_protect(0x40000, 0xc0000, UC_PROT_ALL)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=0x40000, end=0xfffff)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=RNG, end=RNG + 0xfff)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=WDT, end=WDT + 0xfff)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.ready, begin=READY, end=READY)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.acl_write, begin=ACL, end=ACL + 127)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.acl_read, begin=ACL, end=ACL + 127)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=RTC1, end=RTC1 + 0xfff)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.sample, begin=RTC1 + 0x504, end=RTC1 + 0x504)

    def retain_pins(self):
        """Simulate GPIO retained across System OFF. Peripherals are reset."""
        self.pending_clears = [(P0, 0x0ab00150), (P1, 0xe200)]
        for port, width, output in ((P0, 32, 0xfeffffff), (P1, 16, 0xfefe)):
            self.set(port + 0x504, output)
            self.set(port + 0x524, 1)
            for bit in range(width):
                self.set(port + 0x700 + bit*4, 0x3000d)
        # The first command read must follow cleanup even if no flash
        # operation or LCD transfer ever occurs.
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.before_command, begin=MAILBOX, end=MAILBOX)

    def before_command(self, cpu, access, addr, size, value, data):
        self.check_idle_pins()
        self.observed_idle = True

    def check_idle_pins(self):
        assert not self.pending_clears and not self.divider and not self.rgb()
        for bank, size, low, high, released, keys in (
            (P0, 32, 0x0ab00150, 0x01000000, 0x1449f8ac, 0),
            (P1, 16, 0xe200, 0x0101, 0, 0x1c00),
        ):
            assert self.read(bank + 0x504) == ((1 << size)-1) ^ low
            assert self.read(bank + 0x524) == 0
            for bit in range(size):
                pin = 1 << bit
                expected = 0x3000d  # untouched RESET, XL, NFCT and NC
                if pin & low:
                    expected = 0x303 if (bank, bit) == (P0, 25) else 3
                elif pin & high:
                    expected = 0x103
                elif pin & released:
                    expected = 2
                elif pin & keys:
                    expected = 0
                assert self.read(bank + 0x700 + 4*bit) == expected, (bank, bit)

    def gpio(self, cpu, access, addr, size, mask, port):
        if self.pending_clears:
            assert addr == port + 0x50c and (port, mask) == self.pending_clears.pop(0)
            if port == P1:
                # No clock, pull or drive into a bank as it loses power.
                for bit in (14, 16, 19, 22, 28):
                    assert self.read(P0 + 0x700 + 4*bit) == 2
                assert self.read(P0 + 0x750) == 3
        super().gpio(cpu, access, addr, size, mask, port)
        if self.entered is None and not self.edges:
            assert not self.read(P0 + 0x504) & (1 << 25)
            if not self.pending_clears:
                assert not self.read(P1 + 0x504) & (1 << 9)

    def scs(self, high):
        start = self.selected_at
        super().scs(high)
        if not high:
            if self.wire[start:] == b'\x20\0' and not self.short_spi:
                # Model the glass accepting a complete clear on SCS falling.
                # Suppressing DISP or resetting the MCU alone never does this.
                self.screen[:] = [b'\xff'*16]*128

    def acl_write(self, cpu, access, addr, size, value, data):
        assert size == 4 and not self.entered and not self.read(RUNSTATUS)
        assert self.read(CONFIG) == 0 and self.read(READY) == 1
        assert (addr, value) == LOCKS[len(self.acl_writes)]
        self.acl_writes.append((addr, value))
        if self.lose_power_on_lock and len(self.acl_writes) == len(LOCKS):
            self.set(MAILBOX + 9*4, 0)

    def acl_read(self, cpu, access, addr, size, value, data):
        if addr == self.acl_fault and any(a == addr for a, _ in self.acl_writes):
            self.set(addr, 0)

    def check_acl(self):
        assert tuple(self.acl_writes) == LOCKS
        assert all(self.read(addr) == value for addr, value in LOCKS)

    def enter(self, cpu, addr, size, data):
        # Stop observing before the clock changes its own registers or RAM.
        cpu.hook_del(self.entry_hook)
        self.check_acl()
        vectors = self.read(VTOR)
        assert vectors in VECTORS.values()
        assert addr | 1 == self.read(vectors + 4)
        assert cpu.reg_read(UC_ARM_REG_MSP) == self.read(vectors)
        assert cpu.reg_read(UC_ARM_REG_PRIMASK) == 1
        assert cpu.reg_read(UC_ARM_REG_LR) == 0
        assert [cpu.reg_read(UC_ARM_REG_R0 + i) for i in range(13)] == [0, addr | 1] + [0]*11
        # Machine starts with 0xa5 in every byte. No carve-out for the loader
        # stack, .bss, simulated QR pixels, or the signed upload buffer.
        assert cpu.mem_read(0x20000000, 0x40000) == bytes(0x40000)
        # Observe before the very first instruction of the application.
        assert self.transfers == 1 and self.wire == b'\x20\0'
        assert self.selected_at is None and self.screen == [b'\xff'*16]*128
        assert not self.edges and not self.read(PPI + 0x500)
        assert not self.read(0x40006518) and not self.timer_powered
        for offset in (0x200, 0x540, 0x544, 0x548, 0x54c, 0x140, 0x144, 0x148, 0x14c):
            assert not self.read(TIMER3 + offset)
        for chan in range(1, 5):
            assert not self.read(PPI + 0x510 + chan*8) and not self.read(PPI + 0x514 + chan*8)
        assert all(self.read(SPI + k) == 0 for k in (0x500, 0x544, 0x548, 0x118))
        assert all(self.read(SPI + k) & (1 << 31) for k in (0x508, 0x50c))
        self.wire.clear()  # Start a fresh record for the clock's own display init.
        self.entered = vectors

    def sample(self, cpu, access, addr, size, value, data):
        if self.running:
            self.ticks += 2
            self.set(addr, self.ticks)
            self.set_keys()
            if self.ticks == self.lose_power_at:
                self.set(MAILBOX + 9*4, 0)

    def set_keys(self):
        pressed = next((mask for end, mask in self.gesture if self.ticks < end), 0)
        self.set(KEYS, (pressed ^ 7) << 10)

    def ready(self, cpu, access, addr, size, value, data):
        if self.words == self.cut_after:
            assert self.read(CONFIG) == 1
            raise PowerCut
        # A pending erase completes when the loader next polls READY.
        page = self.read(ERASEPAGE)
        if page:
            assert 0x40000 <= page < 0x100000 and page % 4096 == 0
            assert self.read(CONFIG) == 2 and self.read(VTOR) == 0
            if self.enrolling:
                assert self.edges and self.transfers == 1 and not self.wire
            cpu.mem_write(page, b'\xff'*4096)
            self.set(ERASEPAGE, 0)
            self.pages.append(page)
            if len(self.pages) == self.lose_power_on_page:
                self.set(MAILBOX + 9*4, 0)

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        if addr < 0x100000:
            if self.enrolling:
                assert self.edges and self.transfers == 1 and not self.wire
            assert not self.acl_writes
            assert 0x40000 <= addr < 0xe3000 and addr % 4 == 0
            assert self.read(CONFIG) == 1 and self.read(VTOR) == 0
            assert self.read(addr) == 0xffffffff
            self.words += 1
            if self.words == self.lose_power_on_word:
                self.set(MAILBOX + 9*4, 0)
        elif RTC1 <= addr < RTC1 + 0x1000:
            if addr == RTC1:
                assert self.gesture and value == 1
                assert self.read(RTC1 + 0x508) == 31
                assert self.read(0x40000418) == 0x10001
                self.running = True
            elif addr == RTC1 + 4 and value == 0:
                assert self.read(0x40000418) == 0x10001 and not self.running
                self.rtc1_ready = True
            elif addr == RTC1 + 0x508:
                assert self.rtc1_ready
            elif addr == RTC1 + 4:
                assert value == 1
                self.running = False
        elif RNG <= addr < RNG + 0x1000:
            assert self.rng is not None and self.read(VTOR) == self.read(CONFIG) == 0
            if addr == RNG:
                assert value == self.read(RNG + 0x200) == self.read(RNG + 0x504) == 1
                assert self.read(RNG + 0x100) == 0
                # VALRDY stops the peripheral. A short stream models a stall.
                if self.draws < len(self.rng):
                    self.set(RNG + 0x508, self.rng[self.draws])
                    self.set(RNG + 0x100, 1)
                    self.draws += 1
                    if self.draws == self.lose_power_on_draw:
                        self.set(MAILBOX + 9*4, 0)
        elif WDT <= addr < WDT + 0x1000:
            self.check_acl()
            assert self.read(VTOR) == self.read(CONFIG) == self.read(RUNSTATUS) == 0
            assert self.read(0x40000418) == 0x10001
            assert addr in (WDT, WDT + 0x504, WDT + 0x508, WDT + 0x50c)
            if addr == WDT:
                assert value == 1 and self.words > 0
                assert self.read(WDT + 0x504) == 4*32768 - 1
                assert self.read(WDT + 0x508) == self.read(WDT + 0x50c) == 1
                if not self.watchdog_fault:
                    self.set(RUNSTATUS, 1)
        elif addr == RTC and self.enrolling:
            if self.missing_tick:
                return
            if self.lose_power_on_tick:
                self.set(MAILBOX + 9*4, 0)
        elif addr == SPI + 0x10:
            self.transfers += 1
            if self.enrolling and self.edges:
                assert self.words and self.read(CONFIG) == 0
                if self.stall_qr:
                    return
            scrub = self.entered is None and not self.enrolling
            if scrub and self.pof_at_scrub:
                self.set(self.pof_at_scrub, 1)
            if scrub and self.lose_power_on_scrub:
                self.set(MAILBOX + 9*4, 0)
            if (scrub and self.stall_clear) or (not scrub and self.stall):
                return  # neither END nor STOPPED will arrive
        super().write(cpu, access, addr, size, value, data)

    @property
    def enrolling(self):
        return self.draws != 0 and not self.link_rng

    def reset(self, cmd=0, data=b'', link_stream=None, confirmation=(0, 0), *,
              wrong_id=False, reset_pin=None, keys=(), lose_power_at=None, power=True):
        if link_stream is not None:
            assert self.rng is None and cmd in (2, 3, 6)
            self.rng = link_stream
            self.link_rng = True
        self.gesture = keys
        self.lose_power_at = lose_power_at
        self.set_keys()
        for addr, value in inputs(cmd, data, power=power, confirmation=confirmation).items():
            self.set(addr, value)
        if reset_pin is not None:
            self.set(0x10001204, reset_pin)
        if wrong_id:
            self.set(0x10000060, 0)
        if data:
            self.cpu.mem_write(INPUT, data)
        try:
            self.execute(self.read(4), limit=150_000_000)
        except (AssertionError, UcError):
            pc = self.cpu.reg_read(UC_ARM_REG_PC)
            print('Failed boot', hex(pc), 'state', self.read(MAILBOX + 8),
                  'entry', self.entered, 'ACL fault', hex(self.acl_fault or 0), 'ACL writes', self.acl_writes,
                  'WDT', self.read(RUNSTATUS), 'VTOR', self.read(VTOR),
                  'LR', hex(self.cpu.reg_read(UC_ARM_REG_LR)), flush=True)
            if 0 <= pc < 0x40000:
                subprocess.run(['arm-none-eabi-objdump', '-d', f'--start-address={max(0, pc-48)}',
                                f'--stop-address={pc+48}',
                                TARGET / 'thumbv7em-none-eabihf/release/loader'], check=False)
            raise
        assert self.read(CONFIG) == 0 and not self.running
        if self.rng is not None:
            assert self.read(RNG + 4) == 1
            assert self.read(RNG + 0x100) == self.read(RNG + 0x200) == 0
        self.result = self.read(MAILBOX + 8)
        self.version = self.read(MAILBOX + 24)
        self.vectors = self.read(VTOR)
        assert self.vectors == self.read(MAILBOX + 28)
        return bytes(self.cpu.mem_read(0, 0x100000))

    def unowned(self):
        pins = self.read(0x10001200), self.read(0x10001204)
        return unowned_snapshot(self.cpu.mem_read(0, 0x100000), pins)

    def check_handoff(self, slot, version, trial):
        assert self.result == (2 if trial else 7)
        assert self.read(RUNSTATUS) == int(trial)
        assert self.read(MAILBOX) == 0
        vectors = VECTORS[slot]
        assert self.entered == vectors
        assert (self.vectors, self.version) == (vectors, version)
        payload = (CLOCK / f'{slot}.bin').read_bytes()
        assert self.cpu.mem_read(vectors, len(payload)) == payload
        assert vectors + 256 <= self.cpu.reg_read(UC_ARM_REG_PC) < vectors + len(payload)

    def health(self):
        # A trusted harness observes the clock. The application cannot use
        # the transport to confirm itself. This is not hardware isolation.
        self.check_clock()
        assert self.delay == 127 and not self.pixel(2, 2) and not self.pixel(4, 111)
        self.compare()
        assert self.delay == 128 and self.pixel(4, 111) and 0 < self.dirty < 128
        self.edge(1)
        self.edge(1)
        # Inspect the minute wake target without sleeping past the trial.
        assert self.delay == 7680 - self.edges and not self.pixel(4, 120)
        if not self.read(RUNSTATUS):
            self.compare()
            assert self.delay == 7680
        assert self.samples == 0
        self.adc_code = 1536  # Simulated 3600 mV under load.
        self.edge(1)
        zero = [14, 17, 17, 17, 17, 17, 14]
        assert self.samples == 1 and self.voltage_glyphs() == [
            [30, 1, 1, 14, 1, 1, 30], [14, 16, 16, 30, 17, 17, 14], zero, zero]
        return self.vectors, self.version


def check_qr_refresh(u, expected):
    """No new key generation or journal writes while an owner reads the QR."""
    period = 128 * 60 * 60
    mask = 0xffffff
    writes = (u.words, u.pages.copy(), u.draws)
    assert u.read(0xe000e104) == 1 << 4 and u.read(RTC + 0x304) == 1 << 16
    assert u.read(RTC + 0x540) == period+1
    u.advance(period-12)
    u.execute()  # unrelated wake
    assert not u.wire and u.read(RTC + 0x540) == period+1
    for hours in (1, 36, 37):
        # Jump ahead on the second pass to exercise delayed service and
        # rearming across the 24-bit wrap with the same retained framebuffer.
        u.screen = [bytes(16)]*128
        u.advance(hours*period + 1 - u.edges)
        u.set(RTC + 0x140, 1)
        u.execute(limit=8_000_000)
        u.receive_lcd()
        assert u.dirty == 128 and u.screen == expected
        assert u.read(RTC + 0x540) == ((hours+1)*period+1) & mask
        assert not u.read(RTC + 0x140)
        assert writes == (u.words, u.pages, u.draws) and u.read(MAILBOX + 8) == 4
    # A short transfer must signal failure, not retry on every wake.
    u.short_line = True
    u.advance(period)
    u.set(RTC + 0x140, 1)
    u.pending_wakes(keys=False)
    u.execute(limit=48_000_000)
    assert u.read(MAILBOX + 8) == 0xed and not u.rgb()
    assert u.rgb_events == [(u.edges, 'red')]*3
    assert writes == (u.words, u.pages, u.draws)
    assert u.read(SPI + 0x500) == 0 and u.selected_at is None
    u.check_parked(keys=False)
    print('Rewrote simulated QR across wake, RTC wrap and short DMA without owner changes.')


def check_unowned(flash):
    """Observe the fixture before first boot. No command can re-blank a watch."""
    pins = (18, 18)
    assert Board(flash).unowned()
    for invalid in [(18,), (18, 17), (0xffffffff, 18), (0x80000012, 18)]:
        assert not unowned_snapshot(flash, invalid)
    assert not unowned_snapshot(flash[:-1], pins)
    assert not unowned_snapshot(flash+b'\xff', pins)
    # One changed byte in each region, including the end of user storage.
    for offset in (4, 0x3ffff, 0x40000, 0x90000, 0xe0000, 0xe1000, 0xe2000, 0xe3000, 0xfffff):
        dirty = bytearray(flash)
        dirty[offset] ^= 1
        assert not unowned_snapshot(dirty, pins)


def main():
    flash = blank()
    check_unowned(flash)
    u = Board(flash)
    u.retain_pins()
    prior = u.cpu.mem_read(P0, 0xC00)
    assert u.reset(wrong_id=True) == flash and u.result == 0xee
    assert not u.observed_idle and u.cpu.mem_read(P0, 0xC00) == prior
    for scenario in ('idle', 'watchdog', 'power', 'routing'):
        retained = Board(flash)
        retained.retain_pins()
        if scenario == 'watchdog':
            retained.set(RUNSTATUS, 1)
        saved = retained.reset(power=scenario != 'power',
                               reset_pin=17 if scenario == 'routing' else 18)
        assert saved == flash and retained.result == (8 if scenario == 'idle' else 0xee)
        assert retained.observed_idle and not retained.transfers
        retained.check_idle_pins()
    print('Retained D2 GPIO cleared before boot, power, watchdog and reset-routing exits.')
    for pin in (0xffffffff, 17, 0x80000012):
        unprovisioned = Board(flash)
        assert unprovisioned.reset(reset_pin=pin) == flash
        assert unprovisioned.result == 0xee and not unprovisioned.pages
        assert not unprovisioned.unowned()
    # Reboot repeatedly on incidental power. The RNG hook fails on
    # any access when no entropy fixture is installed. A pending host
    # command cannot substitute for local consent.
    for cmd, gesture, expected in [
        (0, (), 8), (0, (), 8), (2, (), 0xee), (6, (), 0xee), (5, (), 0xee),
        (0, ((16000, 2),), 8), (0, ((1400, 2),), 8), (0, CANCEL_KEYS, 8),
        (0, WIPE_KEYS, 8), (6, CANCEL_KEYS, 8), (0, ((64, 2), (140, 0), (16000, 2)), 8),
    ]:
        idle = Board(flash)
        assert idle.reset(cmd, keys=gesture) == flash and idle.result == expected
        assert idle.unowned() and not idle.entered and not idle.transfers
        assert not idle.words and not idle.pages and not idle.draws
    no_clock = Board(flash)
    no_clock.set(0x40000418, 0x10000)
    assert no_clock.reset(keys=ACTIVATE_KEYS) == flash and no_clock.result == 0xec
    assert no_clock.rgb_events == [(0, 'red')]*2 and not no_clock.rgb()
    assert no_clock.unowned() and not no_clock.transfers and not no_clock.draws
    weak = Board(flash)
    assert weak.reset(keys=ACTIVATE_KEYS, lose_power_at=800) == flash
    assert weak.result == 0xee and weak.unowned() and not weak.draws
    late = Board(flash, rng=SEED)
    late.lose_power_on_draw = 32
    assert late.reset(keys=ACTIVATE_KEYS) == flash and late.result == 0xee
    assert late.draws == 32 and late.unowned() and not late.transfers
    print('Incidental boots, command-only activation, bad gestures and power loss left no owner.')
    for data in (b'', SEED[:17], bytes([0x33])*32):
        fault = Board(flash, rng=data)
        fault.set(RNG + 0x100, 1)  # stale ready flag
        assert fault.reset(keys=ACTIVATE_KEYS) == flash and fault.result == 0xee
        assert not fault.pages and not fault.words and not fault.transfers
    # Do not claim a watch if the initial clear, the first inversion
    # tick or the final power check failed. Each retry still needs consent.
    for fault, expected in [('stall', 0xea), ('short_spi', 0xea),
                            ('missing_tick', 0xea), ('lose_power_on_tick', 0xee)]:
        blocked = Board(flash, rng=SECOND)
        setattr(blocked, fault, True)
        assert blocked.reset(keys=ACTIVATE_KEYS) == flash and blocked.result == expected, fault
        assert blocked.unowned() and blocked.transfers == 1
        assert not blocked.words and not blocked.pages and not blocked.entered
        count = {'missing_tick': 2, 'lose_power_on_tick': 0}.get(fault, 3)
        assert blocked.rgb_events == [(0, 'red')]*count and not blocked.rgb()
        assert Board(flash).reset() == flash
    print('LCD startup faults and power loss at the first tick left the watch unowned.')

    # A QR transfer error after commit must never expose the credential
    # on the next boot. Only another physical wipe can replace it.
    dark = Board(flash, rng=SECOND)
    dark.stall_qr = True
    unseen = dark.reset(keys=ACTIVATE_KEYS)
    assert dark.result == 0xed and dark.transfers == 2 and unseen != flash
    assert not dark.unowned()
    assert dark.rgb_events == [(1, 'red')]*3 and not dark.rgb()
    locked = Board(unseen)
    assert locked.reset() == unseen and locked.result == 1 and not locked.transfers
    replaced = Board(unseen, rng=SEED)
    replaced.reset(keys=WIPE_KEYS)
    assert replaced.result == 4 and replaced.draws == 32 and replaced.transfers > 1
    assert not replaced.unowned()

    u = Board(flash, rng=SEED)
    flash = u.reset(keys=ACTIVATE_KEYS)
    assert u.result == 4 and u.draws == 32 and u.pages == [0xe0000] and u.words > 0
    assert not u.unowned()
    print('Unowned snapshot rejected unseen enrollment, ordinary enrollment and physical wipe.')

    # Carry actual enrollment pixels through MCU resets. The no-app path
    # leaves the panel dark, but the pixel memory still contains the QR.
    u.receive_lcd()
    pixels = u.screen.copy()
    assert 0 < u.dirty <= 128 and pixels != [b'\xff'*16]*128
    check_qr_refresh(u, pixels)
    dark = Board(flash, pixels=pixels)
    assert dark.reset() == flash and dark.result == 1 and dark.screen == pixels
    assert not dark.transfers and not dark.edges

    # A failed scrub must never enter an app or consume a staged trial.
    blocked = Board(flash, pixels=dark.screen, stall_clear=True)
    staged = blocked.reset(2, update('a', 9, 10), link_samples(10))
    assert blocked.result == 1 and blocked.entered is None and blocked.transfers == 1
    assert not blocked.read(RUNSTATUS) and blocked.screen == pixels and not blocked.edges
    assert blocked.rgb_events == [(0, 'red')]*3 and not blocked.rgb()
    short = Board(staged, pixels=blocked.screen)
    short.short_spi = True
    assert short.reset() == staged and short.result == 1 and short.entered is None
    assert not short.read(RUNSTATUS) and short.transfers == 1 and short.screen == pixels
    weak = Board(staged, pixels=short.screen)
    weak.lose_power_on_scrub = True
    assert weak.reset() == staged and weak.result == 0xee
    assert not weak.words and not weak.pages and weak.entered is None
    assert not weak.acl_writes and weak.transfers == 1
    # nRF52840 anomaly 242. A stale register at reset or a late fault
    # during preparation must not consume or launch this staged trial.
    for reg in (0x40000510, 0x40000108):
        for late in (False, True):
            unsafe = Board(staged)
            if late:
                unsafe.pof_at_scrub = reg
            else:
                unsafe.set(reg, 1)
            assert unsafe.reset() == staged and unsafe.result == 0xee
            assert unsafe.read(reg) == 1 and unsafe.transfers == int(late)
            assert not unsafe.words and not unsafe.pages and not unsafe.acl_writes
            assert unsafe.entered is None and not unsafe.read(RUNSTATUS)
    print('Enabled POF or pending POFWARN blocked flash before and after trial preparation.')
    # After the clear the trial needs a crystal-backed watchdog.
    # A running RC oscillator must not authorize app entry.
    no_timer = Board(staged, pixels=short.screen)
    no_timer.set(0x40000418, 0x10000)
    failed = no_timer.reset()
    assert no_timer.result == 0xef and not no_timer.entered and not no_timer.read(RUNSTATUS)
    assert no_timer.rgb_events == [(0, 'red')]*2 and not no_timer.rgb()
    fallback = Board(failed)
    fallback.reset()
    assert fallback.result == 1 and not fallback.entered and not fallback.rgb_events
    retry = Board(staged, pixels=short.screen)
    retry.retain_pins()
    retry.reset(6)  # an upload request cannot steal a staged boot
    assert retry.observed_idle and not retry.draws
    retry.check_handoff('a', 9, True)
    retry.health()
    print('Preserved the staged trial across stalled and short pre-launch LCD clears.')

    def launch(slot, version, trial=False, stall=False, confirmation=None):
        nonlocal flash
        u = Board(flash, stall=stall)
        if trial:
            # Sign with a new public fixture challenge per transfer.
            index = version + 1
            data = update(slot, version, index)
            flash = u.reset(2, data, link_samples(index))
            assert u.draws == 32
            assert VECTORS[slot] - 512 in u.pages and u.words > 0
        elif confirmation:
            flash = u.reset(5, confirmation=confirmation)
        else:
            flash = u.reset()
        u.check_handoff(slot, version, trial)
        print(f'Clock {slot.upper()} v{version} at {u.vectors:#x}, '
              f'{len(u.pages)} erases, {u.words} programmed words')
        if stall:
            assert u.transfers == 2 and not u.edges and not u.read(RTC + 0x540)
            return None
        return u.health()

    # A retained WDT can expire mid-erase. Even a wipe must wait.
    retained = Board(flash)
    retained.set(RUNSTATUS, 1)
    assert retained.reset(keys=WIPE_KEYS) == flash and retained.result == 0xee
    assert not retained.pages and not retained.words and not retained.vectors

    # Failure to arm consumes a trial, but never reaches app code.
    broken = Board(flash, watchdog_fault=True)
    spent = broken.reset(2, update('a', 10, 11), link_samples(11))
    assert broken.result == 0xef and not broken.vectors and broken.transfers == 1
    recovery = Board(spent)
    flash = recovery.reset()
    assert recovery.result == 1 and not recovery.vectors

    a = launch('a', 11, trial=True)
    launch('a', 11, confirmation=a)

    # A healthy confirmed app needs no journal write. Recheck just
    # before handoff even if no mutation checked the supply for us.
    weak = Board(flash)
    weak.lose_power_on_lock = True
    assert weak.reset() == flash and weak.result == 0xee
    assert not weak.words and not weak.pages and weak.entered is None
    weak.check_acl()
    # Refuse stale protection before dispatch or any other flash access.
    stale = Board(flash)
    stale.set(ACL + 7*16 + 8, 1)
    assert stale.reset() == flash and stale.result == 0xee
    assert not stale.entered and not stale.transfers and not stale.acl_writes
    # Drop each nonzero field after programming, on an ordinary boot.
    for addr, value in LOCKS:
        if not value:
            continue
        refused = Board(flash)
        refused.acl_fault = addr
        assert refused.reset() == flash and refused.result == 0xeb
        assert not refused.read(RUNSTATUS) and not refused.entered
    # An ACL failure after spending a new trial must never run that app.
    # Use a separate snapshot so the normal update tests keep their versions.
    refused = Board(flash)
    refused.acl_fault = ACL + 24
    failed = refused.reset(2, update('b', 12, 13), link_samples(13))
    assert refused.result == 0xeb and not refused.entered and not refused.read(RUNSTATUS)
    assert refused.words and failed != flash
    restored = Board(failed)
    restored.reset()
    restored.check_handoff('a', 11, False)
    restored.health()
    print('Verified write protection at app entry and rollback after failed ACL programming.')

    # Neither a fixture command nor a partial gesture can replace the owner.
    for cmd in (1, 4):
        ignored = Board(flash)
        assert ignored.reset(cmd) == flash and ignored.result == 0xee
        assert not ignored.pages and not ignored.words and not ignored.vectors
    for gesture in (ACTIVATE_KEYS, CANCEL_KEYS, ((16000, 2),), ((64, 2), (16000, 5)),
                    ((64, 2), (140, 0), (5100, 5)), ((64, 2), (140, 0), (16000, 5))):
        safe = Board(flash)
        # A stale request to confirm a trial must lose to physical recovery.
        assert safe.reset(5, keys=gesture) == flash and safe.result == 1
        assert safe.ticks and not safe.pages and not safe.words and not safe.vectors
    weak = Board(flash)
    assert weak.reset(keys=WIPE_KEYS, lose_power_at=4000) == flash
    assert weak.result == 0xee and weak.ticks > 5200 and not weak.pages
    print('Reset routing, GPIO precedence, partial and stuck holds and power loss passed.')
    launch('b', 12, trial=True, stall=True)
    launch('a', 11)  # simulated watchdog reset after B stalled on the display
    b = launch('b', 13, trial=True)
    # Branch twice from the same spent trial with an exact matching report.
    # The still-running watchdog must block even the first journal write.
    warm = Board(flash)
    warm.set(RUNSTATUS, 1)
    assert warm.reset(5, confirmation=b) == flash and warm.result == 0xee
    assert warm.read(MAILBOX) == 0 and not warm.words and not warm.pages and not warm.vectors
    reverted = Board(flash)
    reverted.reset(2)  # or keep a spent trial from rolling back
    assert not reverted.draws
    reverted.check_handoff('a', 11, False)
    # Physical recovery cancels the trial even with a matching report.
    cancelled = Board(flash)
    other = cancelled.reset(5, confirmation=b, keys=CANCEL_KEYS)
    assert cancelled.result == 1 and cancelled.words and not cancelled.vectors
    restored = Board(other)
    assert restored.reset() == other
    restored.check_handoff('a', 11, False)
    print('Retained watchdog and physical recovery both preempted a matching trial report.')
    # Programming a partial confirmation still rolls back. Losing
    # admission on the final commit word leaves the new clock durable.
    sample = Board(flash)
    confirmed = sample.reset(5, confirmation=b)
    sample.check_handoff('b', 13, False)
    sample.health()
    assert sample.words > 1
    for word, slot, version in [(1, 'a', 11), (sample.words, 'b', 13)]:
        weak = Board(flash)
        weak.lose_power_on_word = word
        interrupted = weak.reset(5, confirmation=b)
        assert weak.result == 0xee and weak.words == word
        assert not weak.acl_writes and weak.entered is None
        assert (interrupted == confirmed) == (word == sample.words)
        restored = Board(interrupted)
        restored.reset()
        restored.check_handoff(slot, version, False)
    print('Loss of write power blocked launch and preserved the last durable confirmation.')
    flash = confirmed
    launch('a', 14, trial=True)
    launch('b', 13)  # healthy A never confirmed

    # Cut after a completed word on the second app page, before the loader
    # has restored read mode. Retain only flash, never CPU or register state.
    cut = Board(flash, cut_after=1100)
    try:
        cut.reset(2, update('a', 15, 16), link_samples(16))
    except PowerCut:
        assert cut.pages == [0x40000, 0x41000]
        partial = bytes(cut.cpu.mem_read(0, 0x100000))
        assert partial[0x40000:0x42000] != flash[0x40000:0x42000]
        assert partial[0x90000:] == flash[0x90000:]
        flash = partial
    else:
        raise AssertionError('power-cut point was never reached')
    launch('b', 13)

    # A confirmed app must still pass readback verification on every boot.
    bad = bytearray(flash)
    bad[VECTORS['b'] + 300] ^= 1
    u = Board(bytes(bad))
    u.reset()
    assert u.result == 1 and not u.vectors and not u.transfers
    print('All 256 KiB of SRAM and scratch registers cleared at every signed app entry.')
    print('Both signed clocks ran, woke, confirmed and recovered from failed or abandoned trials.')


if __name__ == '__main__':
    main()
