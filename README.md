# W1

A programmable, coin-cell watch built around an nRF52840 and an always-visible 128 × 128 memory LCD.

The goal is to scan a code on the watch, send your application over Bluetooth from a phone or laptop, and recover from bad firmware with a physical control. A factory reset should revoke the previous owner's credentials and generate a fresh enrollment secret.

**Engineering prototype.** The hardware is unbuilt. The verifier and radio demos run in an emulator. On-device enrollment, Bluetooth installation, isolation and power-loss recovery are still under development. Do not flash the test firmware or order boards from these files.

![Rev C assembly on the left and printable four-color appearance model on the right](docs/assembly.jpg)

## Try it without hardware

Download the HTML files and open them locally in a browser. Both work offline.

- [Watch Lab](downloads/W1C-Watch-Lab.html) lets you orbit the case, separate the layers, inspect the battery and radio, and compare four board layouts. Select **Inside** for an open-back view. The clock, stopwatch and demo QR run in JavaScript.
- [Power Lab](downloads/W1C-Power-Lab.html) lets you change battery resistance, capacitance and workload. Explore 684 simulated supply cases alongside an average-current calculator.
- [Four-color print](downloads/W1C-Four-Color.3mf) is a full-size solid mockup of the watch on the right. See the [print instructions](downloads/README.md) for slicer settings and alternatives.

## Explore the design

| Area | Starting point |
| --- | --- |
| Rev C baseline | [Design notes and pin assignments](W1C/README.md) · [Schematic PDF](W1C/checks/W1C-Schematic.pdf) · [KiCad project](W1C/pcb/W1.kicad_pro) |
| Case | [STEP assembly](W1C/mechanical/W1C.step) · [Printable fit samples](W1C/mechanical/) · [CadQuery source](W1C/src/case.py) |
| Firmware | [Rust verifier and Renode tests](W1C/firmware/) · [Abstract power-cut model](W1C/src/cuts.py) |
| Design experiments | [Smaller boards, two-layer routing and power](studies/README.md) |
| Viewer and mockup | [Build sources](tools/) |

The 48 × 45 mm Rev C board puts all 54 soldered parts on the wrist side and leaves the display side visible. It has three user buttons, reset, an accelerometer, magnetometer, pressure and light sensors, a microphone, piezo, RGB LED, NFC antenna connector, six GPIO pads and SWD contacts. The NFC antenna harness, battery protection and display flex still need physical verification.

## Run a first test

With Rust and Cargo installed, run the host-side checks on a signed test image.

```sh
cd W1C/firmware
cargo test --locked --release --lib
```

The [firmware guide](W1C/firmware/README.md) also covers the emulated Cortex-M4 and two-radio tests. All keys and QR payloads in this repository are deterministic public test fixtures. Never reuse them as credentials.

For the board, start in KiCad 10 with the Rev C project. Read the [verification reports](W1C/checks/) and [release gates](W1C/README.md#release-gates) before changing the layout. Work in a disposable copy when running generators. Some regenerate the complete schematic or board.

## License

Original project work is available under [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your option. See [third-party notices](THIRD-PARTY.md).
