# D2 partial PCB layout

**Do not fabricate or power this board.** The KiCad 10 project places **106 of 150 schematic references** on the 43.90 × 29.40 mm board. The 44 missing references account for **133 of 446 connected schematic terminals**. They include the charger, regulator, USB-C port, battery connector, sounder and protection circuits.

[Explore the current board](https://bddap-bot.github.io/w1/board/#PHOTO) or open `Board.html` in the electrical release. Pick a net to distinguish the wired terminals from those still missing. The browser shows the routed tracks without the filled power planes. Use KiCad to inspect the refill.

Rebuild from the repository root with the CAD dependencies, a C++17 compiler named `c++`, and KiCad 10.

```sh
python3 studies/W1D/fit.py
python3 studies/W1D/electrical/check.py --kicad
python3 studies/W1D/electrical/board.py --kicad
```

Open `dist/W1D/electrical/W1D.kicad_pro`. **Refill zones with B** in the board editor before inspecting connectivity. The generated board stores zone boundaries. The optional check refills a temporary copy. See `layout.json` for placed parts and numbered lands, missing references and individual omitted terminals. Regenerating replaces the board. Preserve changes in [placement.py](placement.py), [drivers.py](drivers.py), [optics.py](optics.py), [traces.py](traces.py), [trial.cpp](trial.cpp), [markings.py](markings.py) and [board.py](board.py).

## Current result

KiCad 10.0.8 reread 340 identified pads including intentional opens. Their references, schematic paths and net assignments matched the design. The separate ERC check compared all 446 connected schematic terminals with the Python circuit. Agreement with a shared source can still preserve a wrong assignment.

The 106 placed references include 14 test contacts and 92 of the 136 physical components. There are **313 connected schematic terminals on the board**. After refilling both power planes, KiCad reported zero open connections among placed pads, zero DRC errors and zero warnings. The draft has 1063 trace segments and 228 through vias. The project includes the fiducials and acoustic bore. **Any new wiring or placement requires another DRC and a full schematic parity check.** Clearance to missing copper, solderability, optical performance and physical fit remain unverified.

Keep `fp-lib-table` and `W1D.pretty/` beside the board. [library.py](library.py) generates one project pattern per package from the same geometry as the board. Repeated instances must agree after removing their net assignments, side and placement. KiCad checks the resulting files against the placed parts. A missing or mismatched pattern fails verification. This catches library drift, while an error shared by both still requires independent drawing review.

The placement screen measures each copper pad rectangle against other packages on its side, future CAD bodies and the actual projected faces of the rear adhesive supports. It rejects nominal gaps below 0.12 mm and lists those under 0.20 mm in `layout.json`. This design threshold still needs tolerance, paste, adhesive and assembler review.

The [optical checks](optics.py) verify cathode direction and that copper fits within the CAD clearance envelopes. In front view D1, D2 and D3 all have their cathodes on the left. Their copper ends 1.300, 1.120 and 1.005 mm from the board edge respectively. The optical faces and lens overhang differ from these land dimensions. The D1 to U16 photodiode connection stays on the rear with no vias. The measured routing length in CAD is 2.749 mm. The 3.5 mm trace limit is a local layout goal. Check the actual length under `optical_lands` in `layout.json` and measure noise pickup in hardware.

The trial router uses a 0.10 mm grid with 0.15 mm tracks, 0.50 mm vias and 0.25 mm drills. The minimum copper gap is 0.125 mm, needed at U11's corner pads, and the nominal edge clearance rule is 0.40 mm. The project reserves In1 for GND. In2 carries V3 and some signals. The router connects both U1 supplies and their bypass pair on the rear first. It estimates V3 islands on the routing grid and bridges them before the independent KiCad refill. Check necks, return paths and isolated copper after every refill. The bounded path search fails the build if it cannot reach a placed pad. KiCad checks connectivity again after zone refill. It does not optimize EMC, length matching, sensitive analog nodes or power delivery. Expect rerouting around the missing power stages and switch nodes. Define the actual dielectric stack, via tenting, impedance targets and current-specific widths with the fabricator.

## Geometry and contact order

All dimensions are millimeters. Viewed through the display side, the board center is the origin and +Y points to twelve o'clock. KiCad receives `(100 + x, 100 − y)`. The generator measures closed boundaries in the CAD scene and restores the rounded profiles with exact arcs.

| Feature | Geometry |
| --- | --- |
| Board | 43.90 × 29.40 × 0.80, R1.70 corners |
| Flex opening | 1.78 × 10.92, R0.45 corners, centered at (+10.74, 0) |
| Acoustic inlet H1 | Ø0.60 unplated bore at (+11.15, +7.15). Keep this drill separate from the ground ring on M1 and register their centers. |
| Radio | No pads, vias, tracks or copper pours across the full width from Y = −14.70 to −10.90 on all four layers. Additional B.Cu exclusion from X = −12.25 to −10.65 and Y = −10.90 to −9.70. |
| Edge optics | D1, D2 and D3 use dedicated rear lands. The U16 centre paddle has a separate routing restriction. Confirm polarity looking at the actual underside of the assembled board. |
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
- **Y1** targets [Abracon ABS06-32.768KHZ-9-T](https://abracon.com/Resonators/ABS06.pdf#page=2). Confirm oscillator margin, parasitics and load values. The two crystal routes stay on B.Cu. **U2 and U13** use [TI DCK0005A](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf#page=36). Measure DISP edge times and VCOM in sleep, reset and recovery.
- **L1** follows the rotated [AANI-CH-0029 pattern, p. 3](https://www.farnell.com/datasheets/4127896.pdf#page=3). The 4.70 × 4.30 region beneath the coil excludes copper on F.Cu and both inner layers. Reserve B.Cu inside the coil’s 4.50 × 3.25 land envelope for its two connections. The adjacent reset pad remains outside this envelope. Confirm that the installed antenna, return path and component placement meet the supplier’s integration requirements. Route the pair together and tune the installed circuit before testing phone taps. The present paths test connectivity only.
- **M1** uses [Knowles Rev B, pp. 8–10](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf#page=9). Viewed through the LCD, pin 1 is at lower right. Pad 3 surrounds H1 with a 1.625 mm outside and 1.025 mm inside diameter. Four paste openings leave 0.20 mm webs. Check the 0.2125 mm nominal drill-to-copper margin against registration error and verify the complete acoustic path.
- **C37** uses a 1206 Class I [TDK candidate](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C3216C0G1H104J160AA). Confirm installed height and vibration pickup from nearby parts, particularly C28.
- **SW1–4** use [Panasonic EVQP7J01P](https://industry.panasonic.com/global/en/products/control/switch/light-touch/number/evqp7j01p), straight terminals without bosses. The [proposed lands](https://docs.rs-online.com/4f61/A700000008632895.pdf#page=2) are 1.05 × 1.40 on 1.45 × 3.60 pitch. The two pads of each contact are paired. Pads 1 and 1p carry the signal, 2 and 2p go to ground. Reset is rotated 180° from the three user switches. Check reel orientation, contact continuity, solder strength, debounce and finger reach on a sample. The stem projects only 0.02 beyond the bare board in the nominal model. Test access with a cable inserted and with the board at both limits of its case clearance.
- **PV1** follows the [solar assembly proposal](../assembly.md#solar-assembly). The footprint matches the CAD toe allowances with 0.60 clearance to the full-width antenna exclusion and 0.80 to the top edge. The positive land faces twelve and awaits U4. Confirm solder access and polarity on actual parts.
- **D1** uses [Vishay p. 4](https://www.vishay.com/docs/83493/vemd2023slx01.pdf#page=4), 0.90 × 1.20 on 3.30 pitch, centre 0.10 toward six from the body. **D2** uses [Vishay pp. 5–6](https://www.vishay.com/docs/84209/vsmy14940.pdf#page=5), 0.90 × 1.40 on 2.70 pitch. Check reel orientation, mask expansion and paste for both.
- **D3** uses [OSRAM pp. 14–15 and 17](https://look.ams-osram.com/m/5575751c89d9a86b/original/CUW-Y3SH-B2.pdf#page=14). The straight phosphor face points to twelve. L-shaped lands span 4.30 with a 2.30 inner gap. Separate paste polygons inset 0.05 give 4.20 and 2.40. Verify the inferred offset of 0.105 toward six and the actual lead shape.
- **U16** uses [Vishay p. 5](https://www.vishay.com/docs/82748/vsop383.pdf#page=5). Its reference pattern has eight perimeter lands with no centre land. Check paddle treatment with the assembler. Keep traces and vias away from the exposed centre.
- **U8 and U15** use [TI DBV0006A](https://www.ti.com/lit/ds/symlink/tps22918.pdf#page=28). **U14** uses [TI DCK0006A](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf#page=18). Check nominal package envelopes against maximum tolerances. Audit the actual switched supply paths, local bypass loops and return copper before signoff.
- **Q3–Q6** share [PMZB290UNE2](https://assets.nexperia.com/documents/data-sheet/PMZB290UNE2.pdf#page=2) and the [SOT883B pattern](https://assets.nexperia.com/documents/package-information/SOT883B.pdf#page=3). Gate, source and drain are 1, 2 and 3. Check the 0.10 mask dam and rectangular corner approximation. Paste is reduced independently on the drain and small pads.
- **U12** uses [Vishay figs. 8–9](https://www.vishay.com/docs/84968/veml3328.pdf#page=8), turned 90° counterclockwise on the front to put VDD near C36. Check pin 3's longer contact against the dimensioned 0.60 shoulder, the inferred 0.40 end extensions, paste and mask.
- **D4** uses [Kingbright V.7B, p. 1](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf). Pin 1 is common anode, 2 red, 3 blue, 4 green. Verify actual light output at the lowest rail voltage. Use the LCD for critical indications.
- **U7, U10 and U11** use candidate KiCad LGA-16 3 × 3, LGA-12 2 × 2 and ST HLGA-10 2 × 2 layouts respectively. Compare against the latest [LIS3DH](https://www.st.com/resource/en/datasheet/lis3dh.pdf), [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf) and [LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf) drawings and assembly guidance. The passive lands use nominal 0402 and 0603 package sizes. Verify actual part heights, voltage derating and stencil apertures.

The draft uses nominal fabrication rectangles. KiCad applies placement angles to the common passive and transistor patterns. Other footprints can include pre-oriented geometry. It has no qualified courtyards, reliable assembler rotations, 3D body libraries or production pick-and-place output. Passive positions are screened against the CAD reservations. The CAD render is still schematic in these areas. Keep the [physical and electrical review gates](../review.md) open.
