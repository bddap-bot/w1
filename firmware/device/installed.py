"""Run the release images as a probe would leave them on a board."""
import sys

import cv2
import numpy as np

from fixture import (MAILBOX, REGISTERS, ROOT)
from handoff import FORCEPROTECT, Board

sys.path.insert(0, str(ROOT))
from machine import PINS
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
