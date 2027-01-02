"""Client for the signed W1 GATT service."""
import argparse
import asyncio
import os
from datetime import datetime
from pathlib import Path
import struct
import subprocess
import sys

SERVICE = 'e78304a0-6724-4f1a-8c3d-257e6ac05694'
NONCE, STATUS, WRITE = (SERVICE[:7] + i + SERVICE[8:] for i in '123')
TARGET = Path(os.environ.get('CARGO_TARGET_DIR', Path(__file__).resolve().parents[1] / 'target'))
CLI = TARGET / 'release' / ('w1.exe' if os.name == 'nt' else 'w1')


def package(nonce, slot, version, path, credential, cli=CLI):
    if len(nonce) != 16 or bytes(nonce) in (bytes(16), b'\xff'*16):
        raise ValueError('invalid device challenge')
    if slot not in ('a', 'b') or not 0 < version <= 0xffffffff:
        raise ValueError('invalid target or version')
    result = subprocess.run([cli, 'transfer', bytes(nonce).hex(), slot, str(version), path],
                            input=credential, stdout=subprocess.PIPE, timeout=10)
    if result.returncode:
        raise ValueError('local signing failed')
    return result.stdout


def clock_frame(nonce, seconds, credential, cli=CLI):
    if len(nonce) != 16 or bytes(nonce) in (bytes(16), b'\xff'*16):
        raise ValueError('invalid device challenge')
    return subprocess.run([cli, 'time', bytes(nonce).hex(), str(seconds)],
                          input=credential, stdout=subprocess.PIPE, timeout=10, check=True).stdout


def frames(wire, size=20):
    """Offset in bytes, never an implicit packet count. Last request has no data."""
    if not 5 <= size <= 244 or not 586 <= len(wire) <= 327744:
        raise ValueError('invalid write or package size')
    for pos in range(0, len(wire), size-4):
        yield struct.pack('<I', pos) + wire[pos:pos+size-4]
    yield struct.pack('<I', len(wire))


async def read_status(client):
    data = bytes(await client.read_gatt_char(STATUS))
    if len(data) != 16 or data[:3] != b'W1\x01' or data[3:4] not in (b'a', b'b') or any(data[13:]):
        raise ValueError('not a compatible recovery endpoint')
    floor, offset, phase = struct.unpack_from('<IIB', data, 4)
    return chr(data[3]), floor, offset, phase


class OutcomeUnknown(ConnectionError):
    """The final request may have taken effect. Never replay it automatically."""


async def upload(client, apps, version, credential, size=20, progress=None, *, timeout=890):
    committing = False
    try:
        async with asyncio.timeout(timeout):
            slot, floor, offset, phase = await read_status(client)
            if offset or phase:
                raise ValueError('connection is not fresh')
            if not floor < version <= 0xffffffff:
                raise ValueError(f'choose a signed version above {floor}')
            nonce = await client.read_gatt_char(NONCE)
            data = package(nonce, slot, version, apps[slot], credential)
            for frame in frames(data, size):
                # Only the empty write can make a trial durable. Its response
                # can vanish even when the loader has committed successfully.
                committing = len(frame) == 4
                await client.write_gatt_char(WRITE, frame, response=True)
                if progress and not committing:
                    count = int.from_bytes(frame[:4], 'little') + len(frame) - 4
                    progress(count, len(data))
            if await read_status(client) != (slot, floor, len(data), 1):
                raise ValueError('no matching staged receipt')
            return slot
    except (Exception, asyncio.CancelledError) as err:
        if not committing:
            raise
        # Even a user interrupt at the last write cannot undo staging.
        if isinstance(err, asyncio.CancelledError):
            asyncio.current_task().uncancel()
        raise OutcomeUnknown(
            f'Slot {slot.upper()} v{version} may already be staged. '
            'Check the watch before retrying.'
        ) from err


async def connected_upload(link, *args, **kwargs):
    """Keep a receipt or the original upload failure across disconnect."""
    slot = failure = None
    try:
        async with link as client:
            try:
                slot = await upload(client, *args, **kwargs)
            except (Exception, asyncio.CancelledError) as err:
                failure = err
                raise
    except (Exception, asyncio.CancelledError) as err:
        if err is failure or (failure is None and slot is None):
            raise
        # A second exception came from __aexit__. Report it separately.
        if isinstance(err, asyncio.CancelledError):
            asyncio.current_task().uncancel()
        print(f'\nDisconnect interrupted ({type(err).__name__}).', file=sys.stderr)
    if failure is not None:
        raise failure
    return slot


async def run(opts):
    from bleak import BleakClient, BleakScanner
    if sys.stdin.isatty():
        raise ValueError('pipe the enrollment credential on stdin')
    credential = sys.stdin.buffer.read(71)
    found = await BleakScanner.discover(timeout=6, service_uuids=[SERVICE], return_adv=True)
    watches = [d for d, adv in found.values()
               if SERVICE in adv.service_uuids and (not opts.device or opts.device == d.address)]
    if not watches:
        raise ValueError('no matching watch advertising recovery')
    if len(watches) != 1:
        raise ValueError('select one watch with --device from ' + ', '.join(d.address for d in watches))

    last = -1
    def progress(sent, total):
        nonlocal last
        percent = 100*sent//total
        if percent != last:
            suffix = ', awaiting staging receipt' if sent == total else ''
            print(f'\r{percent:3}% sent{suffix}', end='', flush=True, file=sys.stderr)
            last = percent

    link = BleakClient(watches[0], pair=False, timeout=15)
    if opts.time:
        async with link as client:
            nonce = await client.read_gatt_char(NONCE)
            now = datetime.now()
            frame = clock_frame(nonce, now.hour*3600 + now.minute*60 + now.second, credential)
            await client.write_gatt_char(WRITE, frame, response=True)
        print('The peer acknowledged the local time.')
        return
    slot = await connected_upload(link, {'a': opts.a, 'b': opts.b}, opts.version, credential,
                                  opts.write_size, progress)
    print(f'\nThe peer reported slot {slot.upper()} v{opts.version} staged. Check the watch for trial boot.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--time', action='store_true', help='set local time alone (ATT MTU >= 75)')
    p.add_argument('version', type=int, nargs='?')
    p.add_argument('a', type=Path, nargs='?', help='binary linked at 0x40200')
    p.add_argument('b', type=Path, nargs='?', help='binary linked at 0x90200')
    p.add_argument('--device', help='platform BLE identifier if multiple watches are nearby')
    p.add_argument('--write-size', type=int, default=20, help='including offset, 20 unless a larger MTU is verified')
    args = p.parse_args()
    if (args.time and args.version is not None) or (not args.time and args.b is None):
        p.error('choose --time alone or supply version, A and B')
    try:
        from bleak.exc import BleakError
    except ImportError:
        sys.exit('Install the optional host dependency with python3 -m pip install bleak==3.1.0')
    try:
        asyncio.run(run(args))
    except OutcomeUnknown as err:
        print(f'\nUpload outcome unknown. {err}', file=sys.stderr)
        sys.exit(3)
    except (KeyboardInterrupt, asyncio.CancelledError):
        sys.exit('\nUpload interrupted.')
    except (BleakError, OSError, ValueError, subprocess.SubprocessError) as err:
        sys.exit(f'\nUpload stopped. {err or type(err).__name__}')
