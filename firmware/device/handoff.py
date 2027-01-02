"""Exercise the signed clock, reset and fallback against scripted nRF registers."""
import subprocess
import sys

from unicorn import UcError, UC_HOOK_BLOCK, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_ALL, UC_PROT_READ
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_MSP, UC_ARM_REG_PC,
                               UC_ARM_REG_PRIMASK, UC_ARM_REG_R0)

from fixture import (CLOCK, INPUT, MAILBOX, RNG, ROOT, SECOND, SEED, TARGET, VECTORS,
                     blank, inputs, link_samples, update)

sys.path.insert(0, str(ROOT / 'nrf'))
from machine import LFCLKSTAT, MASK, MINUTE, PINS, RESETREAS, RTC, SPI, Watch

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
FORCEPROTECT = 0x40000550

# Each pair is (exclusive end tick, pressed keys as a bit mask, KEY1 first).
# KEY1 alone held through power-up asks for recovery. Then release it, and
# either hold it again for a second or hold KEY1 and KEY3 for five.
ACTIVATE_KEYS = ((64, 1), (140, 0), (1400, 1))
WIPE_KEYS = ((64, 1), (140, 0), (190, 1), (5520, 5))
CANCEL_KEYS = ((64, 1), (140, 0), (200, 1))


class PowerCut(Exception):
    """The simulated battery disconnected during a flash operation."""


class Board(Watch):
    """Reset CPU, RAM and registers. External LCD pixels can outlive the MCU."""

    def __init__(self, flash, *, stall=False, cut_after=None, watchdog_fault=False,
                 rng=None, pixels=None, lcd_fault=None):
        super().__init__(flash)
        if pixels is not None:
            self.screen = pixels.copy()
        self.lcd_fault = lcd_fault
        self.observed_idle = False
        self.stall = stall  # the app's first transfer hangs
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
        self.watchdog_fault = watchdog_fault
        self.cut_after = cut_after
        self.ticks = 0
        self.timing = False
        self.rtc1_ready = False
        self.transfers = 0
        self.pages = []
        self.words = 0
        self.entered = None
        u = self.cpu
        u.mem_map(MAILBOX, 4096)
        self.entry_hook = u.hook_add(UC_HOOK_BLOCK, self.enter, begin=0x40000, end=0xdffff)
        u.mem_protect(0x40000, 0xc0000, UC_PROT_ALL)
        for begin, size in ((0x40000, 0xc0000), (RNG, 4096), (WDT, 4096), (RTC1, 4096), (RTC, 4)):
            u.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=begin, end=begin + size - 1)
        u.hook_add(UC_HOOK_MEM_READ, self.ready, begin=READY, end=READY)
        u.hook_add(UC_HOOK_MEM_WRITE, self.acl_write, begin=ACL, end=ACL + 127)
        u.hook_add(UC_HOOK_MEM_READ, self.acl_read, begin=ACL, end=ACL + 127)
        u.hook_add(UC_HOOK_MEM_READ, self.sample, begin=RTC1 + 0x504, end=RTC1 + 0x504)

    def lose_power(self):
        self.set(MAILBOX + 9*4, 0)

    def pins(self):
        """Whether each signal is driven high, and its configuration."""
        return {net: (self.high(net), self.read(pin.config))
                for net, pin in PINS.items() if net not in ('RESET', 'XL1', 'XL2')}

    def retain_pins(self, idle):
        """Simulate GPIO retained across System OFF. Peripherals are reset."""
        for pin in PINS.values():
            self.set(pin.port + 0x504, self.read(pin.port + 0x504) | pin.mask)
            self.set(pin.config, 0x3000d)

        # The first command read must follow cleanup even if no flash
        # operation or LCD transfer ever occurs.
        def before_command(*_):
            assert self.pins() == idle
            self.observed_idle = True
        self.cpu.hook_add(UC_HOOK_MEM_READ, before_command, begin=MAILBOX, end=MAILBOX)

    def acl_write(self, cpu, access, addr, size, value, data):
        assert size == 4 and not self.entered and not self.read(RUNSTATUS)
        assert self.read(CONFIG) == 0 and self.read(READY) == 1
        assert (addr, value) == LOCKS[len(self.acl_writes)]
        self.acl_writes.append((addr, value))
        if self.lose_power_on_lock and len(self.acl_writes) == len(LOCKS):
            self.lose_power()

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
        assert self.read(FORCEPROTECT) == 0
        vectors = self.read(VTOR)
        assert vectors in VECTORS.values()
        assert addr | 1 == self.read(vectors + 4)
        assert cpu.reg_read(UC_ARM_REG_MSP) == self.read(vectors)
        assert cpu.reg_read(UC_ARM_REG_PRIMASK) == 1
        assert cpu.reg_read(UC_ARM_REG_LR) == 0
        assert [cpu.reg_read(UC_ARM_REG_R0 + i) for i in range(13)] == [0, addr | 1] + [0]*11
        # Machine starts with 0xa5 in every byte. No carve-out for the loader
        # stack, .bss, simulated QR pixels, or the signed upload buffer.
        expected = bytearray(0x40000)
        expected[0x2fff0:0x2fff4] = getattr(self, 'expected_time', 0).to_bytes(4, 'little')
        assert cpu.mem_read(0x20000000, 0x40000) == expected
        # Observe before the very first instruction of the application.
        assert self.transfers == 1 and self.frames == [b'\x20\0']
        assert self.selected is None and self.blank_glass()
        assert not self.high('LCD_DISP') and not self.read(RTC)
        assert all(self.read(SPI + k) == 0 for k in (0x500, 0x544, 0x548, 0x118))
        assert all(self.read(SPI + k) & (1 << 31) for k in (0x508, 0x50c))
        self.frames.clear()
        self.entered = vectors
        if self.stall:
            self.lcd_fault = 'hang'

    def sample(self, cpu, access, addr, size, value, data):
        if self.timing:
            self.ticks += 2
            self.set(addr, self.ticks)
            self.set_keys()
            if self.ticks == self.lose_power_at:
                self.lose_power()

    def set_keys(self):
        self.pressed = next((mask for end, mask in self.gesture if self.ticks < end), 0)

    def count(self, cpu, access, addr, size, value, data):
        if not self.missing_tick:
            super().count(cpu, access, addr, size, value, data)

    def ready(self, cpu, access, addr, size, value, data):
        if self.words == self.cut_after:
            assert self.read(CONFIG) == 1
            raise PowerCut
        # A pending erase completes when the loader next polls READY.
        page = self.read(ERASEPAGE)
        if page:
            assert 0x40000 <= page < 0x100000 and page % 4096 == 0
            assert self.read(CONFIG) == 2 and self.read(VTOR) == 0
            self.check_enrolling()
            cpu.mem_write(page, b'\xff'*4096)
            self.set(ERASEPAGE, 0)
            self.pages.append(page)
            if len(self.pages) == self.lose_power_on_page:
                self.lose_power()

    def blank_glass(self):
        return self.screen == [b'\xff'*16]*128

    def check_enrolling(self):
        """Commit an owner only behind a blank, working display and clock."""
        if self.enrolling:
            assert self.read(RTC) and self.transfers == 1 and self.frames == [b'\x20\0']
            assert self.high('LCD_DISP') and self.blank_glass()

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        if addr < 0x100000:
            self.check_enrolling()
            assert not self.acl_writes
            assert 0x40000 <= addr < 0xe3000 and addr % 4 == 0
            assert self.read(CONFIG) == 1 and self.read(VTOR) == 0
            assert self.read(addr) == 0xffffffff
            self.words += 1
            if self.words == self.lose_power_on_word:
                self.lose_power()
        elif RTC1 <= addr < RTC1 + 0x1000:
            if addr == RTC1:
                assert self.gesture and value == 1
                assert self.read(RTC1 + 0x508) == 31
                assert self.read(LFCLKSTAT) == 0x10001
                self.timing = True
            elif addr == RTC1 + 4 and value == 0:
                assert self.read(LFCLKSTAT) == 0x10001 and not self.timing
                self.rtc1_ready = True
            elif addr == RTC1 + 0x508:
                assert self.rtc1_ready
            elif addr == RTC1 + 4:
                assert value == 1
                self.timing = False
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
                        self.lose_power()
        elif WDT <= addr < WDT + 0x1000:
            self.check_acl()
            assert self.read(VTOR) == self.read(CONFIG) == self.read(RUNSTATUS) == 0
            assert self.read(LFCLKSTAT) == 0x10001
            assert addr in (WDT, WDT + 0x504, WDT + 0x508, WDT + 0x50c)
            if addr == WDT:
                assert value == 1 and self.words > 0
                assert self.read(WDT + 0x504) == 4*32768 - 1
                assert self.read(WDT + 0x508) == self.read(WDT + 0x50c) == 1
                if not self.watchdog_fault:
                    self.set(RUNSTATUS, 1)
        elif addr == RTC:
            if self.lose_power_on_tick:
                self.lose_power()
        else:
            if addr == SPI + 0x10:
                self.transfers += 1
                if self.enrolling and self.transfers > 1:
                    assert self.words and self.read(CONFIG) == 0
                    if self.stall_qr:
                        self.lcd_fault = 'stuck'
                if self.entered is None and not self.enrolling:
                    if self.pof_at_scrub:
                        self.set(self.pof_at_scrub, 1)
                    if self.lose_power_on_scrub:
                        self.lose_power()
            super().write(cpu, access, addr, size, value, data)

    @property
    def enrolling(self):
        return self.draws != 0 and not self.link_rng

    def reset(self, cmd=0, data=b'', link_stream=None, confirmation=(0, 0), *,
              wrong_id=False, keys=(), lose_power_at=None, power=True, cause=0):
        """Boot with RESETREAS as given. Zero means the supply was lost."""
        if link_stream is not None:
            assert self.rng is None and cmd in (2, 3, 6)
            self.rng = link_stream
            self.link_rng = True
        self.gesture = keys
        self.lose_power_at = lose_power_at
        self.set_keys()
        self.set(RESETREAS, cause)
        self.set(FORCEPROTECT, 0xffffffff)
        for addr, value in inputs(cmd, data, power=power, confirmation=confirmation).items():
            self.set(addr, value)
        if wrong_id:
            self.set(0x10000060, 0)
        if data:
            self.cpu.mem_write(INPUT, data)
        try:
            self.boot()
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
        assert self.read(CONFIG) == 0 and not self.timing
        if self.rng is not None and self.read(RNG):
            assert self.read(RNG + 4) == 1
            assert self.read(RNG + 0x100) == self.read(RNG + 0x200) == 0
        self.result = self.read(MAILBOX + 8)
        self.version = self.read(MAILBOX + 24)
        self.vectors = self.read(VTOR)
        assert self.vectors == self.read(MAILBOX + 28)
        return bytes(self.cpu.mem_read(0, 0x100000))

    def unowned(self):
        return self.cpu.mem_read(0, 0x100000) == blank()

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
        self.settle()
        assert self.big() == '00:00' and self.charge() == '80%' and self.parts.parked()
        if not self.read(RUNSTATUS):  # a trial ends within four seconds
            self.sleep()
            assert self.big() == '00:01' and 0 < self.dirty < 64 and self.delay == MINUTE
        return self.vectors, self.version


def check_qr_rewrite(u, expected):
    """No new key generation or journal writes while an owner reads the QR."""
    period = 60*MINUTE
    writes = (u.words, u.pages.copy(), u.draws)
    assert u.read(0xe000e104) == 1 << 4 and u.read(RTC + 0x304) == 1 << 16
    due = u.read(RTC + 0x540)
    assert period <= due < period + 4
    u.advance(period - 12)
    u.dirty = 0
    u.execute()  # unrelated wake
    assert not u.dirty and u.read(RTC + 0x540) == due
    for hours in (1, 36, 1):
        # A late second wake also carries the counter past its 24-bit wrap.
        u.screen = [bytes(16)]*128
        before = u.now()
        u.advance(hours*period)
        u.dirty = 0
        u.execute()
        assert u.dirty == 128 and u.screen == expected
        assert u.read(RTC + 0x540) == (before + (hours+1)*period) & MASK
        assert writes == (u.words, u.pages, u.draws) and u.read(MAILBOX + 8) == 4
    # A short transfer must signal failure, not retry on every wake.
    u.lcd_fault = 'short'
    u.advance(period)
    u.execute()
    assert u.read(MAILBOX + 8) == 0xed and not u.rgb() and u.light_log == ['R', '']*3
    assert writes == (u.words, u.pages, u.draws)
    assert u.read(SPI + 0x500) == 0 and u.selected is None
    print('Rewrote the simulated QR across wake, RTC wrap and short DMA without owner changes.')


def main():
    flash = blank()
    u = Board(flash)
    assert u.reset() == flash and u.result == 8
    idle_pins = u.pins()
    assert not any(high for high, _ in idle_pins.values())
    wrong = Board(flash)
    wrong.retain_pins(idle_pins)
    before = wrong.pins()
    assert wrong.reset(wrong_id=True) == flash and wrong.result == 0xee
    assert not wrong.observed_idle and wrong.pins() == before
    for scenario in ('idle', 'watchdog', 'power'):
        retained = Board(flash)
        retained.retain_pins(idle_pins)
        if scenario == 'watchdog':
            retained.set(RUNSTATUS, 1)
        saved = retained.reset(power=scenario != 'power')
        assert saved == flash and retained.result == (8 if scenario == 'idle' else 0xee)
        assert retained.observed_idle and not retained.transfers and retained.pins() == idle_pins
    print('Retained GPIO cleared before boot, power and watchdog exits.')
    # Reboot repeatedly on incidental power. The RNG hook fails on
    # any access when no entropy fixture is installed. A pending host
    # command cannot substitute for local consent.
    for cmd, gesture, expected in [
        (0, (), 8), (0, (), 8), (2, (), 0xee), (6, (), 0xee), (5, (), 0xee),
        (0, ((16000, 1),), 8), (0, ((1400, 1),), 8), (0, CANCEL_KEYS, 8),
        (0, WIPE_KEYS, 8), (6, CANCEL_KEYS, 8), (0, ((64, 1), (140, 0), (16000, 1)), 8),
        # Another key at power-up does not enter recovery.
        (0, ((16000, 2),), 8), (0, ((16000, 5),), 8), (0, ((64, 4), (140, 0), (1400, 1)), 8),
    ]:
        idle = Board(flash)
        assert idle.reset(cmd, keys=gesture) == flash and idle.result == expected
        assert idle.unowned() and not idle.entered and not idle.transfers
        assert not idle.words and not idle.pages and not idle.draws
    # KEY1 held through any reset that kept the supply means nothing.
    for cause in (1, 2, 4, 8, 1 << 16):
        awake = Board(flash)
        assert awake.reset(keys=ACTIVATE_KEYS, cause=cause) == flash and awake.result == 8
        assert not awake.ticks
    no_clock = Board(flash)
    no_clock.set(LFCLKSTAT, 0x10000)
    assert no_clock.reset(keys=ACTIVATE_KEYS) == flash and no_clock.result == 0xec
    assert no_clock.light_log == ['R', '']*2 and not no_clock.rgb()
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
    # Do not claim a watch if the clock, the initial clear or a power check
    # failed. Each retry still needs consent.
    for name, value, expected, transfers, blinks in [
        ('lcd_fault', 'hang', 0xea, 1, 3), ('lcd_fault', 'stuck', 0xea, 1, 3),
        ('lcd_fault', 'short', 0xea, 1, 3), ('missing_tick', True, 0xea, 0, 2),
        ('lose_power_on_tick', True, 0xee, 0, 0),
    ]:
        blocked = Board(flash, rng=SECOND)
        setattr(blocked, name, value)
        assert blocked.reset(keys=ACTIVATE_KEYS) == flash and blocked.result == expected, value
        assert blocked.unowned() and blocked.transfers == transfers
        assert not blocked.words and not blocked.pages and not blocked.entered
        assert blocked.light_log == ['R', '']*blinks and not blocked.rgb()
        assert Board(flash).reset() == flash
    print('LCD and clock startup faults and power loss at the first tick left the watch unowned.')

    # A QR transfer error after commit must never expose the credential
    # on the next boot. Only another physical wipe can replace it.
    dark = Board(flash, rng=SECOND)
    dark.stall_qr = True
    unseen = dark.reset(keys=ACTIVATE_KEYS)
    assert dark.result == 0xed and dark.transfers == 2 and unseen != flash
    assert not dark.unowned()
    assert dark.light_log == ['R', '']*3 and not dark.rgb()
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
    print('Unseen enrollment, ordinary enrollment and a physical wipe each left an owner.')

    # Carry actual enrollment pixels through MCU resets. The no-app path
    # leaves the panel dark, but the pixel memory still contains the QR.
    pixels = u.screen.copy()
    assert pixels != [b'\xff'*16]*128
    check_qr_rewrite(u, pixels)
    dark = Board(flash, pixels=pixels)
    assert dark.reset() == flash and dark.result == 1 and dark.screen == pixels
    assert not dark.transfers

    # A failed scrub must never enter an app or consume a staged trial.
    blocked = Board(flash, pixels=dark.screen, lcd_fault='hang')
    staged = blocked.reset(2, update('a', 9, 10), link_samples(10))
    assert blocked.result == 1 and blocked.entered is None and blocked.transfers == 1
    assert not blocked.read(RUNSTATUS) and blocked.screen == pixels
    assert blocked.light_log == ['R', '']*3 and not blocked.rgb()
    short = Board(staged, pixels=blocked.screen)
    short.lcd_fault = 'short'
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
    no_timer.set(LFCLKSTAT, 0x10000)
    failed = no_timer.reset()
    assert no_timer.result == 0xef and not no_timer.entered and not no_timer.read(RUNSTATUS)
    assert no_timer.light_log == ['R', '']*2 and not no_timer.rgb()
    fallback = Board(failed)
    fallback.reset()
    assert fallback.result == 1 and not fallback.entered and not fallback.light_log
    retry = Board(staged, pixels=short.screen)
    retry.retain_pins(idle_pins)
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
            assert u.transfers == 2 and not u.read(RTC + 0x540)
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
    for gesture in (ACTIVATE_KEYS, CANCEL_KEYS, ((16000, 1),), ((64, 1), (16000, 5)),
                    ((64, 1), (140, 0), (5100, 5)), ((64, 1), (140, 0), (16000, 5)),
                    ((64, 1), (140, 0), (190, 5), (5520, 7))):
        safe = Board(flash)
        # A stale request to confirm a trial must lose to physical recovery.
        assert safe.reset(5, keys=gesture) == flash and safe.result == 1
        assert safe.ticks and not safe.pages and not safe.words and not safe.vectors
    # Without the recovery button, or with another key, KEY1 is an app key.
    for cause, gesture in [(1, WIPE_KEYS), (4, WIPE_KEYS), (0, ((16000, 2),)), (0, ((16000, 5),))]:
        app = Board(flash)
        assert app.reset(keys=gesture, cause=cause) == flash and not app.ticks
        app.check_handoff('a', 11, False)
    weak = Board(flash)
    assert weak.reset(keys=WIPE_KEYS, lose_power_at=4000) == flash
    assert weak.result == 0xee and weak.ticks > 5200 and not weak.pages
    print('Reset causes, GPIO precedence, partial and stuck holds and power loss passed.')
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
