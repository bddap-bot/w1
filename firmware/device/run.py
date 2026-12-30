"""Exercise the actual ARM loader, slot-specific apps and SPI bytes in Renode."""
from pathlib import Path
import os
import re
import shutil
import struct
import sys
import subprocess

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'target/renode'
TARGET = Path(os.environ.get('CARGO_TARGET_DIR', ROOT / 'target')).resolve()
CLI = TARGET / 'release/w1'
SEED = bytes(range(32))


sys.path.insert(0, str(ROOT / 'ble'))
from upload import frames, package


def wire(slot, version, nonce):
    return package(bytes([nonce]*16), slot, version, OUT / f'{slot}.bin',
                   b'w1d:' + SEED.hex().encode() + b'\n', CLI)


def screen(trace):
    """Decode actual native line addresses and pixel order independently of Rust."""
    assert trace[:2] == b'\x20\0'
    image = np.full((128, 128), 255, np.uint8)
    pos = 2
    while pos < len(trace):
        assert trace[pos] == 0x80
        pos += 1
        while trace[pos]:
            x = int(f'{trace[pos]:08b}'[::-1], 2) - 1
            assert 0 <= x < 128 and trace[pos+17] == 0
            bits = np.unpackbits(np.frombuffer(trace[pos+1:pos+17], dtype=np.uint8))
            image[:, x] = bits[::-1] * 255
            pos += 18
        pos += 1
    return image


def main():
    renode = shutil.which('renode')
    if not renode:
        raise SystemExit('Put Renode on PATH first.')
    model = Path(os.environ.get('W1_RENODE_MODEL',
                 Path(renode).resolve().parent / 'platforms/cpus/nrf52840.repl'))
    if not model.is_file() or ' ' in str(OUT):
        raise SystemExit('Use a checkout without spaces and set W1_RENODE_MODEL to nrf52840.repl')
    repl = OUT / 'model.repl'
    repl.write_text(''.join(line for line in model.read_text().splitlines(True) if 'ApplySVD' not in line))
    rom = OUT / 'empty.bin'
    loader = (OUT / 'loader.bin').read_bytes()
    assert len(loader) <= 0x40000
    rom.write_bytes(loader.ljust(0x100000, b'\xff'))
    a, b, c = ('a', 1), ('b', 2), ('b', 3)
    cases = [
        ('enrollment', 0, b'', 4, 0),
        ('await_owner', 0, b'', 1, 0),
        ('trial_a', 2, a, 2, 1),
        ('confirm_a', 5, b'', 7, 1),
        ('under_voltage', 2, b, 0xee, 0),
        ('interrupted', 3, b, 3, 0),
        ('still_a', 0, b'', 7, 1),
        ('stale_proof', 2, b, 0xee, 0),
        ('corrupt_chunk', 2, b, 0xee, 0),
        ('trial_b', 2, b, 2, 2),
        ('no_confirmation', 0, b'', 7, 1),
        ('replay', 2, b, 0xee, 0),
        ('try_newer_b', 2, c, 2, 3),
        ('confirm_b', 6, b'', 7, 3),
        ('hard_recovery', 1, b'', 1, 0),
        ('resume_b', 0, b'', 7, 3),
        ('factory_reset', 4, b'', 4, 0),
        ('revoked_owner', 2, a, 0xee, 0),
        ('empty_after_wipe', 0, b'', 1, 0),
    ]
    lines = ['mach create', f'machine LoadPlatformDescription @{repl}', f'sysbus LoadBinary @{rom} 0']
    for nonce, (name, cmd, app, _, _) in enumerate(cases, 1):
        data = wire(*app, nonce - 1 if name == 'stale_proof' else nonce) if app else b''
        if name == 'corrupt_chunk':
            data = data[:-1] + bytes([data[-1] ^ 1])
        if data:
            writes = list(frames(data, size=20))
            if name == 'interrupted':
                writes = writes[:46]
            data = b''.join(bytes([len(p)]) + p for p in writes)
            if len(data) > 0x20000:
                raise ValueError('Framed image exceeds the test mailbox, use the host streaming suite')
        lines += ['machine Reset']
        if data:
            (OUT / f'{name}.bin').write_bytes(data)
            lines += [f'sysbus LoadBinary @{OUT}/{name}.bin 0x20004000']
        for i, word in enumerate([cmd, len(data)] + [0]*6 + [nonce, int(name != "under_voltage")]):
            lines += [f'sysbus WriteDoubleWord {0x20000000+i*4:#x} {word}']
        lines += ['emulation RunFor "0.60"', 'sysbus ReadBytes 0x20000008 24']
        if name in ('enrollment', 'trial_a', 'factory_reset'):
            lines += ['sysbus ReadBytes 0x20001000 4096']
    (OUT / 'run.resc').write_text('\n'.join(lines + ['quit', '']))
    r = subprocess.run([renode, '--plain', '--disable-xwt', '--console', 'run.resc'], cwd=OUT,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=160)
    (OUT / 'raw.log').write_bytes(r.stdout)
    r.check_returncode()
    clean = re.sub(rb'\[\d\d:\d\d:[\d.]+\] \[\w+\] .*?\n', b'', r.stdout)
    responses = re.findall(rb'\[([\s0-9a-fA-Fx,]+)\]', clean)
    records = [bytes(int(x, 16) for x in re.findall(rb'0x([0-9a-fA-F]{2})', block))
               for block in responses]
    if len(records) != len(cases) + 3:
        raise ValueError(f'Unexpected Renode output. See {OUT}/raw.log')
    for name, _, _, expected, version in cases:
        code, marker, count, dirty, rev, addr = struct.unpack('<6I', records.pop(0))
        print(f'{name:20s} result {code:#x}  version {rev}  vectors {addr:#x}  LCD {count} bytes')
        assert (code, rev) == (expected, version), name
        assert marker == (0x57414354 if version else 0)
        if version:
            assert addr == (0x40200 if rev == 1 else 0x90200)
            assert 0 < dirty < 128 and count > 0
        if name in ('enrollment', 'trial_a', 'factory_reset'):
            image = screen(records.pop(0)[:count])
            cv2.imwrite(str(OUT / (name + '.png')), image)
            if name == 'trial_a':
                assert np.array_equal(image, cv2.imread(str(OUT / 'reference.pbm'), 0))
            else:
                decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image.repeat(4, 0).repeat(4, 1))
                seed = SEED if name == 'enrollment' else bytes(b ^ 0xa5 for b in SEED)
                assert decoded == 'w1d:' + seed.hex()
    print(f'{len(cases)} simulated D2 boot and update checks passed.')


if __name__ == '__main__':
    main()
