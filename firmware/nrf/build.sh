#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
target=thumbv7em-none-eabihf
cargo build --release --locked -p w1-nrf --features bringup --bin w1-bringup --target "$target"
elf="${CARGO_TARGET_DIR:-target}/$target/release/w1-bringup"
arm-none-eabi-size "$elf"
python3 - "$elf" <<'PY'
import struct
import subprocess
import sys
import tempfile

elf = sys.argv[1]
with tempfile.TemporaryDirectory() as work:
    path = work + "/bringup.bin"
    subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", elf, path], check=True)
    with open(path, "rb") as f:
        image = f.read()
stack, entry, *faults = struct.unpack_from('<64I', image)
assert stack == 0x20040000
assert len(set(faults)) == 1 and entry != faults[0]
assert all(256 <= fn < len(image) and fn & 1 for fn in [entry, *faults])
assert image[entry - 1:entry + 1] == b'\x72\xb6'  # CPSID i
print(f'D2 standalone vectors verified, reset at {entry - 1:#x}. No firmware package produced.')
PY
