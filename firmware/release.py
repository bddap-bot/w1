"""Write the images to install on a board over its debug port as Intel HEX."""
import hashlib
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'nrf'))
from machine import PINS

CLOCK = ROOT / 'target/clock'
OUT = ROOT.parent / 'dist/firmware'
# User configuration of the nRF52840 (Product Specification, UICR). Erased
# flash holds ones, so a chip erase must come first.
UICR = {
    0x10001200: PINS['RESET'].psel,  # both PSELRESET words, for the RST pad
    0x10001204: PINS['RESET'].psel,
    0x10001208: 0xffffff5a,  # APPROTECT: startup.s holds the other half
    0x1000120c: 0xfffffffe,  # NFCPINS: plain GPIO
}
# Without this an app could patch the loader in the breakpoint unit, which a
# soft reset keeps, and a loader patched so would run unprotected.
LOADER_UICR = {0x10001210: 0xffff00ff}  # DEBUGCTRL: CPUFPBEN off


def words(registers):
    return [(address, value.to_bytes(4, 'little')) for address, value in registers.items()]


def record(kind, address, data=b''):
    body = struct.pack('>BHB', len(data), address, kind) + data
    return f':{(body + bytes([-sum(body) & 255])).hex().upper()}\n'


def intel_hex(segments):
    lines, upper = [], None
    for start, data in segments:
        for at in range(0, len(data), 16):
            address = start + at
            if address >> 16 != upper:
                upper = address >> 16
                lines.append(record(4, 0, upper.to_bytes(2, 'big')))
            lines.append(record(0, address & 0xffff, data[at:at+16]))
    return ''.join(lines) + record(1, 0)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    images = {
        'w1-selftest': ('selftest', words(UICR)),
        'w1-clock': ('standalone', words(UICR)),
        'w1-loader-install': ('loader', words(UICR | LOADER_UICR)),
        'w1-loader-repair': ('loader', []),
    }
    sums = ''
    for name, (source, extra) in images.items():
        text = intel_hex([(0, (CLOCK / f'{source}.bin').read_bytes()), *extra])
        (OUT / f'{name}.hex').write_text(text)
        sums += f'{hashlib.sha256(text.encode()).hexdigest()}  {name}.hex\n'
    (OUT / 'SHA256SUMS.txt').write_text(sums)
    print(sums, end='')


if __name__ == '__main__':
    main()
