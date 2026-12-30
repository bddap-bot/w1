# W1

A programmable nRF52840 watch with an always-visible monochrome display.

**[Rev D fit study](studies/W1D/README.md)** pairs a rechargeable LiPo with USB-C and solar. The current D2 design adds a flashlight and two-way infrared at 12 o’clock, plus a front microphone inlet. The [Fit Lab](https://bddap-bot.github.io/w1/fit/) and [D2 previews](https://github.com/bddap-bot/w1/releases) track the current study. [The independent review](studies/W1D/review.md) found power and mechanical problems that the automated checks missed.

The goal is to scan a code on the watch, send your application over Bluetooth from a phone or laptop, and recover from bad firmware with a physical control. A factory reset should revoke the previous owner's credentials and generate a fresh enrollment secret.

**Fully functional without an enclosure.** The board, attached display and protected battery must support normal operation, flashing and hard recovery on a bench. No case pressure, wearable strap, special jig or owner soldering should be needed. See the [D2 assembly study](studies/W1D/assembly.md) for the first fit checks. Enclosure-free operation is a requirement, and the hardware still needs testing.

**Power requirement.** Any combination of supported peripherals must be able to operate simultaneously without electrical instability throughout the supported battery range. Apps can trade battery life for performance without having to stagger operations to keep the watch stable. [Rev C validation is still open.](W1C/README.md#simultaneous-peripheral-operation)

**Engineering prototype.** D2 has a [draft KiCad schematic](studies/W1D/electrical/README.md), [Rust BSP](firmware/bsp/) and [recovery loader](firmware/recovery/). The hardware is unbuilt. The loader executes in Renode. Board routing, physical protection, on-device enrollment, BLE installation and hardware validation remain open. Do not flash the test firmware or order boards from these files.

![W1 D2 four-color print face](https://bddap-bot.github.io/w1/face.png)

## Try it without hardware

**[Virtual watch](https://bddap-bot.github.io/w1/virtual/)** runs the Rust updater and display code in your browser. Confirm the first install, crash the next one and watch the old version come back. The [firmware workspace](firmware/) includes an editable face, host CLI, two-slot simulator and Cortex-M4 integration tests.

[Open W1 Labs](https://bddap-bot.github.io/w1/). Inspect D2 by hovering over a part or tapping it. For a 1:1 wrist check download `W1D-Print.zip` from the [current preview](https://github.com/bddap-bot/w1/releases) and follow the [four-color printing guide](studies/W1D/print.md). To build all D2 preview assets locally run `nix-shell --run 'make preview'`.

### Rev C archive

- [Watch Lab](https://bddap-bot.github.io/w1/watch/) lets you orbit the case, separate the layers, and inspect the battery and radio. Select **Inside** for an open-back view. The clock, stopwatch and demo QR run in JavaScript.
- [Power Lab](https://bddap-bot.github.io/w1/power/) lets you change battery resistance, capacitance and workload. Explore 684 simulated supply cases alongside an average-current calculator.
- [Four-color print](https://github.com/bddap-bot/w1/releases/download/v0.1.0/W1C-Print.zip) is a full-size solid mockup of Rev C. See the [print instructions](downloads/README.md) for slicer settings and alternatives.

## Explore the design

The download links below point to the [v0.1.0 Rev C preview](https://github.com/bddap-bot/w1/releases/tag/v0.1.0), which includes three earlier layout experiments. Current builds use only the 48 × 45 mm four-layer Rev C board. [All releases](https://github.com/bddap-bot/w1/releases) include a checksum manifest.

| Area | Starting point |
| --- | --- |
| Rev C baseline | [Design notes and pin assignments](W1C/README.md) · [Schematic PDF](https://github.com/bddap-bot/w1/releases/download/v0.1.0/W1C-Schematic.pdf) · [KiCad projects](https://github.com/bddap-bot/w1/releases/download/v0.1.0/W1C-Hardware.zip) |
| Case | [STEP assembly and fit samples](https://github.com/bddap-bot/w1/releases/download/v0.1.0/W1C-Mechanical.zip) · [CadQuery source](W1C/src/case.py) |
| Firmware | [Rust verifier and Renode tests](W1C/firmware/) · [Abstract power-cut model](W1C/src/cuts.py) |
| Design experiments | [Smaller boards, two-layer routing and power](studies/README.md) |
| Viewer and mockup | [Build sources](tools/) |

The 48 × 45 mm Rev C board puts all 54 soldered parts on the wrist side and leaves the display side visible. It has three user buttons, reset, an accelerometer, magnetometer, pressure and light sensors, a microphone, piezo, RGB LED, NFC antenna connector, six GPIO pads and SWD contacts. The NFC antenna harness, battery protection and display flex still need physical verification.

## Run a first test

With [rustup](https://rustup.rs) installed, run the D2 host tests and render a face.

```sh
cd firmware
cargo test --workspace --locked --release
cargo run --locked -p w1-bsp --example watch > target/face.pbm
```

Use [make simulate](firmware/README.md) from the root for the D2 Cortex-M4 tests. The [Rev C firmware guide](W1C/firmware/README.md) covers the separate two-radio experiment. All keys and QR payloads in this repository are deterministic public test fixtures. Never reuse them as credentials.

For the board, extract the hardware archive and open `W1C/pcb/W1.kicad_pro` in KiCad 10. Read the [verification reports](https://github.com/bddap-bot/w1/releases/download/v0.1.0/W1C-Checks.zip) and [release gates](W1C/README.md#release-gates) before changing the layout. To build the current Rev C release files from a clean checkout, use [Nix](https://nixos.org/download/) to run `nix-shell --run 'make release'`. The [build guide](RELEASING.md) covers other setups. The project tracks generators, project settings and reviewed routing. Generated boards, models, viewers and reports stay out of Git.

## License

Original project work is available under [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your option. See [third-party notices](THIRD-PARTY.md).
