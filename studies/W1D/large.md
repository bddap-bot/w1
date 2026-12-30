# W1D with the 1.8-inch Sharp LS018B7DH02

The **50.6 × 33.4 mm** D3 case gives the watch 89% more active area and 4.25 times as many pixels as the [1.28-inch panel](display.md). It needs a second supply and different display firmware. Confirm the delivery specification, availability and a physical sample before fixing the design.

## Landscape geometry

[Sharp LD-2023X08, 31 October 2023](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS018B7DH02_31Oct23_Spec_LD-2023X08.pdf#page=1), Table 3-1, gives a 31.00 × 41.46 × 0.725 mm module. [D3](fit.py) rotates it counterclockwise with the flex exiting right. Its **303 × 230** monochrome pixels occupy **36.36 × 27.60 mm** at 0.120 mm pitch. The raised 8 mm solar strip overlaps the inactive right edge.

Using the rotated glass, the front limits are **58.46 × 37.00 mm**. Using active pixels, they are **53.36 × 33.60 mm**. The stricter check leaves 2.76 mm horizontally and just **0.20 mm vertically**. That entire height allowance disappears with 0.20 mm of print oversize. Measure the finished shell.

Use the earlier [LD-29604B, Fig. 14-1, p. 47](https://pages.azumotech.com/hubfs/Sharp%20Spec%20Sheets/1.8_Sharp-LCD-Specification-LS018B7DH02.pdf#page=49) provisionally for offsets and flex. Its 0.745 mm thickness predates the current specification.

| Front view, flex right | Nominal geometry in mm |
| --- | --- |
| Pixel center | 15.50 ± 0.15 from top, 21.78 ± 0.15 from right, hence 1.05 left of glass center |
| Inactive margins | 1.50 left, 3.60 right, 1.70 top and bottom |
| Centered flex | 13.63 ± 0.40 beyond right edge, 9.47 across at root |
| Reinforced tongue | 5.50 ± 0.05 wide, 0.30 ± 0.03 thick, stiffener 4.50 ± 0.50 long |
| Contacts | 0.50 pitch facing rear before folding, pin 1 projects toward 12 o’clock |

LD-2023X08 §§8-1–8-2 specify a rearward bend within 0.8–6.0 mm of the glass edge. Keep inner radius above 0.45 mm and limit folding to three cycles. Check the entire arc, insertion depth and latch access against the strap hardware. Sharp lists the dual-contact Hirose FH34SRJ-10S-0.5SH.

## Electrical changes

Pins 1–10 are SCLK, SI, SCS, EXTCOMIN, DISP, VDDA, VDD, EXTMODE, VSS and VSSA. Table 6-1-1 requires **4.8–5.5 V** at VDD and VDDA with VDD ≥ VDDA. Tie both together and strap EXTMODE to VDD. The five control inputs accept highs from 2.7 V to VDD and lows up to 0.15 V. Check actual 3 V GPIO levels, power sequencing and backfeed. Fig. 10-1 recommends 560 pF on DISP and separate 1 µF ceramics on VDDA and VDD. Verify 50 ns DISP edges.

Target **1 Hz EXTCOMIN** from independent hardware. The allowed range is 1–25.8 Hz, so 64 Hz exceeds the limit. Follow §§6-2–6-8 for initialization, shutdown and serial timing. Clock at up to 2 MHz. Each row has a 9-bit gate address, 230 pixels and 10 dummy bits. Verify the leading and trailing clocks on a logic analyzer.

Table 6-4-1 gives typical / maximum panel power at 25 °C and 5 V with 1 Hz inversion. Black hold consumes 15 / 210 µW. A full vertical-stripe refresh each second consumes 100 / 400 µW. Measure the real watch face and converter losses.

## Candidate 5 V supply

Evaluate a [TPS612993YBHR](https://www.ti.com/product/TPS61299/part-details/TPS612993YBHR) on the protected [storage node](power.md) with supervised enable. Start with 7.87 kΩ ±1% from VSEL to ground, 1 µH, 10 µF input and 10 µF effective output ([TI SLVSGS9G](https://www.ti.com/lit/ds/symlink/tps61299.pdf), §§6.3, 7.3 and 8.2.2). Verify assembly of its six-ball package.

## Combined battery stress

[rail.py](rail.py) models independent 3 V and 5 V converters sharing the pack. At the assumed 3.3745 V loaded boundary, 50% boost efficiency and 10 µA overhead, the panel adds about **134 µA** for black hold or **247 µA** for 1 Hz stripes using Sharp’s maximum test values. These are scenario averages. Short pulses need measurements.

The nominal 50 mA input limit applies after soft start reaches 1.8 V. TI §7.3.7 describes about 80 mA average and 350 mA inductor peaks earlier. Allowing 100 mA for boost startup alongside 127 mA on the 3 V rail gives **255 mA combined pack current** at the loaded boundary. At 1 Ω total pack and path resistance, the modeled minimum is **3.63 V open circuit**. A 3.60 V pack could trigger shutdown. Check the cell pulse rating, concurrent cold starts of both converters, input bypass and supervisor behavior. Scope both panel supply pins for correct sequencing and 4.8–5.5 V during operation.
