# W1D · Rechargeable watch study

Start with **D2 Direct**. [The assembly study](assembly.md) puts the solar strip, light sensor, RGB LED and microphone inlet on the display face. The rear carries a soldered NFC coil. D2 is the only version designed to run with the complete enclosure removed. The other two remain size references with an earlier, case-dependent attachment concept.

**Unbuilt.** These are nominal mechanical layouts and power calculations. Rev D has no schematic, routed board, working firmware or verified cell. Rev C remains the last routed reference. Read the [independent review](review.md) before reusing any part of it. In particular, the coin cell cannot meet the simultaneous-load requirement.

## Front limits

Measure the full projected body including controls, frame, glass cover and built-in strap attachment. Exclude the detachable band and charging cable. The rule is height ≤ display height + 6 mm and width ≤ display width + mounted panel width + 9 mm. Use the visible pixels for the stricter test. The Sharp panels turn counterclockwise. D2 routes the flex through a slot beside the 8 mm solar strip.

| Layout | Display and active mm | Body W × H × D mm | Pixel-based limit W × H mm | Glass-based limit mm | Face used by pixels |
| --- | --- | --- | --- | --- | --- |
| D1 Compact | [128 × 128](display.md) · 23.04 square | 39.4 × 28.8 × 17.55 | 40.04 × 29.04 | 47.30 × 32.60 | 46.8% |
| D2 Direct | 128 × 128 · 23.04 square | 43.4 × 32.2 × 12.80 | **Fails** 40.04 × 29.04 | 47.30 × 32.60 | 38.0% |
| D3 Wide | [303 × 230](large.md) · 36.36 × 27.60 | 50.6 × 33.4 × 14.90 | 53.36 × 33.60 | 58.46 × 37.00 | 59.4% |

The D2 PCB measures 40.60 × 29.40 mm. The assembled board without the case is 41.92 × 29.40 × 9.35 mm including control stems, the USB-C receptacle, LCD, solar and nominal battery. The cased watch exceeds the pixel limits by 3.36 mm in width and 3.16 mm in height. Recessing the strap ends saves 2.65 mm in depth. D2 starts with double-sided assembly on a four-layer board. The layer count needs routing and cost checks. D1 and D3 use raised solar carriers to overlap the inactive edge of the glass.

A square [Kyocera 1.81″](https://display.kyocera.com/tn0181anvnann-gn00) is another candidate. Its [tentative drawing, p. 19](https://media.digikey.com/pdf/Data%20Sheets/Kyocera%20International/TN0181ANVNANN-xNx03_Spec.pdf#page=19) specifies a 2 mm minimum flex bend radius, a resin-coated no-bend region and 0.4 mm pitch. It needs a different fold, connector, 3.3 V supply and VCOM drive. The three Sharp layouts cannot establish its fit.

## What the model checks

[fit.py](fit.py) checks every pair of solid reservations, including removable strap and inserted plug, with bounding boxes and exact solid intersections for potential conflicts. It checks the projected limits, active rectangle, nominal 0.35 mm control stroke, sensor and sound paths, USB insertion, a 0.75 mm growth allowance behind the pouch and a rear 3.8 mm antenna strip. It exports STEP assemblies, printable size gauges, machine-readable reports and the meshes for the offline viewer. Colored markings and screen art are illustrative and excluded from interference checks.

- **Tolerances.** With a hypothetical 7.7 mm panel width and 0.20 mm added to each full outside dimension, D1 has 0.14 mm horizontal and 0.04 mm vertical margin. D3 has 2.26 mm and zero. The width variation is a sensitivity test. The tightest nominal glass-to-frame gap is just 0.134 mm for D1 and 0.20 mm for D3. Measure corner relief, shimming, glass retention, edge load and print errors before fitting glass. The raised panel can shade the LCD at an oblique angle.
- **Radio.** D1's raised solar assembly projects 1.65 mm into the antenna band. D2 and D3 clear that band by 0.40 mm in plan. All three still have the LCD in front of the radio. Check every copper layer against the module guide and test through the complete case on a wrist. These results cannot establish RF performance.
- **Assembly.** All flex curves assume a 0.11 mm section. D2 uses a 0.90 mm straight lead and a 0.60 mm center radius. D1 and D3 use 0.95 and 0.65 mm respectively. The connector slot and control bodies are approximations. The 0.05 mm nominal cap gap is too small to assume repeatable behavior without a trial. Check latch access, polarities, real cable boots, optical cones, microphone loss and pressure equalization. No seals, fasteners, springs, adhesives, wiring or PCB land patterns have been qualified. Use insulating barriers and compliant, non-clamping retention.
- **Board.** The rear placement blocks reserve space for major functions. D1 and D2 have especially little space for power passives. The sounder, vented pressure sensor, thermistor connector and local capacitance need parts and layout. Validate NFC coupling and the new optical stack. The front cover protects the display and flex from direct handling. Neither the case nor USB-C opening has a water or sweat rating.

## Power and recovery

Use [USB-C as the primary input](power.md), BLE for uploads and a single 23 × 8 mm [solar strip](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) as a supplement. The 26.02 × 19.75 × 3.8 mm allowance comes from a [two-wire 150 mAh example](https://www.adafruit.com/product/1317). We still need an approved protected three-wire pack with a bonded thermistor. Include the wiring, protection, cell expansion, charging profile, current limits and temperature limits in qualification. No pack is approved for this study.

Supported peripherals must operate simultaneously without app-managed staggering throughout the supported battery range. [rail.py](rail.py) bounds charge deficits and source sag. It is an analytical screen with assumed response times. In the D3 startup stress case at 1 Ω the predicted pack current reaches 255 mA and the required open-circuit voltage exceeds 3.63 V. Sequence the 5 V enable in hardware, validate both cold starts, specify the usable voltage range and interrupt unsafe operation independently of custom applications. See [the 5 V study](large.md). External power must permit recovery of a depleted device without relying on the installed application.

Reserve a guarded hardware reset on the left and three finger controls on the right. Reset must reach protected recovery even if an app hangs. Require physical confirmation to wipe, revoke old credentials, generate a fresh secret and show its QR. Preserve a verified image during update. These remain firmware requirements.

## Reproduce and print

From a source checkout with the [build dependencies](../../RELEASING.md), run the following in the project root.

```sh
npm --prefix tools ci --no-audit --no-fund
python3 studies/W1D/fit.py
python3 studies/W1D/rail.py > dist/W1D/rail.txt
python3 studies/W1D/viewer.py
```

Open `dist/W1D/W1D-Fit-Lab.html` locally in a WebGL 2 browser. D2 opens without the case. Choose a part to see its location, then toggle the case and pack or separate the layers. D2-board.step contains the individual uncased solids. The comparison uses a common scale. In the 3D view each layout is framed independently. The STEP files contain component envelopes. Generated work stays outside version control.

Print in mm at 100%. Use an empty dummy only. D1 has a single gauge with a 20 mm strap passage. Put the screen side down and bridge the shallow recesses or use removable support. D2 and D3 each use a gauge and separate 1.1 mm back. Print the flat T-shaped tab twice in flexible filament, place the ends in the 2 mm deep pockets and hold the back in place with tape for a desk fit test. Measure the actual dimensions, thickness and reach. The plugs and strap ends are clearance samples. The back has no latch and the strap retention has no load rating. Keep live cells out of all gauges.
