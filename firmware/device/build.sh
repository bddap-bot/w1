#!/usr/bin/env bash
# Build the loader for the simulators and for a board, then the apps.
set -euo pipefail
cd "$(dirname "$0")/.."
target=thumbv7em-none-eabihf
elf="${CARGO_TARGET_DIR:-target}/$target/release/loader"
loader() {
  cargo rustc --locked --release --target "$target" -p w1-device --features "$1" --bin loader -- \
    -C link-arg=--defsym=LIMIT=0x40000 -C link-arg=-Tnrf/image.x
  arm-none-eabi-size "$elf"
  mkdir -p "$(dirname "$2")"
  arm-none-eabi-objcopy -O binary "$elf" "$2"
}
loader board target/clock/loader.bin
loader sim target/renode/loader.bin
cargo build --locked --release -p w1
bash nrf/build.sh
