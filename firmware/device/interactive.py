"""Scan the simulated display, then drive the Thumb receiver one write at a time."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np

from fixture import CLOCK, INPUT, MAILBOX, SECOND, SEED, THIRD, VECTORS, blank, challenge, link_samples
from handoff import ACTIVATE_KEYS, Board, WIPE_KEYS
import upload

APPS = {slot: CLOCK / f'{slot}.bin' for slot in ('a', 'b')}


def enroll(flash, rng, *, keys):
    device = Board(flash, rng=rng)
    saved = device.reset(keys=keys)
    assert device.result == 4 and device.draws == 32
    # Reconstruct the pixels from nRF SPI writes. Never read the seed from flash.
    device.receive_lcd()
    frame = np.array([[0 if device.pixel(x, y) else 255 for x in range(128)]
                      for y in range(128)], dtype=np.uint8)
    text = cv2.QRCodeDetector().detectAndDecode(frame)[0]
    assert text == 'w1d:' + rng.hex(), 'Incorrect or unreadable enrollment display'
    return saved, text.encode('ascii')


class Refused(Exception):
    """The simulated watch declined a write."""


class Connection:
    """Replace only the BLE link. The emulated CPU owns the response bytes."""

    def __init__(self, flash, nonce, *, fault=None):
        self.device = Board(flash)
        stream = link_samples(nonce)
        self.device.reset(6, link_stream=stream)
        assert self.device.result == 6 and self.device.draws == 32
        assert self.device.cpu.mem_read(MAILBOX + 12, 16) == challenge(stream)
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
        prior = len(u.pages)
        u.execute(limit=150_000_000)
        pages = u.pages[prior:]
        assert len(pages) <= 1, ('multiple erases in one write', pages)
        result = u.read(MAILBOX + 8)
        assert result in (6, 0xee)
        if result != 6:
            assert (await upload.read_status(self))[3] == 2
            raise Refused
        slot, _, offset, phase = await upload.read_status(self)
        target = VECTORS[slot]-512
        if len(frame) == 4:
            assert pages in ([0xe0000], [0xe1000])
        else:
            assert all(target <= p < target+0x50000 for p in pages)
        assert offset == int.from_bytes(frame[:4], 'little') + len(frame) - 4
        assert phase == int(len(frame) == 4)
        if phase and self.fault == 'receipt':
            raise ConnectionError('simulated lost acknowledgement')
        if phase and self.fault == 'cancel':
            asyncio.current_task().cancel()
            await asyncio.sleep(0)


async def page_tail(previous, credential):
    # Leave just one byte in the final page of an otherwise valid clock.
    # Sign the padded binary through the ordinary host CLI.
    body = APPS['b'].read_bytes()
    boundary = (len(body)+512+4095)//4096 * 4096
    target = VECTORS['b']-512
    peer = Connection(previous, 46)
    nonce = await peer.read_gatt_char(upload.NONCE)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'tail.bin'
        path.write_bytes(body.ljust(boundary-512, b'\xff') + b'\xa5')
        wire = upload.package(nonce, 'b', 2, path, credential)
    packets = list(upload.frames(wire, 244))
    for frame in packets[:-2]:
        await peer.write_gatt_char(upload.WRITE, frame, response=True)
    assert peer.device.pages == list(range(target, target+boundary, 4096))
    await peer.write_gatt_char(upload.WRITE, packets[-2], response=True)
    assert peer.device.pages[-1] == target+boundary
    before = peer.snapshot()
    assert before[target+boundary:target+boundary+4] == b'\xa5\xff\xff\xff'
    # Disconnect before commit. A cold boot must still run the prior clock.
    reboot = Board(before)
    assert reboot.reset() == before
    reboot.check_handoff('a', 1, False)
    # On the uninterrupted path the final frame publishes only the journal.
    await peer.write_gatt_char(upload.WRITE, packets[-1], response=True)
    trial = Board(peer.snapshot())
    trial.reset()
    trial.check_handoff('b', 2, True)
    print('One-byte tail page written before commit, disconnect and trial boot passed.')


async def main():
    flash, first = enroll(blank(), SEED, keys=ACTIVATE_KEYS)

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

        # Power-cycle the CPU and display. Carry only flash across this
        # boundary, with no uploader, confirmation command or RNG fixture.
        cold = Board(confirmed)
        assert cold.reset() == confirmed
        cold.check_handoff(slot, version, False)
        assert cold.health() == observed  # includes a full minute wake and KEY2
        cold.edge(0)  # KEY1 refreshes the diagnostic overview
        assert cold.samples == 2 and cold.pixel(67, 110)
        cold.edge(0)
        assert not cold.pixel(67, 110)
        cold.edge(2)  # KEY3 selects the full white panel
        cold.edge(2)
        assert cold.screen == [b'\xff'*16]*128
        cold.edge(1)
        cold.edge(1)
        assert any(c != b'\xff'*16 for c in cold.screen) and not cold.pixel(2, 2)
        assert not cold.words and not cold.pages and not cold.draws
        print(f'{peer.writes} acknowledged writes at {width} bytes, '
              f'confirmed {slot.upper()} v{version}, cold boot and all keys passed')
        return confirmed

    flash = await install(flash, first, 31, 1, 20, 'a')
    await page_tail(flash, first)
    # Refuse before publishing a challenge or touching the inactive slot.
    for stream, drop_at in [(SEED[:7], None), (bytes([71])*32, None), (link_samples(43), 32)]:
        refused = Board(flash)
        refused.lose_power_on_draw = drop_at
        assert refused.reset(6, link_stream=stream) == flash and refused.result == 0xee
        assert refused.draws == len(stream) and not refused.words and not refused.pages
        assert refused.cpu.mem_read(MAILBOX + 12, 16) == bytes(16)
        assert not refused.entered and not refused.transfers

    # A package authorized on the previous boot must fail before any erase.
    old = Connection(flash, 44)
    nonce = await old.read_gatt_char(upload.NONCE)
    stale = upload.package(nonce, 'b', 2, APPS['b'], first)
    new = Connection(flash, 45)
    assert await new.read_gatt_char(upload.NONCE) != nonce
    try:
        for frame in upload.frames(stale, 244):
            await new.write_gatt_char(upload.WRITE, frame, response=True)
    except Refused:
        assert new.snapshot() == flash and not new.device.words and not new.device.pages
    else:
        raise AssertionError('A stale upload proof survived a new RNG stream')
    print('RNG timeout, constant samples, power loss and stale proof left flash untouched.')

    for nonce, fault in [(32, 'power'), (33, 'idle'), (41, 'word')]:
        peer = Connection(flash, nonce, fault=fault)
        if fault == 'word':
            peer.device.lose_power_on_word = 2
        try:
            await upload.upload(peer, APPS, 2, first)
        except Refused:
            if fault == 'word':
                assert peer.device.words == 2 and not peer.device.entered
            else:
                assert peer.writes == 40 and peer.device.words > 0
        else:
            raise AssertionError(fault)
        restored = Board(peer.snapshot())
        flash = restored.reset()
        restored.check_handoff('a', 1, False)

    flash = await install(flash, first, 34, 2, 244, 'b')
    # Lose the response after the final flash write. The host cannot
    # infer failure from a timeout. The receiver already staged a trial.
    for index, version, fault in [(37, 3, 'receipt'), (42, 4, 'cancel')]:
        lost = Connection(flash, index, fault=fault)
        try:
            await asyncio.create_task(upload.upload(lost, APPS, version, first, size=244))
        except upload.OutcomeUnknown as err:
            assert f'Slot A v{version}' in str(err)
            trial = Board(lost.snapshot())
            pending = trial.reset()
            trial.check_handoff('a', version, True)
            reverted = Board(pending)
            flash = reverted.reset()
            reverted.check_handoff('b', 2, False)
        else:
            raise AssertionError('Missing receipt went unnoticed')
    print('Lost receipt and host cancellation after commit both allowed rollback to B v2.')

    async def revoked(flash, credential, nonce):
        peer = Connection(flash, nonce)
        try:
            await upload.upload(peer, APPS, 3, credential)
        except Refused:
            assert peer.snapshot() == flash
        else:
            raise AssertionError('Revoked owner accepted')

    # Tear one record while the other still knows the current owner.
    # The physical gesture must not let a repeated RNG stream re-enroll it.
    for page in (0xe0000, 0xe1000):
        corrupt = bytearray(flash)
        corrupt[page + 16] ^= 1
        bad = Board(bytes(corrupt), rng=SEED)
        blocked = bad.reset(keys=WIPE_KEYS)
        assert bad.result == 0xee and bad.draws == 32 and bad.transfers == 1
        assert not bad.entered and not bad.wire and bad.pages == [0xe2000]
        assert blocked[:0xe2000] == corrupt[:0xe2000] and blocked[0xe3000:] == corrupt[0xe3000:]
        retry = Board(blocked, rng=SEED)
        assert retry.reset() == blocked and retry.result == 0xee and not retry.pages
        assert retry.draws == 32 and retry.transfers == 1 and not retry.wire
        # A damaged exclusion with a zero marker cannot authorize erasure.
        damaged = bytearray(blocked)
        damaged[0xe2004] ^= 1
        hold = Board(bytes(damaged))
        assert hold.reset(6) == damaged and hold.result == 0xee
        assert not hold.words and not hold.pages and not hold.transfers and not hold.entered
        # Only a new physical gesture can authorize replacing the damaged record.
        enroll(bytes(damaged), SECOND, keys=WIPE_KEYS)
    print('A surviving owner blocked repeated enrollment after either journal copy was damaged.')

    flash, second = enroll(flash, SECOND, keys=WIPE_KEYS)
    assert second != first
    await revoked(flash, first, 35)
    flash = await install(flash, second, 36, 1, 71, 'a')

    # The gesture commits a second wipe, then entropy stops arriving.
    # The old app must stay inaccessible while the wipe is pending.
    failed = Board(flash, rng=THIRD[:7])
    pending = failed.reset(keys=WIPE_KEYS)
    assert pending != flash and failed.result == 0xee and failed.draws == 7
    assert not failed.transfers and not failed.vectors
    # Pending authorization survives a wrong LFCLK source, a failed
    # LCD clear, and a dropout as the inversion clock comes up.
    wrong_clock = Board(pending)
    wrong_clock.set(0x40000418, 0x10000)
    assert wrong_clock.reset() == pending and wrong_clock.result == 0xea
    assert not wrong_clock.transfers and not wrong_clock.draws and not wrong_clock.vectors
    assert wrong_clock.rgb_events == [(0, 'red')]*2 and not wrong_clock.rgb()
    for fault, expected in [('stall', 0xea), ('lose_power_on_tick', 0xee)]:
        blocked = Board(pending, rng=THIRD)
        setattr(blocked, fault, True)
        assert blocked.reset() == pending and blocked.result == expected
        assert blocked.transfers == 1 and not blocked.pages and not blocked.words
    repeated = Board(pending, rng=SECOND)
    assert repeated.reset(5, confirmation=(0x40200, 1)) == pending and repeated.result == 0xee
    assert repeated.transfers == 1 and not repeated.wire and not repeated.vectors
    # Stop during the first page of a long wipe. Leave intent durable
    # and never show the abandoned credential. Retry from real flash state.
    weak = Board(pending, rng=THIRD[::-1])
    weak.lose_power_on_page = 1
    # Stale upload request at reset. The authorized wipe still goes first.
    partial = weak.reset(6)
    assert weak.result == 0xee and weak.pages == [0x40000] and not weak.words
    assert weak.transfers == 1 and not weak.wire and not weak.vectors
    assert partial != pending and partial[0x41000:] == pending[0x41000:]
    flash, third = enroll(partial, THIRD, keys=())
    assert len({first, second, third}) == 3
    await revoked(flash, first, 38)
    await revoked(flash, second, 39)
    await install(flash, third, 40, 1, 244, 'a')
    print('Thumb QR, host upload, power and idle faults, two rotations and RNG recovery passed.')


if __name__ == '__main__':
    asyncio.run(main())
