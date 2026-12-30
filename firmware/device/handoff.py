"""Exercise the signed clock, reset and fallback against scripted nRF registers."""
import sys

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_PROT_ALL, UC_PROT_READ
from unicorn.arm_const import UC_ARM_REG_PC

from fixture import CLOCK, INPUT, MAILBOX, ROOT, VECTORS, blank, inputs, update

sys.path.insert(0, str(ROOT / 'nrf'))
from emulate import Machine, SPI, RTC


READY = 0x4001e400
CONFIG = 0x4001e504
ERASEPAGE = 0x4001e508
VTOR = 0xe000ed08


class PowerCut(Exception):
    """The simulated battery disconnected during a flash operation."""


class Board(Machine):
    """Fresh CPU, RAM and registers each boot. Only flash survives a reset."""

    def __init__(self, flash, *, stall=False, cut_after=None):
        super().__init__(flash, 0xa5)
        self.stall = stall
        self.cut_after = cut_after
        self.transfers = 0
        self.pages = []
        self.words = 0
        self.cpu.mem_map(0x10000000, 4096, UC_PROT_READ)
        self.cpu.mem_protect(0x40000, 0xc0000, UC_PROT_ALL)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.write, begin=0x40000, end=0xfffff)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.ready, begin=READY, end=READY)

    def ready(self, cpu, access, addr, size, value, data):
        if self.words == self.cut_after:
            assert self.read(CONFIG) == 1
            raise PowerCut
        # A pending erase completes when the loader next polls READY.
        page = self.read(ERASEPAGE)
        if page:
            assert 0x40000 <= page < 0x100000 and page % 4096 == 0
            assert self.read(CONFIG) == 2 and self.read(VTOR) == 0
            cpu.mem_write(page, b'\xff'*4096)
            self.set(ERASEPAGE, 0)
            self.pages.append(page)

    def write(self, cpu, access, addr, size, value, data):
        assert size == 4
        if addr < 0x100000:
            assert 0x40000 <= addr < 0xe3000 and addr % 4 == 0
            assert self.read(CONFIG) == 1 and self.read(VTOR) == 0
            assert self.read(addr) == 0xffffffff
            self.words += 1
        elif addr == SPI + 0x10:
            self.transfers += 1
            if self.stall:
                return  # neither END nor STOPPED will arrive
        super().write(cpu, access, addr, size, value, data)

    def reset(self, cmd=0, data=b'', nonce=1, confirmation=(0, 0), wrong_id=False):
        for addr, value in inputs(cmd, data, nonce, confirmation=confirmation).items():
            self.set(addr, value)
        if wrong_id:
            self.set(0x10000060, 0)
        if data:
            self.cpu.mem_write(INPUT, data)
        self.execute(self.read(4), limit=150_000_000)
        assert self.read(CONFIG) == 0
        self.result = self.read(MAILBOX + 8)
        self.version = self.read(MAILBOX + 24)
        self.vectors = self.read(VTOR)
        assert self.vectors == self.read(MAILBOX + 28)
        return bytes(self.cpu.mem_read(0, 0x100000))

    def check_handoff(self, slot, version, trial):
        assert self.result == (2 if trial else 7)
        vectors = VECTORS[slot]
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
        self.compare()
        assert self.delay == 7680 and not self.pixel(4, 120)
        assert self.samples == 0
        self.adc_code = 3072  # Simulated 3600 mV under load.
        self.edge(1)
        zero = [14, 17, 17, 17, 17, 17, 14]
        assert self.samples == 1 and self.voltage_glyphs() == [
            [30, 1, 1, 14, 1, 1, 30], [14, 16, 16, 30, 17, 17, 14], zero, zero]
        return self.vectors, self.version


def main():
    flash = blank()
    u = Board(flash)
    assert u.reset(wrong_id=True) == flash and u.result == 0xee
    u = Board(flash)
    flash = u.reset()
    assert u.result == 4 and u.pages == [0xe0000] and u.words > 0

    def launch(slot, version, trial=False, stall=False, confirmation=None):
        nonlocal flash
        u = Board(flash, stall=stall)
        if trial:
            # Sign with a new public fixture challenge per transfer.
            nonce = version + 1
            data = update(slot, version, nonce)
            flash = u.reset(2, data, nonce)
            assert VECTORS[slot] - 512 in u.pages and u.words > 0
        elif confirmation:
            flash = u.reset(5, confirmation=confirmation)
        else:
            flash = u.reset()
        u.check_handoff(slot, version, trial)
        print(f'Clock {slot.upper()} v{version} at {u.vectors:#x}, '
              f'{len(u.pages)} erases, {u.words} programmed words')
        if stall:
            assert u.transfers == 1 and not u.edges and not u.read(RTC + 0x540)
            return None
        return u.health()

    a = launch('a', 11, trial=True)
    launch('a', 11, confirmation=a)
    launch('b', 12, trial=True, stall=True)
    launch('a', 11)  # simulated watchdog reset while B was stuck in its panic loop
    b = launch('b', 13, trial=True)
    launch('b', 13, confirmation=b)
    launch('a', 14, trial=True)
    launch('b', 13)  # healthy A never confirmed

    # Cut after a completed word on the second app page, before the loader
    # has restored read mode. Retain only flash, never CPU or register state.
    cut = Board(flash, cut_after=1100)
    try:
        cut.reset(2, update('a', 15, 16), 16)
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
    print('Both signed clocks ran, woke, confirmed and recovered from failed or abandoned trials.')


if __name__ == '__main__':
    main()
