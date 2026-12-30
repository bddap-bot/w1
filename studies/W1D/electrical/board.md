# D2 partial PCB layout

**Do not fabricate or power this board.** The KiCad 10 project places **55 of 149 schematic references** on the 43.90 × 29.40 mm board. The 94 missing references account for **263 of 440 connected schematic terminals**. They include the entire power chain, USB-C, battery, switches, sounder, microphone and remaining optics.

Rebuild from the repository root with the CAD dependencies, a C++17 compiler named `c++`, and KiCad 10.

```sh
python3 studies/W1D/fit.py
python3 studies/W1D/electrical/check.py --kicad
python3 studies/W1D/electrical/board.py --kicad
```

Open `dist/W1D/electrical/W1D.kicad_pro`. **Refill zones with B** in the board editor before inspecting connectivity. The generated board stores zone boundaries. The optional check refills a temporary copy. See `layout.json` for placed parts and numbered lands, missing references and individual omitted terminals. Regenerating replaces the board. Preserve changes in [placement.py](placement.py), [optics.py](optics.py), [traces.py](traces.py), [trial.cpp](trial.cpp), [markings.py](markings.py) and [board.py](board.py).

## Current result

KiCad 10.0.8 reread 200 numbered pads including intentional opens. Their references, schematic paths and net assignments matched the design. The separate ERC check compared all 440 connected schematic terminals with the Python circuit. Agreement with a shared source can still preserve a wrong assignment.

The 55 placed references include 14 test contacts and 41 of the 135 physical components. There are **177 connected schematic terminals on the board**. After refilling both power planes, KiCad reported zero open connections among the placed pads and 62 footprint library lookup warnings. The draft has 408 trace segments and 105 through vias. Every footprint is embedded, including the fiducials and acoustic bore. No other violations appeared in this partial board check. **Any new wiring or placement requires another DRC and a full schematic parity check.** Clearance to missing copper, solderability, optical performance and physical fit remain unverified.

The optical reservations have a second clearance check before KiCad runs. It treats the whole of each future land area as copper and measures the gap to rectangular bounds of placed rear pads, rear tracks and through vias. The current minima are 0.130 mm for the receiver near C5 and C6, 0.140 mm for the transmitter near C35 and 0.137 mm for the white LED near AUX3. Check `optical_reservations` in `layout.json` after any change. The 0.125 mm limit leaves little room for growth. A real footprint or a broader fabrication rule may force another move.

The trial router uses a 0.10 mm grid with 0.15 mm tracks, 0.50 mm vias and 0.25 mm drills. The minimum copper gap is 0.125 mm, needed at U11's corner pads, and the nominal edge clearance rule is 0.40 mm. The project reserves In1 for GND. In2 carries V3 and some signals. Check necks, return paths and isolated copper after every refill. The bounded path search fails the build if it cannot reach a placed pad. KiCad checks connectivity again after zone refill. It does not optimize EMC, length matching, sensitive analog nodes or power delivery. Expect rerouting around the missing power stages and switch nodes. Define the actual dielectric stack, via tenting, impedance targets and current-specific widths with the fabricator.

## Geometry and contact order

All dimensions are millimeters. Viewed through the display side, the board center is the origin and +Y points to twelve o'clock. KiCad receives `(100 + x, 100 − y)`. The generator measures closed boundaries in the CAD scene and restores the rounded profiles with exact arcs.

| Feature | Geometry |
| --- | --- |
| Board | 43.90 × 29.40 × 0.80, R1.70 corners |
| Flex opening | 1.78 × 10.92, R0.45 corners, centered at (+10.74, 0) |
| Acoustic inlet H1 | Ø0.60 unplated bore at (+11.15, +7.15). Integrate this drill into the final microphone footprint exactly once. |
| Radio | No pads, vias, tracks or copper pours across the full width from Y = −14.70 to −10.90 on all four layers. Additional B.Cu exclusion from X = −12.25 to −10.65 and Y = −10.90 to −9.70. |
| Edge optics | The rear copper and via exclusions for D1, D2 and D3 reserve room for the [optical land patterns](optics.py). These three parts lack electrical footprints. Remove each exclusion only as its checked lands are added. |
| TP1–14 | Locked rear contacts, 0.95 square R0.22 on 1.27 pitch. Rear mask openings with no paste. |
| Registration | Three Ø1 paste-free copper targets per side, Ø2 mask openings. [Coordinates](markings.py) are in the same front view. Check recognition before LCD adhesive, battery or case assembly. |

From the **front** left to right, TP1 and TP8 both start at X = −1.10.

| Row | Y | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TP1–7 | +11.88 | SWDCLK | SWDIO | GND | RESET | VTREF | GND | AUX1 |
| TP8–14 | +13.15 | AUX2 | AUX3 | AUX4 | AUX5 | AUX6 | GND | VMON |

Read the **rear silkscreen** directly with twelve o'clock up. The upper row reads **M G 6 5 4 3 2** and the lower reads **1 G V R G D C**. C is clock, D data, G ground, R reset, V VTREF and M VMON. Numerals identify AUX pins. The triangle beside the TP8 end points toward the clock row. The front is marked W1 D2. Verify fixture keying, ESD and polarity before probe contact. Never supply power through these pads.

## Footprint evidence and remaining risks

- **U1** uses 61 mirrored lands from [Raytac K, pp. 7–14](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=7), cross-checked against the KiCad Raytac_MDBT50Q pad coordinates. The module is rotated 180° with its antenna flush with the lower edge. Test RF performance with the LCD, final enclosure, cell and wrist present.
- **J1** follows [Hirose EDC-159714-50-08, sheets 1, 2 and 4](https://www.hirose.com/en/product/p/CL0580-1251-5-50/documents?path=%2Fapi%2Fv1%2Fproducts%2FCL0580-1251-5-50%2Fdocuments%2Fdrawing_2d%2Fcontent%3Flang%3DEN). The 0.30 × 0.80 signal lands have 0.25 × 0.65 stencil openings shifted 0.075 away from the cable entry. Two electrically isolated retention tabs use 0.40 × 0.80 lands. With the mouth facing +X, contact 1 projects toward six o'clock. Confirm the [Sharp tail drawing](https://www1.futureelectronics.com/doc/SHARP/LS013B7DH03.pdf#page=43), actual insertion, continuity, latch travel and current panel revision before accepting the orientation.
- **Y1** targets [Abracon ABS06-32.768KHZ-9-T](https://abracon.com/Resonators/ABS06.pdf#page=2). Confirm oscillator margin, parasitics and load values. The two crystal routes stay on B.Cu. **U2** uses [TI DCK0005A](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf#page=36). Measure DISP edge times and VCOM in sleep, reset and recovery.
- **L1** follows the rotated [AANI-CH-0029 pattern, p. 3](https://www.farnell.com/datasheets/4127896.pdf#page=3). Both inner pours omit a rectangle beneath the coil. Route the pair together and tune the installed circuit before testing phone taps. The present paths test connectivity only.
- **D4** uses [Kingbright V.7B, p. 1](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf). Pin 1 is common anode, 2 red, 3 blue, 4 green. Verify actual light output at the lowest rail voltage. Use the LCD for critical indications.
- **U7, U10 and U11** use candidate KiCad LGA-16 3 × 3, LGA-12 2 × 2 and ST HLGA-10 2 × 2 layouts respectively. Compare against the latest [LIS3DH](https://www.st.com/resource/en/datasheet/lis3dh.pdf), [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf) and [LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf) drawings and assembly guidance. The passive lands use nominal 0402 and 0603 package sizes. Verify actual part heights, voltage derating and stencil apertures.

The draft uses nominal fabrication rectangles and pre-oriented pad coordinates. It has no qualified courtyards, reliable assembler rotations, 3D body libraries or production pick-and-place output. Passive positions are screened against the CAD reservations. The CAD render is still schematic in these areas. Keep the [physical and electrical review gates](../review.md) open.
