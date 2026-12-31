"""Common inputs to the two Cortex-M4 simulators. No device connection."""
import hashlib
import os
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'target/renode'
CLOCK = ROOT / 'target/clock'
TARGET = Path(os.environ.get('CARGO_TARGET_DIR', ROOT / 'target')).resolve()
# Public byte streams for the simulated RNG only. Never stored in the loader.
SEED = bytes(range(32))
SECOND = bytes(b ^ 0xa5 for b in SEED)
THIRD = bytes(b ^ 0x5a for b in SEED)
RNG = 0x4000d000
VECTORS = {'a': 0x40200, 'b': 0x90200}
# Synthetic command registers, LCD capture and RNG stimulus live outside
# MCU SRAM. The clock has no dependency on them. Uploads use real RAM.
MAILBOX = 0x60000000
INPUT = 0x20004000
REGISTERS = {
    0x10000010: 4096,
    0x10000014: 256,
    0x10000100: 0x52840,
    0x10000060: 0x57315349,
    0x10000064: 0x4d4f4e4c,
    0x10001200: 18,
    0x10001204: 18,
    0x4001e400: 1,
    0x4001e504: 0,
}

sys.path.insert(0, str(ROOT / 'ble'))
from upload import frames, package


def blank():
    loader = (OUT / 'loader.bin').read_bytes()
    assert 256 < len(loader) <= 0x40000
    stack, reset = struct.unpack_from('<II', loader)
    assert stack == 0x20040000 and reset & 1 and 256 <= reset-1 < len(loader)
    return loader.ljust(0x100000, b'\xff')


def unowned_snapshot(flash, reset_selections):
    """Check a simulated, halted unit against the build, without booting it.

    A clean journal alone says nothing about leftover apps or user data.
    Compare the full flash including the loader, padding and erased areas.
    This fixture has no device access and does not qualify a release image.
    """
    return reset_selections == (18, 18) and flash == blank()


def link_samples(index):
    """Public deterministic test bytes for one simulated connection."""
    return hashlib.sha256(b'fixture/link/' + bytes([index])).digest()


def challenge(stream):
    return hashlib.sha256(b'W1D-CHALLENGE-1\0' + stream).digest()[:16]


def update(slot, version, index, *, corrupt=False, interrupt=False):
    wire = package(challenge(link_samples(index)), slot, version, CLOCK / f'{slot}.bin',
                   b'w1d:' + SEED.hex().encode() + b'\n', TARGET / 'release/w1')
    if corrupt:
        wire = wire[:-1] + bytes([wire[-1] ^ 1])
    writes = list(frames(wire, size=20))
    if interrupt:
        writes = writes[:46]
    data = b''.join(bytes([len(p)]) + p for p in writes)
    if len(data) > 0x20000:
        raise ValueError('Framed image exceeds the test mailbox, use the host streaming suite')
    return data


def inputs(cmd, data=b'', power=True, confirmation=(0, 0)):
    words = [cmd, len(data)] + [0]*7 + [int(power), *confirmation]
    return REGISTERS | {MAILBOX + i*4: word for i, word in enumerate(words)}
