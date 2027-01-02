"""Run the release images as a probe would leave them on a board."""
import sys

import cv2
import numpy as np

from fixture import (CLOCK, MAILBOX, REGISTERS, ROOT, SECOND, SEED, VECTORS, blank,
                     link_samples, update)
from handoff import ACTIVATE_KEYS, FORCEPROTECT, WIPE_KEYS, Board

sys.path.insert(0, str(ROOT))
from machine import MINUTE, PINS, RESETREAS
from release import OUT

ERASED = b'\xff'*0x100000


def load(name, flash):
    """Program an image into flash and UICR, replacing only the pages it touches."""
    flash, uicr, upper = bytearray(flash), bytearray(b'\xff'*0x1000), 0
    touched = set()
    for line in (OUT / f'{name}.hex').read_text().splitlines():
        raw = bytes.fromhex(line[1:])
        assert line[0] == ':' and len(raw) == raw[0] + 5 and sum(raw) % 256 == 0
        address, kind, data = int.from_bytes(raw[1:3], 'big'), raw[3], raw[4:-1]
        if kind == 4:
            upper = int.from_bytes(data, 'big') << 16
        elif kind == 0 and upper + address >= 0x10001000:
            at = upper + address - 0x10001000
            uicr[at:at+len(data)] = data
        elif kind == 0:
            at = upper + address
            for page in {at & ~0xfff, at + len(data) - 1 & ~0xfff} - touched:
                flash[page:page+0x1000] = b'\xff'*0x1000
                touched.add(page)
            flash[at:at+len(data)] = data
    return bytes(flash), bytes(uicr)


class Installed(Board):
    """A board without the simulators' mailbox or device identity."""

    def __init__(self, flash, **kwargs):
        super().__init__(flash, **kwargs)
        self.cpu.mem_unmap(MAILBOX, 4096)
        for address, value in REGISTERS.items():
            if address not in (0x10000060, 0x10000064):
                self.set(address, value)

    def start(self, keys=()):
        self.gesture, self.lose_power_at = keys, None
        self.set_keys()
        self.set(FORCEPROTECT, 0xffffffff)
        self.boot()
        # startup.s opens the port and only an app closes it again.
        assert self.read(0x40000558) == 0x5a
        assert bool(self.read(FORCEPROTECT)) == (self.entered is None)
        return bytes(self.cpu.mem_read(0, 0x100000))

    def off_for_usb(self):
        return (self.off and self.read(PINS['USB_N'].config) == 3 << 16 | 0xc
                and not any(self.high(net) for net in PINS))

    def scan(self):
        frame = np.array([[0 if self.pixel(x, y) else 255 for x in range(128)]
                          for y in range(128)], np.uint8)
        return cv2.QRCodeDetector().detectAndDecode(frame)[0]


def check_install():
    flash, uicr = load('w1-loader-install', ERASED)
    expected = bytearray(b'\xff'*0x1000)
    # From the product specification, as is every other literal here: reset
    # pad twice, APPROTECT, NFC pads as GPIO, and breakpoint unit off.
    for at, value in ((0x200, PINS['RESET'].psel), (0x204, PINS['RESET'].psel),
                      (0x208, 0xffffff5a), (0x20c, 0xfffffffe), (0x210, 0xffff00ff)):
        expected[at:at+4] = value.to_bytes(4, 'little')
    assert uicr == expected
    assert Installed(flash).start() == flash, 'no owner without the gesture'
    u = Installed(flash, rng=SEED)
    owned = u.start(ACTIVATE_KEYS)
    assert u.scan() == 'w1d:' + SEED.hex()
    u = Installed(owned)
    assert u.start() == owned and not u.transfers, 'the code never returns'
    u = Installed(owned, rng=SECOND)
    wiped = u.start(WIPE_KEYS)
    assert wiped != owned and u.scan() == 'w1d:' + SECOND.hex()


def check_supply():
    """A flat pack blocks flash writes unless USB power is present."""
    flash, _ = load('w1-loader-install', ERASED)
    for millivolts, usb, missing, allowed in [
        (3300, False, False, True), (3299, False, False, False), (3299, True, False, True),
        (4000, False, True, False), (4000, True, True, True),
    ]:
        u = Installed(flash, rng=SEED)
        u.parts.words[0x36][2] = -(-millivolts*64 // 5)
        u.usb = usb
        u.parts.missing = {0x36} if missing else set()
        assert (u.start(ACTIVATE_KEYS) != flash) == allowed, (millivolts, usb, missing)
        if not allowed:
            assert u.off_for_usb()
    # A pack that runs flat while the code shows takes the display down too.
    u = Installed(flash, rng=SEED)
    u.start(ACTIVATE_KEYS)
    assert u.high('LCD_DISP') and not u.off
    u.parts.words[0x36][2] = 0x9f00
    u.advance(60*MINUTE)
    u.execute()
    assert u.off_for_usb()


def repaired():
    """Repair keeps the owner and the installed app."""
    enrolled = Board(blank(), rng=SEED).reset(keys=ACTIVATE_KEYS)
    u = Board(enrolled)
    staged = u.reset(2, update('a', 1, 2), link_samples(2))
    confirmed = Board(staged).reset(5, confirmation=(VECTORS['a'], 1))
    damaged = bytes(0x10000) + confirmed[0x10000:]
    flash, uicr = load('w1-loader-repair', damaged)
    assert uicr == b'\xff'*0x1000 and flash[0x40000:] == confirmed[0x40000:]
    return flash


def check_repair():
    flash = repaired()
    u = Installed(flash)
    u.parts.words[0x36][2] = 0x9f00
    assert u.start() == flash and u.off_for_usb() and not u.entered
    u = Installed(flash)
    u.parts.words[0x36][2] = 0x9f00
    u.usb = True
    u.set(RESETREAS, 1 << 16)  # woken from System OFF by the USB line
    u.start()
    assert u.entered == VECTORS['a'] and u.big() == '00:00'


def main():
    for name, image in (('w1-selftest', 'selftest'), ('w1-clock', 'standalone')):
        flash, uicr = load(name, ERASED)
        assert flash.rstrip(b'\xff') == (CLOCK / f'{image}.bin').read_bytes().rstrip(b'\xff')
        assert uicr[0x210:] == b'\xff'*0xdf0 and uicr[:0x210] == load('w1-loader-install', ERASED)[1][:0x210]
    check_install()
    print('A blank board installs, enrolls with the gesture, hides its code and wipes.')
    check_supply()
    print('A flat pack or a silent gauge blocks enrollment until USB power arrives.')
    check_repair()
    from air import main as check_radio
    check_radio()
    print('Repairing a damaged loader kept the owner and the confirmed app.')


if __name__ == '__main__':
    main()
