#!/usr/bin/env bash
# Simulation only. Never install these images on hardware.
set -euo pipefail
cd "$(dirname "$0")"
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-target}"
out=target/renode
mkdir -p "$out"
cargo rustc --locked --release --target thumbv7em-none-eabihf --bin w1-check -- -C link-arg=-Tlink.x
cp "$CARGO_TARGET_DIR/thumbv7em-none-eabihf/release/w1-check" "$out/verifier.elf"
arm-none-eabi-objcopy -O binary "$out/verifier.elf" "$out/verifier.bin"
sed 's/\. = 0;/. = 0x40080;/' link.x > "$out/app.x"
arm-none-eabi-gcc -mthumb -mcpu=cortex-m4 -nostdlib -T"$out/app.x" app.S -o "$out/app.elf"
arm-none-eabi-objcopy -O binary "$out/app.elf" "$out/app.bin"
arm-none-eabi-size "$out/verifier.elf" "$out/app.elf"
