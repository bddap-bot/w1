#!/usr/bin/env bash
# Build simulated Cortex-M4 binaries into the ignored target directory.
set -euo pipefail
cd "$(dirname "$0")/.."
out=target/renode
target=thumbv7em-none-eabihf
mkdir -p "$out"
build() {
  cargo rustc --locked --release --target "$target" -p w1-device --features renode --bin "$1" -- \
    -C "link-arg=--defsym=IMAGE=$2" -C "link-arg=--defsym=LIMIT=$3" -C link-arg=-Tdevice/link.x
  local elf="${CARGO_TARGET_DIR:-target}/$target/release/$1"
  arm-none-eabi-size "$elf"
  arm-none-eabi-objcopy -O binary "$elf" "$out/$4.bin"
}
build loader 0 0x40000 loader
build watch 0x40200 0x4fe00 a
build watch 0x90200 0x4fe00 b
cargo build --locked --release -p w1
cargo run --locked --release -p w1-bsp --example watch > "$out/reference.pbm"
bash nrf/build.sh
