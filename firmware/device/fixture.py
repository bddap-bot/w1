"""Common inputs to the two Cortex-M4 simulators. No device connection."""
import os
from pathlib import Path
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
# The loader mailbox fits immediately below the capture buffer. The clock
# initializes its own .bss at 0x20000000 and never reads or writes the mailbox.
MAILBOX = 0x20000fc0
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
    assert len(loader) <= 0x40000
    return loader.ljust(0x100000, b'\xff')


def update(slot, version, nonce, *, corrupt=False, interrupt=False):
    wire = package(bytes([nonce]*16), slot, version, CLOCK / f'{slot}.bin',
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


def inputs(cmd, data=b'', nonce=1, power=True, confirmation=(0, 0)):
    words = [cmd, len(data)] + [0]*6 + [nonce, int(power), *confirmation]
    return REGISTERS | {MAILBOX + i*4: word for i, word in enumerate(words)}
