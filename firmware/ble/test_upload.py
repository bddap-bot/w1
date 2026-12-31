"""Exercise the actual host signer and acknowledged writes with an in-memory peer."""
import asyncio
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import struct
import tempfile
import unittest

import upload

CREDENTIAL = b'w1d:' + bytes(range(32)).hex().encode()


class RadioError(Exception):
    """Stand-in for the optional Bluetooth backend's exception."""


class Peer:
    def __init__(self, fault=None):
        self.wire = bytearray()
        self.commits = 0
        self.fault = fault

    async def read_gatt_char(self, uuid):
        if uuid == upload.NONCE:
            return bytes(range(16))
        assert uuid == upload.STATUS
        if self.commits:
            if self.fault == 'read':
                raise RadioError()
            if self.fault == 'malformed':
                return b'W1'
            if self.fault == 'timeout':
                await asyncio.Event().wait()
        phase = self.commits and self.fault != 'missing'
        return b'W1\x01b' + struct.pack('<IIB3x', 2, len(self.wire), phase)

    async def write_gatt_char(self, uuid, frame, *, response):
        assert uuid == upload.WRITE and response and not self.commits
        assert int.from_bytes(frame[:4], 'little') == len(self.wire)
        if self.fault == 'early' and self.wire:
            raise ConnectionError()
        self.wire.extend(frame[4:])
        if len(frame) == 4:
            self.commits += 1
            if self.fault == 'ack':
                raise ConnectionError()


async def interrupt():
    asyncio.current_task().cancel()
    await asyncio.sleep(0)
    raise AssertionError('Expected cancellation')


class Link(Peer):
    def __init__(self, fault, cleanup):
        super().__init__(fault)
        self.cleanup = cleanup
        self.exits = 0

    async def __aenter__(self):
        if self.fault == 'connect':
            raise RadioError()
        return self

    async def __aexit__(self, *exc):
        self.exits += 1
        if self.cleanup == 'cancel':
            await interrupt()
        if self.cleanup == 'error':
            raise RadioError()

    async def write_gatt_char(self, *args, **kwargs):
        await super().write_gatt_char(*args, **kwargs)
        if self.fault == ('commit' if self.commits else 'data'):
            await interrupt()

    async def read_gatt_char(self, uuid):
        if self.commits and self.fault == 'receipt':
            await interrupt()
        return await super().read_gatt_char(uuid)


class TestUpload(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.b = Path(d.name)/'b.bin'
        self.b.write_bytes(struct.pack('<II', 0x20040000, 0x90209) + b'\xfe\xe7')

    def send(self, peer, version=3, size=20, **kwargs):
        return asyncio.run(upload.upload(peer, {'b': self.b}, version, CREDENTIAL, size, **kwargs))

    def test_interrupt_and_disconnect(self):
        def send(link):
            return asyncio.run(upload.connected_upload(link, {'b': self.b}, 3, CREDENTIAL))

        failed = Link('connect', 'cancel')
        with self.assertRaises(RadioError):
            send(failed)
        self.assertEqual((failed.commits, failed.exits), (0, 0))
        for cleanup in (None, 'error', 'cancel'):
            for fault in ('data', 'commit', 'receipt', 'ack', None):
                with self.subTest(fault=fault, cleanup=cleanup), redirect_stderr(StringIO()) as log:
                    link = Link(fault, cleanup)
                    if fault == 'data':
                        with self.assertRaises(asyncio.CancelledError):
                            send(link)
                    elif fault:
                        with self.assertRaisesRegex(upload.OutcomeUnknown, 'Slot B v3') as caught:
                            send(link)
                        cause = ConnectionError if fault == 'ack' else asyncio.CancelledError
                        self.assertIsInstance(caught.exception.__cause__, cause)
                    else:
                        self.assertEqual(send(link), 'b')
                    self.assertEqual(link.commits, int(fault != 'data'))
                    self.assertEqual(link.exits, 1)
                    self.assertEqual('Disconnect interrupted' in log.getvalue(), bool(cleanup))

    def test_transfer(self):
        for size in (20, 71, 244):
            peer = Peer()
            self.assertEqual(self.send(peer, size=size), 'b')
            self.assertEqual(len(peer.wire), 586)
            self.assertEqual(peer.wire[128:136], b'W1D-APP1')
            self.assertEqual(peer.wire[576:], self.b.read_bytes())
            self.assertNotIn(bytes(range(32)), peer.wire)
            self.assertEqual(peer.commits, 1)

    def test_decline(self):
        for kwargs in [dict(version=2), dict(size=245), dict(size=4)]:
            peer=Peer()
            with self.assertRaises(ValueError):
                self.send(peer, **kwargs)
            self.assertFalse(peer.wire)
        early = Peer('early')
        with self.assertRaises(ConnectionError) as caught:
            self.send(early)
        self.assertNotIsInstance(caught.exception, upload.OutcomeUnknown)
        self.assertEqual(early.commits, 0)

    def test_uncertain_commit_is_never_retried(self):
        for fault in ('missing', 'malformed', 'ack', 'read', 'timeout'):
            with self.subTest(fault=fault):
                peer = Peer(fault)
                counts = []
                with self.assertRaisesRegex(upload.OutcomeUnknown, 'Slot B v3') as caught:
                    self.send(peer, timeout=.1, progress=lambda n, total: counts.append(n))
                self.assertEqual(peer.commits, 1)
                self.assertEqual(counts.count(586), 1)
                if fault == 'timeout':
                    self.assertIsInstance(caught.exception.__cause__, TimeoutError)


if __name__ == '__main__':
    unittest.main()
