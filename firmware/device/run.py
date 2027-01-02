"""Exercise the actual ARM loader, slot-specific apps and SPI bytes in Renode."""
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess
import sys

import cv2
import numpy as np

from fixture import (INPUT, MAILBOX, OUT, RNG, ROOT, SECOND, SEED, THIRD, VECTORS, blank,
                     inputs, link_samples, update)

sys.path.insert(0, str(ROOT / 'nrf'))
from machine import GPIO, KEYS, MASK, PINS, RTC, Glass

RTC1 = 0x40011000
SPARE = MAILBOX + 0x2100


def selects(trace):
    """Split captured bytes into the selects that carried them."""
    while trace:
        size = 2
        while trace[0] == 0x80 and trace[size-1]:  # a line address is never zero
            size += 18
        yield trace[:size]
        trace = trace[size:]


def level(net, high):
    pin = PINS[net]
    return f'gpio{pin.bank} OnGPIO {pin.bit} {str(high).lower()}'


def record(lines, *registers):
    """Print registers of native peripherals, which allow only word access."""
    for i, register in enumerate(registers):
        lines.append(f'sysbus WriteDoubleWord {SPARE + 4*i:#x} `sysbus ReadDoubleWord {register:#x}`')
    lines.append(f'sysbus ReadBytes {SPARE:#x} {4*len(registers)}')


def physical_entry(lines, gesture):
    # Run the native Renode RTC1 at 1024 Hz and change the actual GPIO
    # levels over virtual time. Slow only CPU instruction throughput during
    # the busy poll so the test does not need hundreds of millions of reads.
    def step(keys, seconds, observe=gesture != 'wipe'):
        lines.extend(level(key, key not in keys) for key in KEYS)
        lines.append(f'emulation RunFor "{seconds}"')
        if observe:
            record(lines, *(port + 0x510 for port in GPIO), RTC1 + 0x504)

    # On first use the loader scans both empty slots and the user area
    # before the debounce timer starts. Keep KEY1 pressed through that scan.
    lines.append('cpu PerformanceInMips 100')
    step(['KEY1'], 0.75)
    lines.append('cpu PerformanceInMips 1')
    step([], 0.10)
    if gesture == 'wipe':
        step(['KEY1'], 0.04)
        step(['KEY1', 'KEY3'], 5.20)
    else:
        step(['KEY1'], {'activate': 2.00, 'cancel': 0.08}[gesture])
    lines.extend(level(key, True) for key in KEYS)
    lines.append('cpu PerformanceInMips 100')


def main():
    renode = shutil.which('renode')
    if not renode:
        raise SystemExit('Put Renode on PATH first.')
    model = Path(os.environ.get('W1_RENODE_MODEL',
                 Path(renode).resolve().parent / 'platforms/cpus/nrf52840.repl'))
    if not model.is_file() or ' ' in str(OUT):
        raise SystemExit('Use a checkout without spaces and set W1_RENODE_MODEL to nrf52840.repl')
    repl = OUT / 'model.repl'
    # Retain the platform CPU, NVIC, CLOCK and GPIO. The fixture models
    # SPIM2, TWIM0, RNG and GPIOTE as registers.
    source = ''.join(line for line in model.read_text().splitlines(True) if 'ApplySVD' not in line)
    source = re.sub(r'^(?:spi2|twi0|rng|gpiote):[^\n]+(?:\n[ \t]+[^\n]*)*', '', source, flags=re.M)
    for name, addr in [('fixture', MAILBOX), ('capture', MAILBOX + 0x1000),
                       ('samples', MAILBOX + 0x2000), ('part', 0x10000000), ('uicr', 0x10001000), ('nvmc', 0x4001e000), ('spim2', 0x40023000),
                       ('twim0', 0x40003000), ('rng', RNG), ('gpiote', 0x40006000)]:
        source += f'\n{name}: Memory.ArrayMemory @ sysbus {addr:#x}\n    size: 0x1000\n'
    repl.write_text(source)
    rom = OUT / 'empty.bin'
    rom.write_bytes(blank())
    a, b, c = ('a', 1), ('b', 2), ('b', 3)
    cases = [
        ('incidental_power', 0, b'', 8, 0),
        ('short_activation', 0, b'', 8, 0),
        ('blocked_activation', 0, b'', 0xea, 0),
        ('enrollment', 0, b'', 4, 0),
        ('await_owner', 0, b'', 1, 0),
        ('trial_a', 2, a, 2, 1),
        ('confirm_a', 5, a, 7, 1),
        ('under_voltage', 2, b, 0xee, 0),
        ('interrupted', 3, b, 3, 0),
        ('still_a', 0, b'', 7, 1),
        ('stale_proof', 2, b, 0xee, 0),
        ('corrupt_chunk', 2, b, 0xee, 0),
        ('trial_b', 2, b, 2, 2),
        ('no_confirmation', 6, b'', 7, 1),
        ('replay', 2, b, 0xee, 0),
        ('try_newer_b', 2, c, 2, 3),
        ('wrong_slot_report', 5, ('a', 3), 0xee, 0),
        ('stale_report', 5, b, 0xee, 0),
        ('confirm_b', 5, c, 7, 3),
        ('hard_recovery', 0, b'', 1, 0),
        ('no_command_wipe', 4, b'', 0xee, 0),
        ('resume_b', 0, b'', 7, 3),
        ('stalled_a', 2, ('a', 4), 2, 4),
        ('watchdog_reset', None, b'', 7, 3),
        ('factory_reset', 0, b'', 4, 0),
        ('revoked_owner', 2, a, 0xee, 0),
        ('empty_after_wipe', 0, b'', 1, 0),
        ('rng_timeout', 0, b'', 0xee, 0),
        # Retained link and confirmation commands must yield to a committed wipe.
        ('blocked_resume', 6, b'', 0xea, 0),
        ('repeat_owner', 5, a, 0xee, 0),
        ('resume_wipe', 0, b'', 4, 0),
    ]
    lines = ['mach create', f'machine LoadPlatformDescription @{repl}', f'sysbus LoadBinary @{rom} 0',
             (ROOT / 'device/fixtures.resc').read_text()]
    samples = {'blocked_activation': THIRD, 'blocked_resume': SEED,
               'enrollment': SEED, 'factory_reset': SECOND, 'rng_timeout': THIRD[:7],
               'repeat_owner': SECOND, 'resume_wipe': THIRD}
    scans = {'enrollment', 'trial_a', 'trial_b', 'factory_reset', 'resume_wipe'}
    state = ['sysbus ReadBytes 0x4001e800 28', 'sysbus ReadBytes 0x40023500 4']
    record(state, RTC + 0x540, RTC + 0x504)
    for index, (name, cmd, app, _, _) in enumerate(cases, 1):
        if cmd is None:
            # Leave the CPU asleep in the failed trial. No reset command,
            # new mailbox inputs, timer injection or flash replacement.
            lines += ['emulation RunFor "5.20"', f'sysbus ReadBytes {MAILBOX + 8:#x} 24']
            lines.extend(state)
            continue
        data = b''
        report = (0, 0)
        if cmd in (2, 3):
            data = update(*app, index - 1 if name == 'stale_proof' else index,
                          interrupt=cmd == 3, corrupt=name == 'corrupt_chunk')
        elif cmd == 5:
            report = VECTORS[app[0]], app[1]
        lines += ['machine Reset', *(level(net, True) for net in (*KEYS, 'USB_N', 'STAT1', 'STAT2'))]
        if data:
            (OUT / f'{name}.bin').write_bytes(data)
            lines += [f'sysbus LoadBinary @{OUT}/{name}.bin {INPUT:#x}']
        for address, value in inputs(cmd, data, name != 'under_voltage', report).items():
            lines.append(f'sysbus WriteDoubleWord {address:#x} {value:#x}')
        # The simulated peripheral consumes the stream one VALRDY at a
        # time. Keep its fixture state separate from the command mailbox.
        stream = link_samples(index) if cmd in (2, 3) else samples.get(name, b'')
        lines += ['sysbus WriteDoubleWord 0x60002000 0',
                  f'sysbus WriteDoubleWord 0x60002004 {len(stream)}']
        lines += [f'sysbus WriteDoubleWord {0x60002008 + 4*i:#x} {b}' for i, b in enumerate(stream)]
        if name in ('hard_recovery', 'short_activation'):
            physical_entry(lines, 'cancel')
        if name in ('factory_reset', 'rng_timeout'):
            physical_entry(lines, 'wipe')
        if name in ('blocked_activation', 'enrollment'):
            physical_entry(lines, 'activate')
        if name in ('blocked_activation', 'blocked_resume'):
            lines.append(f'sysbus WriteDoubleWord {MAILBOX + 20:#x} 3')
        if name == 'resume_wipe':
            lines.append(level('KEY1', False))
        if name == 'stalled_a':
            lines.append(f'sysbus WriteDoubleWord {MAILBOX + 20:#x} 1')
        # COM stands still here, which costs the first select 320 ms and each other 40.
        lines += ['emulation RunFor "1.30"', f'sysbus ReadBytes {MAILBOX + 8:#x} 24']
        lines.extend(state)
        if name in scans:
            lines += ['sysbus ReadBytes 0x60001000 4096']
    (OUT / 'run.resc').write_text('\n'.join(lines + ['quit', '']))
    r = subprocess.run([renode, '--plain', '--disable-xwt', '--console', 'run.resc'], cwd=OUT,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    (OUT / 'raw.log').write_bytes(r.stdout)
    r.check_returncode()
    clean = re.sub(rb'\[\d\d:\d\d:[\d.]+\] \[\w+\] .*?\n', b'', r.stdout)
    responses = re.findall(rb'\[([\s0-9a-fA-Fx,]+)\]', clean)
    records = [bytes(int(x, 16) for x in re.findall(rb'0x([0-9a-fA-F]{2})', block))
               for block in responses]
    observed = {'short_activation', 'blocked_activation', 'enrollment', 'hard_recovery'}
    if len(records) != 4*len(cases) + len(scans) + 3*len(observed):
        print('Renode record count', len(records))
        for message in r.stdout.splitlines():
            if b'Error' in message or b'Exception' in message or b'failed' in message:
                print(message[:155])
        raise ValueError(f'Unexpected Renode output. See {OUT}/raw.log')
    for name, _, _, expected, version in cases:
        if name in observed:
            print(name, 'loader result', hex(struct.unpack('<6I', records[3])[0]))
            observations = []
            for _ in range(3):
                *ports, tick = struct.unpack('<3I', records.pop(0))
                down = [key for key in KEYS
                        if not ports[PINS[key].bank] & PINS[key].mask]
                observations.append((down, tick))
            print(name, 'keys down and RTC1 ticks', observations)
            assert [down for down, _ in observations] == [['KEY1'], [], ['KEY1']]
            first, released, pressed = [t for _, t in observations]
            assert first >= 32 and released - first >= 32
            if name in ('blocked_activation', 'enrollment'):
                assert pressed - released > 1024 + 22
            elif name == 'short_activation':
                assert 22 < pressed - released < 1024
        code, _, count, stall, rev, addr = struct.unpack('<6I', records.pop(0))
        print(f'{name:20s} result {code:#x}  version {rev}  vectors {addr:#x}  LCD {count} bytes')
        assert (code, rev) == (expected, version), name
        acl = struct.unpack('<7I', records.pop(0))
        protected = (0, 0x80000, 1, 0, 0x80000, 0x63000, 1)
        assert acl == (protected if version else (0,)*7), (name, acl)
        # A stalled DMA stays reserved even with SCS low. The following
        # boot must recover through reset, including the native watchdog.
        enabled, = struct.unpack('<I', records.pop(0))
        stalled = name in ('blocked_activation', 'blocked_resume', 'stalled_a')
        assert enabled == (7 if stalled else 0), (name, enabled)
        wake, now = struct.unpack('<2I', records.pop(0))
        # Ticks until the armed wake-up, or None without one.
        left = (wake - now) & MASK if wake != MASK else None
        if name in ('blocked_activation', 'blocked_resume'):
            assert stall == 4 and addr == count == 0 and left is None, name
            continue
        if name == 'stalled_a':
            assert addr == VECTORS['a'] and stall == 2 and left is None and count == 2, name
            continue
        assert stall == (2 if name == 'watchdog_reset' else 0), name
        if expected == 4:
            # Only an enrollment or completed wipe may park on the QR.
            assert not version and addr == 0 and 3590*128 < left < 3601*128, (name, left)
        elif expected == 2:
            # An unconfirmed slot wakes each second to check progress.
            assert version and 0 < left <= 128, (name, left)
        elif version:
            assert 50*128 < left <= 60*128, (name, left)
        else:
            assert left is None, name
        if expected == 8 or name in ('no_command_wipe', 'rng_timeout'):
            assert addr == count == 0, name
        if name == 'repeat_owner':
            assert addr == 0 and count == 2  # initial clear only
        if version:
            assert addr == VECTORS['a' if rev == 1 else 'b']
            assert 0 < count <= 4096
        if name in scans:
            frames = list(selects(records.pop(0)[:count]))
            # A launch clears for the handoff and again when the clock starts.
            clears = 2 if version else 1
            assert [len(f) == 2 for f in frames] == [n < clears for n in range(len(frames))]
            glass = Glass()
            for data in frames:
                glass.receive(data)
            image = np.array([[0 if glass.pixel(x, y) else 255 for x in range(128)]
                              for y in range(128)], np.uint8)
            cv2.imwrite(str(OUT / (name + '.png')), image)
            if version:
                # No part answers on the fixture's bus.
                assert glass.big() == '00:00' and glass.charge() == '--%'
                assert glass.text(2, 2, 1, 1) == '✗', name
            else:
                decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image.repeat(4, 0).repeat(4, 1))
                assert decoded == 'w1d:' + samples[name].hex(), name
    print(f'{len(cases)} simulated boot and update checks passed.')


if __name__ == '__main__':
    main()
