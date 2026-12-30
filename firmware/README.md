# W1 D2 firmware

Try the [virtual watch](https://bddap-bot.github.io/w1/virtual/) with no hardware. Install v1 and confirm it. Install v2, then choose **Simulate crash**. The watch boots v1 and reserves v3 for the next update. Enter recovery, hold the reset action for five seconds and try the previous owner's key.

**Unbuilt prototype.** The browser runs Rust compiled to WebAssembly, including the signature and flash policy and the display renderer. Its test host signs a fixed sample payload, simulates controls and draws the watch locally. No connection, real credentials, execution of uploaded files or permanent storage. The Cortex-M4 test below actually executes two separately linked Rust applications in Renode. All example seeds, signatures and enrollment codes are public fixtures. Do not flash test images.

## Change the watch face

From the repository root, edit [the reference face](bsp/src/face.rs), then run the following with Rust and Node installed. The repository toolchain pins the host, Thumb and WebAssembly targets.

```sh
make virtual
```

Open `dist/W1D/W1D-Virtual-Watch.html` directly and install the sample app. For just the 128 × 128 bitmap, run the following.

```sh
cd firmware
mkdir -p target
cargo run --locked -p w1-bsp --example watch > target/face.pbm
```

The [BSP guide](bsp/README.md) covers sub-frame updates, button gestures, infrared and the physical panel interface. All applications draw in upright wrist coordinates. Pins come from the [same map as the schematic](../studies/W1D/electrical/pins.csv).

## Standalone clock

The [bring-up firmware](nrf/README.md) has its own reset vector, LCD output, adjustable clock, minute and seconds displays and hardware diagnostics. It does not depend on the simulator mailbox. Its CPU test executes the image with scripted hardware responses. This standalone target and the signed recovery fixtures are separate builds. A protected production image still needs to combine them.

## Run the actual Thumb binaries

From a checkout without spaces in its path, use the [project toolchain](../RELEASING.md).

```sh
nix-shell --run 'make check simulate'
```

With the individual tools installed, run `make check` for host tests, `make arm` to cross-compile and `make simulate` for the emulator and QR corpus. Set `W1_RENODE_MODEL` to the absolute path of Renode’s nrf52840.repl if it lives outside the default location.

[The runner](device/run.py) signs two slot builds with the [CLI](cli/README.md), loads blank storage and the [loader](device/src/bin/loader.rs) into a simulated nRF52840, then sends commands and ordered 20-byte writes through a RAM mailbox. On successful verification the processor loads the application's stack pointer, relocates its vector table and jumps to the signed Thumb entry point. The [sample app](device/src/bin/watch.rs) draws two successive frames and returns a health marker. A separate test command stands in for a trusted confirmation service. The simulator decodes the captured Sharp SPI bytes, scans both enrollment QR images and compares the watch pixels with the host renderer. Inspect `firmware/target/renode/` for PNGs and logs.

The 19 cases include a refused power gate, stale proof, partial update, corrupt bytes, a replay, an unconfirmed boot, hard recovery, a factory reset and an old signing key. Independent Rust tests cut power between individual flash operations. Synthetic scanner tests check the QR matrices and the alternate mask. All are software tests.

## Trust boundary

| Layer | Exists now | Needed before deployment |
| --- | --- | --- |
| [Recovery](recovery/README.md) | Ed25519 manifest, streamed body, SHA-256 readback, alternating commit pages, rollback and wipe intent | Protected loader, secure commissioning and zeroization, watchdog, physical confirmation and power qualification |
| [Storage](nvm/README.md) | Bounded nRF52840 NVMC adapter, mock register and fault tests | Measure on silicon. Schedule flash operations around BLE deadlines and keep inversion running |
| [I/O](nrf/README.md) | Standalone clock, controls, motion diagnostics and sleep testing | Check waveforms, board pinout, interrupts and reset behavior with real parts |
| Update transport | [BLE client and GATT receiver](ble/README.md), signed challenge, rate limits and acknowledged framing | Radio stack, device authentication, entropy, power measurements and live transfers |
| Application | Two signed, slot-linked Thumb fixtures | Privilege separation, service ABI, trusted health check and a rollback watchdog |

**Recommended first deployment architecture.** Keep native Rust apps, but run untrusted app code unprivileged. The resident loader owns flash, reset, interrupt vectors, clocks, power gates and the minimum radio and display paths required to recover. Expose bounded services for app operations. Deny untrusted access to DMA programming, flash control, UICR and privileged storage. Validate every app buffer, test hung and malformed apps, and preserve a physical recovery path independent of both the app and battery state. The current emulator deliberately jumps directly to a privileged fixture. It does not enforce these protections.

Having the QR authorizes an owner to sign an image. It cannot vouch for that image's behavior. The browser demo uses a fixed, predictable key sequence solely to reproduce transitions. Production requires fresh device entropy, a local-only QR, protected key handling and an independently reviewed enrollment and update protocol.
