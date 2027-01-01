#!/usr/bin/env bash
# Build the clock for both slots and alone, and the board test.
set -euo pipefail
cd "$(dirname "$0")/.."
target=thumbv7em-none-eabihf
out=target/clock
mkdir -p "$out"
build() {
  local name="$1" base="$2" limit="$3" app="$4"
  cargo rustc --release --locked -p w1-nrf --features "$app" --bin "w1-$app" --target "$target" -- \
    -C "link-arg=--defsym=IMAGE=$base" -C "link-arg=--defsym=LIMIT=$limit"
  local elf="${CARGO_TARGET_DIR:-target}/$target/release/w1-$app"
  arm-none-eabi-size "$elf"
  arm-none-eabi-objcopy -O binary "$elf" "$out/$name.bin"
  python3 - "$out/$name.bin" "$base" "$limit" <<'PY'
from pathlib import Path
import struct
import sys

path = Path(sys.argv[1])
base, limit = (int(addr, 0) for addr in sys.argv[2:])
image = path.read_bytes()
assert len(image) <= limit
stack, entry, *faults = struct.unpack_from('<64I', image)
assert stack == 0x20040000
assert len(set(faults)) == 1 and entry != faults[0]
assert all(256 <= fn - base < len(image) and fn & 1 for fn in [entry, *faults])
assert image[entry - base - 1:entry - base + 1] == b'\x72\xb6'  # CPSID i
print(f'{path} vectors verified at {base:#x}, reset at {entry - 1:#x}')
PY
}
# The first 512 bytes of each slot belong to its signed header.
build a 0x40200 0x4fe00 clock
build b 0x90200 0x4fe00 clock
build standalone 0 0x100000 clock
build selftest 0 0x100000 selftest
