"""Run from the firmware environment after building release-images and the APK."""
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'device'))
from air import check_radio


def android_writes(pixels, status, nonce, local, version, app):
    data = pixels + status + nonce + struct.pack('>IQ', local, version) + app.read_bytes()
    raw = subprocess.run(sys.argv[1:], input=data, stdout=subprocess.PIPE,
                         check=True, timeout=30).stdout
    writes = []
    while raw:
        size, = struct.unpack_from('>H', raw)
        assert 4 <= size <= 244 and len(raw) >= 2+size
        writes.append(raw[2:2+size])
        raw = raw[2+size:]
    print(f'Android client decoded the watch QR and produced {len(writes)} writes.')
    return writes


if __name__ == '__main__':
    calls = []

    def record(*args):
        calls.append(1)
        return android_writes(*args)

    check_radio(record)
    assert len(calls) == 1, 'expected one Android transfer'
