"""Scan the simulated display, then drive the Thumb receiver one write at a time."""
import asyncio

import cv2
import numpy as np

from fixture import CLOCK, INPUT, MAILBOX, blank
from handoff import Board
import upload

APPS = {slot: CLOCK / f'{slot}.bin' for slot in ('a', 'b')}


def enroll(flash, *, wipe=False):
    device = Board(flash)
    saved = device.reset(4 if wipe else 0)
    assert device.result == 4
    # Reconstruct the pixels from nRF SPI writes. Never read the seed from flash.
    device.receive_lcd()
    frame = np.array([[0 if device.pixel(x, y) else 255 for x in range(128)]
                      for y in range(128)], dtype=np.uint8)
    text = cv2.QRCodeDetector().detectAndDecode(frame)[0]
    assert text.startswith('w1d:') and len(text) == 68, 'Unreadable enrollment display'
    return saved, text.encode('ascii')


class Refused(Exception):
    """The simulated watch declined a write."""


class Connection:
    """Replace only the BLE link. The emulated CPU owns the response bytes."""

    def __init__(self, flash, nonce, *, fault=None):
        self.device = Board(flash)
        self.device.reset(6, nonce=nonce)
        assert self.device.result == 6
        self.writes = 0
        self.fault = fault

    def snapshot(self):
        return bytes(self.device.cpu.mem_read(0, 0x100000))

    async def read_gatt_char(self, uuid):
        field = {upload.NONCE: 3, upload.STATUS: 12}[uuid]
        return bytes(self.device.cpu.mem_read(MAILBOX + 4 * field, 16))

    async def write_gatt_char(self, uuid, frame, *, response):
        assert response and uuid == upload.WRITE and 4 <= len(frame) <= 244
        u = self.device
        assert u.read(MAILBOX + 8) == 6
        self.writes += 1
        now = self.writes * 10
        if self.writes == 40:
            if self.fault == 'power':
                u.set(MAILBOX + 9*4, 0)
            elif self.fault == 'idle':
                now += 30000
        u.cpu.mem_write(INPUT, frame)
        u.set(MAILBOX + 4, len(frame))
        u.set(MAILBOX + 10*4, now)
        u.set(MAILBOX + 8, 0)
        u.execute(limit=150_000_000)
        result = u.read(MAILBOX + 8)
        assert result in (6, 0xee)
        if result != 6:
            assert (await upload.read_status(self))[3] == 2
            raise Refused
        _, _, offset, phase = await upload.read_status(self)
        assert offset == int.from_bytes(frame[:4], 'little') + len(frame) - 4
        assert phase == int(len(frame) == 4)
        if phase and self.fault == 'receipt':
            raise ConnectionError('simulated lost acknowledgement')


async def main():
    flash, first = enroll(blank())

    async def install(previous, credential, nonce, version, width, expected):
        peer = Connection(previous, nonce)
        slot = await upload.upload(peer, APPS, version, credential, size=width)
        assert slot == expected
        trial = Board(peer.snapshot())
        image = trial.reset()
        trial.check_handoff(slot, version, True)
        observed = trial.health()
        reboot = Board(image)
        confirmed = reboot.reset(5, confirmation=observed)
        reboot.check_handoff(slot, version, False)
        print(f'{peer.writes} acknowledged writes at {width} bytes, confirmed {slot.upper()} v{version}')
        return confirmed

    flash = await install(flash, first, 31, 1, 20, 'a')
    for nonce, fault in [(32, 'power'), (33, 'idle')]:
        peer = Connection(flash, nonce, fault=fault)
        try:
            await upload.upload(peer, APPS, 2, first)
        except Refused:
            assert peer.writes == 40 and peer.device.words > 0
        else:
            raise AssertionError(fault)
        restored = Board(peer.snapshot())
        flash = restored.reset()
        restored.check_handoff('a', 1, False)

    flash = await install(flash, first, 34, 2, 244, 'b')
    # Lose the response after the final flash write. The host cannot
    # infer failure from a timeout. The receiver already staged a trial.
    lost = Connection(flash, 37, fault='receipt')
    try:
        await upload.upload(lost, APPS, 3, first, size=244)
    except upload.OutcomeUnknown:
        trial = Board(lost.snapshot())
        pending = trial.reset()
        trial.check_handoff('a', 3, True)
        reverted = Board(pending)
        flash = reverted.reset()
        reverted.check_handoff('b', 2, False)
    else:
        raise AssertionError('Missing receipt went unnoticed')

    flash, second = enroll(flash, wipe=True)
    assert second != first
    peer = Connection(flash, 35)
    try:
        await upload.upload(peer, APPS, 3, first)
    except Refused:
        assert peer.snapshot() == flash
    else:
        raise AssertionError('Revoked owner accepted')
    await install(flash, second, 36, 1, 71, 'a')
    print('Thumb QR enrollment, host upload, power and idle faults, rotation and re-enrollment passed.')


if __name__ == '__main__':
    asyncio.run(main())
