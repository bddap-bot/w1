"""Exercise the actual host signer and acknowledged writes with an in-memory peer."""
import asyncio
from pathlib import Path
import struct
import tempfile
import unittest

import upload

CREDENTIAL = b'w1d:' + bytes(range(32)).hex().encode()


class Peer:
    def __init__(self, receipt=True, disconnect=False):
        self.wire = bytearray()
        self.committed = False
        self.receipt = receipt
        self.disconnect = disconnect

    async def read_gatt_char(self, uuid):
        if uuid == upload.NONCE:
            return bytes(range(16))
        assert uuid == upload.STATUS
        return b'W1\x01b' + struct.pack('<IIB3x', 2, len(self.wire), self.committed and self.receipt)

    async def write_gatt_char(self, uuid, frame, *, response):
        assert uuid == upload.WRITE and response and not self.committed
        assert int.from_bytes(frame[:4], 'little') == len(self.wire)
        if self.disconnect and self.wire:
            raise ConnectionError()
        self.wire.extend(frame[4:])
        self.committed = len(frame) == 4


class TestUpload(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.b = Path(d.name)/'b.bin'
        self.b.write_bytes(struct.pack('<II', 0x20040000, 0x90209) + b'\xfe\xe7')

    def send(self, peer, version=3, size=20):
        return asyncio.run(upload.upload(peer, {'b': self.b}, version, CREDENTIAL, size))

    def test_transfer(self):
        for size in (20, 71, 244):
            peer = Peer()
            self.assertEqual(self.send(peer, size=size), 'b')
            self.assertEqual(len(peer.wire), 586)
            self.assertEqual(peer.wire[128:136], b'W1D-APP1')
            self.assertEqual(peer.wire[576:], self.b.read_bytes())
            self.assertNotIn(bytes(range(32)), peer.wire)
            self.assertTrue(peer.committed)

    def test_decline(self):
        for kwargs in [dict(version=2), dict(size=245), dict(size=4)]:
            peer=Peer()
            with self.assertRaises(ValueError):
                self.send(peer, **kwargs)
            self.assertFalse(peer.wire)
        with self.assertRaises(ValueError):
            self.send(Peer(receipt=False))
        with self.assertRaises(ConnectionError):
            self.send(Peer(disconnect=True))


if __name__ == '__main__':
    unittest.main()
