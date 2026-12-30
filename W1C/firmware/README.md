# W1 firmware experiments

**Simulation only. Never flash the generated binaries to hardware.** The keys are public test fixtures. A successful boot transfers control to a privileged Thumb application that writes a marker in RAM.

## Test on a development machine

With rustup, which installs the version in [rust-toolchain.toml](../../rust-toolchain.toml), run the verifier test from this directory.

```sh
cargo test --locked --release --lib
```

The test covers a signed image, all 1,248 single-bit mutations and 156 truncations of the fixture, alternate owner and version checks, and 31 combinations of control flags.

## Run the Cortex-M4 tests

Use Bash, Rust with rustup, Arm GNU tools (`arm-none-eabi-gcc`, `arm-none-eabi-objcopy` and `arm-none-eabi-size`), Python 3, and Renode on PATH. The scripts use Renode's nRF52840 platform and were tested with Renode 1.17.1 portable on Linux. If your installation keeps platforms elsewhere, set `W1_RENODE_MODEL` to the absolute path of `nrf52840.repl`. Run in a checkout whose path contains no spaces.

With Nix, `nix-shell --run 'make tests'` from the repository root provides these and runs everything below. Without it:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r ../../tools/requirements.txt
bash build.sh
python3 emulate.py
python3 linktest.py
```

The scripts write images and raw emulator logs to `target/renode/`. They regenerate `../checks/renode.txt` and `../checks/link.txt` in order.

- `emulate.py` generates the fixtures, runs 13 boot scenarios and checks the decision code and application marker. The owner key, version floor and simulated controls are fixed or injected.
- `linktest.py` reuses these fixtures to exchange eight shuffled chunks between two simulated radios. It checks complete, tampered and incomplete transfers. The receiver verifies an image in RAM only.

Enrollment, recovery, wiping and rollback are decisions in this prototype. Persistent flash writes, protected storage, isolation, physical controls and a BLE GATT client remain future work. Renode reports unimplemented radio whitening registers. The tests establish neither radio interoperability nor on-device timing.
