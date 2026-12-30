#!/usr/bin/env bash
# Build simulated Cortex-M4 binaries into the ignored target directory.
set -euo pipefail
cd "$(dirname "$0")/.."
out=target/renode
target=thumbv7em-none-eabihf
mkdir -p "$out"
cargo rustc --locked --release --target "$target" -p w1-device --features sim --bin loader -- \
  -C link-arg=--defsym=LIMIT=0x40000 -C link-arg=-Tnrf/image.x
elf="${CARGO_TARGET_DIR:-target}/$target/release/loader"
arm-none-eabi-size "$elf"
arm-none-eabi-objcopy -O binary "$elf" "$out/loader.bin"
cargo build --locked --release -p w1
cargo run --locked --release -p w1-bsp --example watch > "$out/reference.pbm"
bash nrf/build.sh
