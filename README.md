# W1

A programmable nRF52840 watch with an always-visible monochrome display.

**[Rev D fit study](studies/W1D/README.md)** pairs a rechargeable LiPo with USB-C and solar. The [optics view](https://bddap-bot.github.io/w1/fit/#optics) shows the flashlight and two-way infrared at 12 o’clock and the Bluetooth antenna at 6 o’clock. The microphone inlet is on the front. The [Fit Lab](https://bddap-bot.github.io/w1/fit/) and [D2 previews](https://github.com/bddap-bot/w1/releases) track the current study. [The independent review](studies/W1D/review.md) found power and mechanical problems that the automated checks missed.

**Fabrication is blocked.** The [display cable sweep](https://bddap-bot.github.io/w1/board/#assembly/J1) checks the route past nearby parts. Verify insertion on a [physical sample](studies/W1D/display.md#last-130-mm-of-insertion), qualify charging and test all loads together before approving a board.

The goal is to scan a code on the watch, send your application over Bluetooth from a phone or laptop, and recover from bad firmware with a physical control. A factory reset should revoke the previous owner's credentials and generate a fresh enrollment secret.

**Fully functional without an enclosure.** The board, attached display and protected battery must support normal operation, flashing and hard recovery on a bench. No case pressure, wearable strap, special jig or owner soldering should be needed. See the [D2 assembly study](studies/W1D/assembly.md) for the first fit checks. Enclosure-free operation is a requirement, and the hardware still needs testing.

**Power requirement.** Any combination of supported peripherals must be able to operate simultaneously without electrical instability throughout the supported battery range. Apps can trade battery life for performance without having to stagger operations to keep the watch stable. [Rail validation](studies/W1D/power.md) remains open.

**Engineering prototype.** D2 has a [draft KiCad schematic](studies/W1D/electrical/README.md), [Rust BSP](firmware/bsp/) and [recovery loader](firmware/recovery/). The hardware is unbuilt. The [six-layer PCB](studies/W1D/electrical/board.md) routes all 460 connected terminals, including a latching USB charge switch, switched pack measurement and piezo sounder. Pack qualification, charge faults, layout review and physical tests remain open. The [signed update tests](firmware/device/) now boot the [watch clock](firmware/nrf/) from either flash slot on an emulated Cortex-M4. Live BLE, on-device enrollment, protected recovery and hardware validation remain open. Do not flash the test firmware or order boards from these files.

![W1 D2 four-color print face](https://bddap-bot.github.io/w1/face.png)

## Try it without hardware

**[Virtual watch](https://bddap-bot.github.io/w1/virtual/)** runs the Rust updater and display code in your browser. Confirm the first install, crash the next one and watch the old version come back. The [firmware workspace](firmware/) includes an editable face, host CLI, two-slot simulator and Cortex-M4 integration tests.

[Open W1 Labs](https://bddap-bot.github.io/w1/). Inspect D2 by clicking or tapping a part. Follow the [IR detector trace](https://bddap-bot.github.io/w1/board/#PHOTO) or the [battery path](https://bddap-bot.github.io/w1/board/#STO) on the inner power layer. For a 1:1 wrist check download `W1D-Print.zip` from the [current preview](https://github.com/bddap-bot/w1/releases) and follow the [four-color printing guide](studies/W1D/print.md). For case assembly and button travel, use the [inert bench kit](studies/W1D/enclosure.md) from `W1D-Enclosure.zip`. To build all D2 preview assets locally run `nix-shell --run 'make preview'`.

## Build and test

From the project root with [the tools installed](RELEASING.md), run `make check` for host tests, `make simulate` for the Cortex-M4 model and scanner checks, or `make verify` for the release preview, KiCad checks and Pages. Change [the watch face](firmware/bsp/src/face.rs), run `make virtual` and open `dist/W1D/W1D-Virtual-Watch.html`.

[MIT](LICENSE-MIT) OR [Apache-2.0](LICENSE-APACHE). See [third-party notices](THIRD-PARTY.md).
