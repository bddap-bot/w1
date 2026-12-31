# W1D · Rechargeable watch study

**D2 Direct** is the current design. The [assembly study](assembly.md) puts the solar strip, light sensor, RGB LED and microphone inlet on the display face. The flashlight and infrared pair face the 12 o’clock edge. The rear carries a soldered NFC coil. All functions should remain available with the enclosure removed.

**Unbuilt.** The feature set is provisionally frozen. D2 has a [draft schematic and shared pin map](electrical/README.md), [emulated loader and Rust BSP](../../firmware/) and nominal fit and power calculations. The [trial PCB](electrical/board.md) places 153/153 schematic references and routes 460/460 terminals. The BOM covers 139 items in 78 groups. The remaining 14 references are test pads. Fabrication, assembly, firmware and cell qualification remain open. Read the [independent review](review.md) before reusing any part of it.

## Front layout

Keep the body close to the combined size of the display module and solar panel. Allow room for usable controls, a side vent and reliable assembly.

| Part | Nominal dimensions |
| --- | --- |
| Cased watch, including controls, without cable or band | **49.3 × 34.2 × 13.2 mm** |
| Bare assembly with USB-C receptacle, button stems and nominal pack | 47.22 × 31.54 × 9.40 mm |
| PCB | 45.9 × 31.4 × 0.8 mm, 0.8 mm corner radius |
| [Sharp LCD](display.md) | 30.30 × 26.60 mm glass with 128 × 128 pixels in a 23.04 mm square |
| Solar strip | 8 × 23 mm |

The border measures 2.45 mm on the left, 2.80 mm below the glass and 4.80 mm on the top and right. The extra space at the upper right accommodates the [rear piezo sounder](assembly.md#piezo-sounder). A 3.15 mm channel between the two modules carries the front sensors, RGB indicator and flex. The 8 × 23 mm solar panel shares the upper edge of the 30.30 × 26.60 mm glass. A nonconductive W1 mark occupies the 3.6 mm below the panel. This keeps the solar lands clear of the Bluetooth antenna strip. Centering the shorter panel vertically would put its lower land inside that strip. The visible pixels are offset within the module.

The panel clears the slot by 0.58 mm and leaves 3.4 mm to both the top and right PCB edges. The active display covers 31.9% of the watch face. The trial uses a six-layer board with two-sided assembly. Confirm stackup, assembly sequence and cost with a fabricator.

## What the model checks

[fit.py](fit.py) checks every pair of solid reservations, including removable strap and inserted plug, with bounding boxes and exact solid intersections for potential conflicts. It measures the margins and checks the active rectangle, 0.20 mm nominal switch travel plus a separate 0.10 mm clearance allowance, sensor and sound paths, USB insertion, a 0.75 mm growth allowance behind the pouch and a 3.8 mm antenna strip along the bottom edge. It exports STEP assemblies, printable size gauges, machine-readable reports and the meshes for the offline viewer. Colored markings and screen art are illustrative and excluded from interference checks.

- The glass clears the frame by 1.46 mm in the nominal model. Measure corner relief, shimming, retention, edge load and print errors before fitting glass.
- The solar lands clear the Bluetooth antenna strip by 0.60 mm. The Bluetooth antenna faces six o’clock. The [optical paths](https://bddap-bot.github.io/w1/fit/#optics) point out of the opposite edge. The plastic transmitter lens projects 0.14 mm beyond the board. The LCD sits in front of the radio. Check every copper layer against the module guide and test through the complete case on a wrist.
- The 0.11 mm flex has a 1.075 mm nominal straight lead and a 0.60 mm center radius. [Tail position matters](display.md#cable-length-tolerance). The ±0.20 mm exit error sweep includes a 0.05 mm clearance screen at the corners. The connector slot and control bodies are approximations. Verify the 0.05 mm button cap gap, latch access, polarities, cable boots, optical cones, microphone loss and pressure equalization. Test insulating barriers and compliant glass retention before assembly.
- The rear placement blocks reserve space for major functions. The [board](electrical/board.md) includes the USB-C receptacle, input protection, solar charger, converter, supervisor, four-wire battery socket, sense circuit and sounder. Qualify the pack, harness, barometer vent, sound path, passives and charging path. Validate NFC coupling and the optical stack. Neither the case nor USB-C opening has a water or sweat rating.

## Power and recovery

Use [USB-C as the primary input](power.md), BLE for uploads and a single 23 × 8 mm [solar strip](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) as a supplement. The 26.02 × 19.75 × 3.8 mm allowance comes from a [two-wire 150 mAh example](https://www.adafruit.com/product/1317). We still need an approved protected four-wire pack with an electrically isolated, bonded thermistor and a [factory-crimped lead](assembly.md#j3-and-the-pack-lead). Include the wiring, protection, cell expansion, charging profile, current limits and temperature limits in qualification. No pack is approved for this study.

Supported peripherals must operate simultaneously without app-managed staggering throughout the supported battery range. [rail.py](rail.py) bounds charge deficits and source sag. It is an analytical screen with assumed response times. The [simultaneous load model](power.md#simultaneous-operation) allocates 98 mA to the 3 V rail. Enabling both switched supplies together raises this to 106 mA at 1 V/ms or 115 mA at 2.3 V/ms. With oversized banks the corresponding steps are 110 and 126 mA. Verify the ramp, voltage limits, pack response and cold starts in hardware. External power must permit recovery of a depleted device without relying on the installed application.

Reserve a guarded hardware reset on the left and three finger controls on the right. Double-press the upper right button (Key 1) within 400 ms to toggle the white LED in the default watch app. Keep reset independent of that gesture. Reset must reach protected recovery even if an app hangs. Require physical confirmation to wipe, revoke old credentials, generate a fresh secret and show its QR. Preserve a verified image during update. Try the update policy in the [virtual watch](https://bddap-bot.github.io/w1/virtual/). Physical controls, secret handling and fault recovery still need hardware validation.

## Reproduce and print

For a **solid four-color model** use the [print guide](print.md). To generate the entire D2 preview run `make preview`. For the split case and captive controls use the [bench fit kit](enclosure.md).

From a source checkout with the [build dependencies](../../RELEASING.md), run the following in the project root.

```sh
npm --prefix tools ci --no-audit --no-fund
python3 studies/W1D/fit.py
python3 studies/W1D/rail.py > dist/W1D/rail.txt
python3 studies/W1D/viewer.py
```

Open `dist/W1D/W1D-Fit-Lab.html` locally in a WebGL 2 browser. Click or tap a part to see its name, purpose and nominal size. Use the part selector to find a component, hide the shell or pack to see inside, and drag to orbit. Double-press Key 1 to preview the flashlight. The preview demonstrates the gesture and position only.

`D2.step` contains the cased assembly and `D2-board.step` contains the uncased solids. These represent space reservations. The nominal size of a group spans all its pieces. Keep generated files out of version control.

The 13.2 mm bench kit incorporates the solar clearance in the bezel. The microphone gasket spans 2.8 mm. Check the fit with inert parts only.

## Repeat the browser rendering test

With Python Playwright and its Chromium installed, run `python3 tools/test_fit.py` after building the lab. The test compares screenshots of the visible canvas across repeated views in one session. It forces two graphics resets, checks the recovery message and compares the restored component and optics views with their originals.

For [#23](https://github.com/bddap-bot/w1/issues/23), use `--headed --passes 12 --parts` on an idle GPU and repeat under load. Use `--chromium /path/to/chromium` to select another executable. Record the printed renderer and context events. Options for ANGLE include `--angle gl`, `--angle vulkan` and `--angle swiftshader`. The last option runs a software control on trusted, locally built content. Recovery after a known context loss and intermittent partial frames without a loss need separate checks.
