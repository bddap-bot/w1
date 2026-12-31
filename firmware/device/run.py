"""Exercise the actual ARM loader, slot-specific apps and SPI bytes in Renode."""
from pathlib import Path
import os
import re
import shutil
import struct
import subprocess

import cv2
import numpy as np

from fixture import INPUT, MAILBOX, OUT, RNG, ROOT, SECOND, SEED, THIRD, VECTORS, blank, inputs, link_samples, update


def screen(trace):
    """Decode actual native line addresses and pixel order independently of Rust."""
    assert trace[:2] == b'\x20\0' and (len(trace) - 2) % 20 == 0
    image = np.full((128, 128), 255, np.uint8)
    for pos in range(2, len(trace), 20):
        assert trace[pos] == 0x80
        x = int(f'{trace[pos+1]:08b}'[::-1], 2) - 1
        assert 0 <= x < 128 and trace[pos+18:pos+20] == b'\0\0'
        bits = np.unpackbits(np.frombuffer(trace[pos+2:pos+18], dtype=np.uint8))
        image[:, x] = bits[::-1] * 255
    return image


def physical_entry(lines, gesture):
    # Run the native Renode RTC1 at 1024 Hz and change the actual GPIO
    # levels over virtual time. Slow only CPU instruction throughput during
    # the busy poll so the test does not need hundreds of millions of reads.
    def observe():
        if gesture != 'wipe':
            # The native peripherals take word accesses. Copy their
            # values to unused fixture RAM for one monitor record.
            lines.extend(['sysbus WriteDoubleWord 0x60002100 `sysbus ReadDoubleWord 0x50000810`',
                          'sysbus WriteDoubleWord 0x60002104 `sysbus ReadDoubleWord 0x40011504`',
                          'sysbus ReadBytes 0x60002100 8'])

    # On first use the loader scans both empty slots and the user area
    # before the debounce timer starts. Keep KEY2 pressed through that scan.
    lines.extend(['cpu PerformanceInMips 100', 'gpio1 OnGPIO 11 false', 'emulation RunFor "0.15"'])
    observe()
    lines.extend(['cpu PerformanceInMips 1', 'gpio1 OnGPIO 11 true', 'emulation RunFor "0.10"'])
    observe()
    if gesture == 'activate':
        lines.extend(['gpio1 OnGPIO 11 false', 'emulation RunFor "2.00"'])
        observe()
        lines.append('gpio1 OnGPIO 11 true')
    elif gesture == 'wipe':
        lines.extend(['gpio1 OnGPIO 10 false', 'emulation RunFor "0.04"',
                      'gpio1 OnGPIO 12 false', 'emulation RunFor "5.20"',
                      'gpio1 OnGPIO 10 true', 'gpio1 OnGPIO 12 true'])
    else:
        assert gesture == 'cancel'
        lines.extend(['gpio1 OnGPIO 11 false', 'emulation RunFor "0.08"'])
        observe()
        lines.append('gpio1 OnGPIO 11 true')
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
    # SPIM2, TWIM0, RTC2, TIMER3, RNG, PPI and GPIOTE as registers.
    source = ''.join(line for line in model.read_text().splitlines(True) if 'ApplySVD' not in line)
    source = re.sub(r'^(?:spi2|twi0|rtc2|timer3|rng|ppi|gpiote):[^\n]+(?:\n[ \t]+[^\n]*)*', '', source, flags=re.M)
    for name, addr in [('fixture', MAILBOX), ('capture', MAILBOX + 0x1000),
                       ('samples', MAILBOX + 0x2000), ('part', 0x10000000), ('uicr', 0x10001000), ('nvmc', 0x4001e000), ('spim2', 0x40023000),
                       ('twim0', 0x40003000), ('rng', RNG), ('rtc2', 0x40024000),
                       ('ppi', 0x4001f000), ('gpiote', 0x40006000), ('timer3', 0x4001a000)]:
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
        lines += ['machine Reset', *(f'gpio1 OnGPIO {i} true' for i in (10, 11, 12))]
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
            lines.append('gpio1 OnGPIO 11 false')
        if name == 'stalled_a':
            lines.append(f'sysbus WriteDoubleWord {MAILBOX + 20:#x} 1')
        lines += ['emulation RunFor "0.60"', f'sysbus ReadBytes {MAILBOX + 8:#x} 24']
        lines.extend(state)
        if name in scans:
            lines += ['sysbus ReadBytes 0x60001000 4096']
    (OUT / 'run.resc').write_text('\n'.join(lines + ['quit', '']))
    r = subprocess.run([renode, '--plain', '--disable-xwt', '--console', 'run.resc'], cwd=OUT,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=160)
    (OUT / 'raw.log').write_bytes(r.stdout)
    r.check_returncode()
    clean = re.sub(rb'\[\d\d:\d\d:[\d.]+\] \[\w+\] .*?\n', b'', r.stdout)
    responses = re.findall(rb'\[([\s0-9a-fA-Fx,]+)\]', clean)
    records = [bytes(int(x, 16) for x in re.findall(rb'0x([0-9a-fA-F]{2})', block))
               for block in responses]
    observed = {'short_activation', 'blocked_activation', 'enrollment', 'hard_recovery'}
    if len(records) != 3*len(cases) + len(scans) + 3*len(observed):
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
                level, tick = struct.unpack('<2I', records.pop(0))
                observations.append(((level >> 10) & 7, tick))
            print(name, 'GPIO levels and RTC1 ticks', observations)
            assert [v for v, _ in observations] == [5, 7, 5]
            first, released, pressed = [t for _, t in observations]
            assert first >= 32 and released - first >= 32
            if name in ('blocked_activation', 'enrollment'):
                assert pressed - released > 1024 + 22
            elif name == 'short_activation':
                assert 22 < pressed - released < 1024
        code, wake, count, stall, rev, addr = struct.unpack('<6I', records.pop(0))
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
        if name in ('blocked_activation', 'blocked_resume'):
            assert stall == 4 and addr == count == wake == 0
            continue
        if name == 'stalled_a':
            assert addr == VECTORS['a'] and stall == 2 and wake == 0 and count == 2
            continue
        now = 128 * (10*3600 + 8*60 + 32)
        if name == 'watchdog_reset':
            # Unlike a scripted reset, no GPIO stimulus reasserts the
            # unpressed keys. A low input schedules the debounce interval.
            assert stall == 2 and wake in (now + 4, now + 128), name
        elif expected == 4:
            # Only an enrollment or completed wipe may park on the QR.
            assert not version and addr == 0 and stall == 0, name
            assert wake == now + 3600 * 128, (name, wake)
        else:
            assert wake == (now + 128 if version else 0) and stall == 0, name
        if expected == 8 or name in ('no_command_wipe', 'rng_timeout'):
            assert addr == count == 0, name
        if name == 'repeat_owner':
            assert addr == 0 and count == 2  # initial clear only
        if version:
            assert addr == VECTORS['a' if rev == 1 else 'b']
            assert 0 < count <= 4096
        if name in scans:
            trace = records.pop(0)[:count]
            if version:
                # Loader clear then a separate app clear before the first line.
                assert trace[:4] == b'\x20\0\x20\0'
                trace = trace[2:]
            image = screen(trace)
            cv2.imwrite(str(OUT / (name + '.png')), image)
            if version:
                expected_image = cv2.imread(str(OUT / 'reference.pbm'), 0)
                expected_image[2:7, 2:7] = 0  # missing accelerometer
                assert np.array_equal(image, expected_image), name
            else:
                decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image.repeat(4, 0).repeat(4, 1))
                assert decoded == 'w1d:' + samples[name].hex(), name
    print(f'{len(cases)} simulated D2 boot and update checks passed.')


if __name__ == '__main__':
    main()
