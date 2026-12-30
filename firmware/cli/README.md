# W1 image tools

Run from `firmware/`. The CLI signs locally. The [BLE uploader](../ble/README.md) pipes a credential to `w1 transfer <nonce-hex> <a|b> <version> <app.bin>` and consumes a binary proof followed by the package. It handles radio I/O separately. Use these public test fixtures only in simulation.

```sh
bash device/build.sh
target/release/w1 demo target/renode/a.bin target/renode/b.bin
```

The demo enrolls a public test owner and confirms A. It interrupts B halfway through a sequence of 20-byte writes, checks that A still boots, runs one failed B trial and finally confirms a higher B version. This checks loader decisions on real binaries without executing their instructions.

## Try a signed package

The fixture below reproduces the simulator's public seed. Use a fresh output name on each run. Signing refuses to overwrite an existing file.

```sh
fixture='w1d:000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f'
public=$(printf '%s\n' "$fixture" | target/release/w1 owner)
printf '%s\n' "$fixture" | target/release/w1 sign a 1 target/renode/a.bin target/demo.w1
target/release/w1 info target/demo.w1
target/release/w1 verify "$public" a 0 target/demo.w1
```

`owner` prints only the public key. Both `owner` and `sign` require noninteractive standard input consisting of `w1d:`, 64 lowercase hex digits and optionally one LF or CRLF. Never put real credentials in command arguments, shell history or environment variables. This prototype does not promise RAM zeroization. Its test seeds are public.

`info` reads an untrusted header. `verify` takes the trusted public key, expected slot and exclusive version floor. Use 0 for a new owner. An image at or below the floor fails verification. A failed trial still consumes its version number. Link A at 0x40200 or B at 0x90200. See the [recovery guide](../recovery/README.md) for the wire format and remaining safety work.

Use `cargo test --locked --release -p w1` to check the host CLI without the Arm toolchain. The tests include an independent Ed25519 fixture and malformed input, wrong key format, tamper, wrong slot, version and file overwrite checks.
