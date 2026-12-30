# W1D · Rechargeable watch study

**D2 Direct** is the current design. The [assembly study](assembly.md) puts the solar strip, light sensor, RGB LED and microphone inlet on the display face. The flashlight and infrared pair face the 12 o’clock edge. The rear carries a soldered NFC coil. All functions should remain available with the enclosure removed.

**Unbuilt.** The feature set is provisionally frozen. D2 has a [draft schematic and shared pin map](electrical/README.md), [emulated loader and Rust BSP](../../firmware/) and nominal fit and power calculations. It has no routed board, deployable firmware or verified cell. Rev C remains the last routed reference. Read the [independent review](review.md) before reusing any part of it. In particular, the coin cell cannot meet the simultaneous-load requirement.

## Front layout

Keep the body close to the combined size of the display module and solar panel. Favor even margins, usable controls and reliable assembly.

| Part | Nominal dimensions |
| --- | --- |
| Cased watch, including controls, without cable or band | **46.7 × 32.2 × 12.8 mm** |
| Bare assembly with USB-C receptacle, button stems and nominal pack | 45.22 × 29.40 × 9.35 mm |
| PCB | 43.9 × 29.4 mm |
| [Sharp LCD](display.md) | 30.30 × 26.60 mm glass with 128 × 128 pixels in a 23.04 mm square |
| Solar strip | 8 × 23 mm |

D2 uses a **2.8 mm border** along the outside of the glass and a matching 2.8 mm channel for the front sensors, RGB indicator and flex. The 8 × 23 mm solar panel shares the lower edge of the 30.30 × 26.60 mm glass. A nonconductive W1 mark occupies the 3.6 mm above the panel. This keeps the solar lands clear of the Bluetooth antenna strip. Centering the shorter panel vertically would put its upper land inside that strip. The visible pixels are offset within the module.

The panel clears the slot by 0.92 mm and leaves 1.4 mm to the PCB edge. The active display covers 35.3% of the watch face. Begin with two-sided assembly on four layers. Confirm the layer count and assembly cost after routing.

## What the model checks

[fit.py](fit.py) checks every pair of solid reservations, including removable strap and inserted plug, with bounding boxes and exact solid intersections for potential conflicts. It measures the margins and checks the active rectangle, nominal 0.35 mm control stroke, sensor and sound paths, USB insertion, a 0.75 mm growth allowance behind the pouch and a rear 3.8 mm antenna strip. It exports STEP assemblies, printable size gauges, machine-readable reports and the meshes for the offline viewer. Colored markings and screen art are illustrative and excluded from interference checks.

- The glass clears the frame by 1.81 mm in the nominal model. Measure corner relief, shimming, retention, edge load and print errors before fitting glass.
- The solar lands clear the Bluetooth antenna strip by 0.60 mm. The edge device lands also clear the strip. Only the plastic IR lens extends into it from the rear optics. The LCD sits in front of the radio. Check every copper layer against the module guide and test through the complete case on a wrist.
- The 0.11 mm flex has a 0.90 mm straight lead and a 0.60 mm center radius. The connector slot and control bodies are approximations. Verify the 0.05 mm button cap gap, latch access, polarities, cable boots, optical cones, microphone loss and pressure equalization. Test insulating barriers and compliant glass retention before assembly.
- The rear placement blocks reserve space for major functions. Space for power passives is tight. The sounder, vented pressure sensor, thermistor connector and local capacitance need parts and layout. Validate NFC coupling and the optical stack. Neither the case nor USB-C opening has a water or sweat rating.

## Power and recovery

Use [USB-C as the primary input](power.md), BLE for uploads and a single 23 × 8 mm [solar strip](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) as a supplement. The 26.02 × 19.75 × 3.8 mm allowance comes from a [two-wire 150 mAh example](https://www.adafruit.com/product/1317). We still need an approved protected three-wire pack with a bonded thermistor. Include the wiring, protection, cell expansion, charging profile, current limits and temperature limits in qualification. No pack is approved for this study.

Supported peripherals must operate simultaneously without app-managed staggering throughout the supported battery range. [rail.py](rail.py) bounds charge deficits and source sag. It is an analytical screen with assumed response times. The modeled [sensor supply ramp](power.md#d2-flashlight-and-infrared) limits the estimated startup peak to 82 mA at 1 V/ms. Verify the ramp, voltage limits, pack response and cold starts in hardware. External power must permit recovery of a depleted device without relying on the installed application.

Reserve a guarded hardware reset on the left and three finger controls on the right. Double-press the upper right button (Key 1) within 400 ms to toggle the white LED in the default watch app. Keep reset independent of that gesture. Reset must reach protected recovery even if an app hangs. Require physical confirmation to wipe, revoke old credentials, generate a fresh secret and show its QR. Preserve a verified image during update. Try the update policy in the [virtual watch](https://bddap-bot.github.io/w1/virtual/). Physical controls, secret handling and fault recovery still need hardware validation.

## Reproduce and print

For a **solid four-color model** use the [print guide](print.md). To generate the entire D2 preview run `make preview`. The separate empty gauge below is for checking the back and tabs.

From a source checkout with the [build dependencies](../../RELEASING.md), run the following in the project root.

```sh
npm --prefix tools ci --no-audit --no-fund
python3 studies/W1D/fit.py
python3 studies/W1D/rail.py > dist/W1D/rail.txt
python3 studies/W1D/viewer.py
```

Open `dist/W1D/W1D-Fit-Lab.html` locally in a WebGL 2 browser. Hover over a part or tap it to see its name, purpose and nominal size. Use the part selector to find a component, hide the shell or pack to see inside, and drag to orbit. Double-press Key 1 to preview the flashlight. The preview demonstrates the gesture and position only.

`D2.step` contains the cased assembly and `D2-board.step` contains the uncased solids. These represent space reservations. The nominal size of a group spans all its pieces. Keep generated files out of version control.

Print an empty dummy at 100% in mm. Put `D2-gauge.stl` screen side down and bridge the shallow recesses or use removable support. The gauge marks the glass outline, active area, microphone opening, solar strip and three top windows. Print one `D2-back.stl` and two copies of `D2-tab.stl`. Use flexible filament for the tabs. Place the tab ends in the 2 mm deep pockets and tape the 1.1 mm back in place for a desk fit test. Measure thickness and reach. The back has no latch and the strap retention has no load rating. Keep live cells out of the gauge.
