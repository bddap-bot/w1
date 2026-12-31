# W1D display engineering notes

This study uses the Sharp LS013B7DH03. The primary reference is [Sharp LD-2023X05, 17 October 2023](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf). Sharp calls this a reference specification. Confirm the delivery specification for the actual lot.

## Glass, flex and seat

Table 3-1 (p. 13) gives a 26.60 × 30.30 mm module with 23.04 mm square active area. Turning it counterclockwise so the tail exits right gives **30.30 × 26.60 mm**. D2 aligns the upper glass edge with the 8 × 23 mm solar strip and leaves a [3.15 mm channel](README.md#front-layout) between them.

The earlier [LD-28410A, Fig. 14-1, p. 41](https://www1.futureelectronics.com/doc/SHARP/LS013B7DH03.pdf#page=43) puts the active center 17.23 ± 0.15 mm from the tail edge, hence 2.08 mm left of center after rotation. Its centered flex extends 13.63 ± 0.40 mm, narrowing from 9.47 mm to a 5.50 ± 0.05 mm tongue with 0.50 mm pitch and 0.30 ± 0.03 mm reinforced thickness. Contacts face rear before folding.

**Sharp terminal 1 mates to Hirose J1.10.** Reject any board or file set that puts SCLK at J1.1. A like-numbered connection puts SCLK and SI on the panel's two ground terminals.

1. Lay the unfolded panel display up with the tail down. [Sharp LCP-1112045 Fig. 4-1](https://cdn.sparkfun.com/assets/d/e/8/9/7/LS013B7DH03_datasheet.pdf#page=10) puts SCLK on the right. From the rear, [LD-28410A Fig. 8-1](https://www1.futureelectronics.com/doc/SHARP/LS013B7DH03.pdf#page=36) shows it on the left.
2. Rotate the display counterclockwise to put the tail on the right. SCLK is now toward twelve. The fold through the slot turns about the Y axis and preserves the order from twelve to six.
3. Look directly at the back of the watch with twelve still up. The socket mouth points left. Turn the [Hirose mounting pattern](electrical/board.md) clockwise by 90° from its mouth-down drawing. Contact 1 is then at six.

Read from twelve toward six. The terminal names follow LD-2023X05 Table 8-1-1. Check the lot drawing and prove continuity with a disconnected, numbered breakout before attaching any glass.

| Sharp terminal | Function | J1 contact | Board net |
| --- | --- | --- | --- |
| 1 | SCLK | 10 | LCD_SCLK |
| 2 | SI | 9 | LCD_SI |
| 3 | SCS | 8 | LCD_SCS |
| 4 | EXTCOMIN | 7 | LCD_VCOM |
| 5 | DISP | 6 | DISP |
| 6 | VDDA | 5 | V3 |
| 7 | VDD | 4 | V3 |
| 8 | EXTMODE | 3 | V3 |
| 9 | VSS | 2 | GND |
| 10 | VSSA | 1 | GND |

Follow §§8-1–8-2 (pp. 48–49). Bend toward the rear within 0.8–6.0 mm of the glass along the unfolded tail. Keep the inner radius above 0.45 mm, avoid glass contact and limit folding to three cycles. Confirm engagement and latch access. Sharp lists the dual-contact [Hirose FH34SRJ-10S-0.5SH](https://www.hirose.com/en/product/p/CL0580-1251-5-50) for a 0.30 mm flex. Reserve its 7.0 × 3.8 mm footprint and verify the actuator above the nominal 1.0 mm closed height. The Hirose drawing shows a 1.75 mm reference height with the actuator raised.

[Seat #21](https://github.com/bddap-bot/w1/issues/21). [LCP-1112045](https://cdn.sparkfun.com/assets/d/e/8/9/7/LS013B7DH03_datasheet.pdf) specified 0.741 ± 0.11 mm. LD-28410A gave 0.745 ± 0.10. The 2023 polarizer change brings nominal thickness to 0.725 mm. Measure printed stops and glass, select compliant edge pads and check both retention and compression at tolerance extremes.

## Rear cable clearance

**Fabrication hold.** Open [J1 on the rear of the PCB](https://bddap-bot.github.io/w1/board/#assembly/J1). Orange outlines identify the parts under the ribbon. The Fit Lab solids omit small devices, so a successful slot bend or enclosure check alone can miss a blocked cable.

[Sharp LD-28410A p. 41](https://www1.futureelectronics.com/doc/SHARP/LS013B7DH03.pdf#page=43) dimensions the end at 5.50 ± 0.05 wide for the last 4.5 mm. The wider neck is 9.47. Confirm the shoulder position, thickness and stiffener on a current sample. Until then the model reserves the full neck width from the reinforced end to the routed slot. The following flat gaps use the rear surface at Z = −0.80 and cable center at −1.30.

| Location | X span from the PCB datum (mm) | Nominal clearance to PCB (mm) |
| --- | ---: | ---: |
| Stiffener beyond J1 | +1.755 to +4.955 | 0.350 |
| Folded tail to slot | +4.955 to +9.850 | 0.445 |

The 0.30 tongue and 0.11 free cable leave too little height for the buffers. For example, U14 sits under the stiffener and its [DCK drawing](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf#page=17) allows 1.10 mm before accounting for solder. A narrower shoulder would not solve the collision at U14. Preserve latch access and avoid compressing the tail against the parts.

[board.py](electrical/board.py) extracts both regions from the CAD mesh in PCB coordinates. It extends the stiffener shadow to X = +6.255 mm for the [last insertion stroke](#last-130-mm-of-insertion). Dashed regions can overlap because each includes the full stroke. The check covers [moving bodies](electrical/board.md#assembly-spacing) and fixed lands except the mating connector itself. It checks front parts against the sliding glass, front cable and microphone gasket as well. In the electrical archive see `layout.json` → `assembly_spacing.lcd_path` for projected overlap areas in mm². Any projected intersection blocks clearance even if installed height is unknown. This screen does not qualify actual tolerances, latch sweep, bend fatigue or assembly access. Relocate the affected circuits or redesign the connector stack, then repeat the bend, alignment and complete routed-board checks. After `make d2`, run `python3 studies/W1D/electrical/board.py --require-flex-clear`. It exits unsuccessfully while any projected intersection remains. The engineering preview remains available for reviewing the conflict.

### Relocation study

The thirteen projected conflicts are U13–U15, C38–C41, R31–R35 and R37. Keep the existing connector and cable as the reference. A taller housing alone does not specify the mating height. Check the contact face, straight tongue, exposed length, overall bend and latch sweep before accepting any substitute.

One placement to route next uses the front strip between the solar panel and the right edge. Keep the front fixture seat, the copper exclusion over the NFC coil and the rear optics free. The starting coordinates below are in mm in the same front-view datum as the board. This is a geometric study only. The active copper still uses the obstructed positions.

| Face | Trial centers (X, Y) |
| --- | --- |
| Front | U13 (22.25, −1.00), C38 (22.25, 1.40), R31 (22.25, −3.50) |
| Front | U14 (22.25, 7.20), C39 (22.25, 4.70), R32 (22.90, 10.20), R37 (21.60, 10.20), R33 (22.90, 3.05), R34 (21.60, 3.05) |
| Rear | U15 (14.25, −8.925), C41 (17.23, −7.75), C40 (11.80, −9.72), R35 (10.99, −9.72) |

Mirror and rotate both DCK patterns onto the front. Transpose each rear land offset (dx, dy) to (dy, dx) and recheck numbering. Orient C38, R31, C39 and C41 with pad 2 to the right and the other passives with pad 2 up. The 2.65 mm molded width at U13 leaves 0.375 mm each side between X = 20.55 and 23.95, before tolerances. Check actual solar registration, board profile, polarity marks, clip access and switch returns. The rear group would use the spare capacitor area near J3. Check access, the pack support at X = 11.15, the fiducial and the IR3 path to U16. Require a new complete route, power analysis and mask and copper checks before adopting this arrangement.

## Cable length tolerance

Register the glass by its **tail edge** at X = +9.40 mm in the [board coordinates](assembly.md). This leaves 0.45 mm to the near wall of the slot. Keep J1, the adhesive strips and the PCB fixed. The glass has 1.46 mm nominal frame clearance, leaving about 0.51 mm under the [frame allowances](enclosure.md). The adhesive stays at least 1.15 mm inside the ends of the glass in X.

The [fold model](flex.py) keeps at least 0.90 mm straight to respect the 0.80 mm exclusion in [Sharp §8-2](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=49). It joins two arcs with a tangent that tilts inward on short samples. Both arcs turn the same way and sum to 180°. The nominal 0.60 mm centre radius leaves 0.545 mm inside on the assumed 0.11 mm flex.

| Tail (mm) | First flat (mm) | First turn | Last bend ends (mm from glass along flex) |
| --- | ---: | ---: | ---: |
| 13.23 | 0.900 | 94.6° | 3.437 |
| 13.63 | 1.075 | 90° | 3.610 |
| 14.03 | 1.275 | 90° | 3.810 |

CAD checks both length extremes against the installed solids. At nominal placement even the longest tail clears the PCB by 0.445 mm. A separate XZ check samples 81 lengths in 0.01 mm increments at all 16 combinations of exit X error, pad height ±0.10, seated tip X ±0.05 and board thickness ±0.10 mm. Move each long wall inward by 0.20 mm to cover a 0.20 mm width loss plus an assumed 0.10 mm slot centre shift in either direction. The socket follows the rear face. The calculation subtracts half the flex thickness and a further 0.00073 mm allowance for approximating arcs with chords.

| Actual exit X error | Samples | Minimum modeled margin |
| --- | ---: | ---: |
| ±0.10 mm | 1,296 | +0.264 mm |
| ±0.20 mm | 1,296 | +0.187 mm |

The [2.12 × 10.96 mm slot](electrical/board.md) extends to X = +11.97 mm toward the solar strip, leaving 0.58 mm nominally to the panel. Check the **outer edges of the tail** too. A third sweep at ±0.20 mm exit error assumes the following assembly envelope.

- The full neck is at most 9.57 mm wide. Its centre stays within 0.20 mm laterally of the slot centre. Include a further 0.05 mm for clearance when computing the occupied half-span of 5.035 mm.
- Use the [shortest assumed slot](electrical/board.md#fabrication-checks), 10.76 mm. The lateral allowance above is relative to the actual slot centre. At ±5.38 mm ends and R0.60 mm corners, the circular corner intrudes another 0.05688 mm in X. Allow another 0.09 mm of X displacement at either edge for skew relative to the computed fold.
- With both long walls inset by those two amounts in addition to their 0.20 mm allowance, the least XZ clearance is 0.0674 mm. Any closer point outside the checked Y band would have to be at least 0.05 mm away laterally. This gives a **0.05 mm clearance screen** for the sampled shapes inside this envelope.

Measure the narrowest opening, tool radius, burrs, neck and both cable edges. Reject builds outside the qualified envelope. The model does not predict how a real flex twists to seat in the connector.

Treat ±0.10 mm as a proposed assembly target for the flex exit, including glass and bond variation. Measure it directly. Locating only the opposite glass edge adds outline error. These are illustrative extremes. Actual offset, skew, stiffener length, fold strain and springback remain unverified. Before committing to assembly, check full insertion, latch access and slot clearance on measured short and long samples without loading the glass bond. Never compensate for length with partial insertion.

### Last 1.30 mm of insertion

**Inert fit trial only.** Use [Hirose EDC-159714-50-08 sheet 1, detail Q](https://www.hirose.com/en/product/p/CL0580-1251-5-50/documents?path=%2Fapi%2Fv1%2Fproducts%2FCL0580-1251-5-50%2Fdocuments%2Fdrawing_2d%2Fcontent%3Flang%3DEN) for the 1.30 mm reference distance. Verify full travel and the raised actuator on samples. Resolve the [rear component interference](#rear-cable-clearance) first.

With the board bare and the tail already threaded, start the unbonded glass 1.30 mm toward nine o'clock and the reinforced tip at the socket mouth. As the tip travels toward nine, move the glass the same distance toward three. At each position the initial flat is longer by the remaining travel and the final flat is shorter by exactly that amount. The bend stays in the same place relative to the board, even on the short tilted profile. The material moves through the bend. With the glass held fixed the alternative two-arc profile on the longest sample intersects the inset slot wall.

The [slot check](flex.py) covers the union of these moving straight segments at the 1,296 sampled sizes and offsets with the rounded-end and skew allowances above. The bend ends by 5.335 mm along the cable and at least 3.438 mm of straight free cable remains before the reinforcement. CAD also sweeps the glass and tongue against the major components. The starting position leaves 0.25 mm of glass beyond the board at nine and exposes 0.15 mm of the adhesive at three. Provide unobstructed travel and keep the adhesive covered while sliding. Verify the liner thickness and removal path before use.

This calculation cannot qualify threading through the slot, contact wipe, latch or tool access, springback or cyclic strain. Test the move on a dimensional coupon before risking a panel. Check that the tip is fully seated and the glass rests at its datum without residual tension.

## Assembly materials

Exclude polychloroprene (CR, also sold as neoprene) in contact with or near the LCD module. [Sharp p. 8, item 1](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=10) flags a risk to the panel connection. Verify the composition of mounting pads, adhesive, gaskets and temporary packing before approving substitutes.

## Electrical checks

Check the logic levels at the flex with the actual return path included. [Sharp table 6-1-1, p. 19](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=21) puts stable SCLK, SI, SCS, DISP and EXTCOMIN highs within **100 mV below VDD** and lows within **100 mV above VSS**. EXTMODE must follow VDD in this design. Keep VDD at least as high as VDDA. Measure both supplies and the driver returns locally during simultaneous load changes and startup. Verify rise, fall, setup and hold separately. A shared net name cannot establish voltage at a remote pin. An isolated panel supply would need compatible output drivers during loss of MCU power as well as a [shutdown sequence](power.md#display-shutdown-reserve).

[Capacitors #1](https://github.com/bddap-bot/w1/issues/1). Earlier Fig. 9-1 recommended 100 nF each on DISP and VDDA. Follow the 2023 Fig. 10-1 (p. 50) for new stock. Start with 560 pF from DISP to VSS and separate 1 µF ceramics on VDDA and VDD at the connector. Scope both DISP edges against the 50 ns limit. Even 560 pF implies about 41 Ω maximum effective drive resistance before parasitics in a first-order 10–90% model.

[Firmware #14](https://github.com/bddap-bot/w1/issues/14). With EXTMODE high, generate 64 Hz EXTCOMIN independently of app execution. This lies within both old 54–65 Hz and current 54–80 Hz limits. Verify initialization, sleep and recovery with a scope (§§6-2–6-3, pp. 20–25).

For static pages and QR enrollment, the [reference software](../../firmware/nrf/README.md#static-images) rewrites every line hourly in addition to continuous inversion. Confirm the panel revision's refresh and environmental limits. See [Sharp p. 8](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=10).

## Shutdown capture

**Surrogate first.** D2 still lacks [guaranteed shutdown reserve](power.md#display-shutdown-reserve). Do not connect powered glass. This offline check is for a single terminal clear on a representative load. Use separate runs for idle, in-flight, hung transfer and reset cases. Keep the full record of the power disturbance, last data transfer, rail currents, reset, RUN and inversion. Missing clear or early loss is a failed case. Never substitute a successful planned stop for an interruption.

For the [CSV checker](electrical/lcd_capture.py), export a synchronized raw window with the final clear alone, at least 6 µs before SCS rises, and at least 1 µs after both supplies have fallen below range. Mark the last sample known to precede **the start of power removal** at exactly zero. Establish this independently from the actual switch or source event. Do not use the later 2.7 V crossing. Use the earlier onset if either panel supply begins to collapse first. Preserve the sample intervals. Reject unresolvable or ambiguous events. Require at least 200 MS/s per channel, no smoothing or dropped samples, and known overload status on every channel. Use this header and set `clipped` to 0 only for samples clear of overload.

```csv
time_us,VDD_V,VDDA_V,SCS_V,SCLK_V,SI_V,DISP_V,EXTCOMIN_V,clipped
```

Measure after U2 and at the panel-side terminals, relative to local VSS. Establish VSS/VSSA agreement and the EXTMODE strap separately. Record bandwidth, load, deskew, temperature, raw trace identity and the basis for each positive bound. The scope limits are the intersection of all usable ranges. Supply calibrated per-channel error and unseen-peak bounds in mV. The time bound in ns applies to a whole interval including trigger location, skew and timebase error. Example invocation with variables for the actual lab values follows.

```sh
python3 studies/W1D/electrical/lcd_capture.py capture.csv \
  --rails-v "$LOW" "$HIGH" --error-mv "$ERROR" --unseen-mv "$UNSEEN" --time-ns "$INTERVAL"
```

The screen decodes 16 rising edges MSB first, checks the exact `20 00` clear, SCS setup, hold and idle, SI setup and hold, SCLK widths and frequency limit, inversion transitions during selection and the final EXTCOMIN high pulse if present. It bounds T7 by the longer of 2 µs and the longest observed period including uncertainty. T6 starts with the last proven low and ends before power removal. The controls must stay low through the recorded fall. The analyzer brackets each 2.7 V crossing between the last sample definitely in range and the first definitely below it. A return to an uncertain or powered level on **either** rail fails. The JSON includes both nominal sample brackets and `analog_lead_lower_us` after subtracting the interval uncertainty. A negative bound leaves the order unproven.

[Sharp pp. 18–20](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=22) allows the analog supply to fall first or both together. The crossing test is a conservative screen. Across the whole record, the checker compares the lower VDD endpoint of every sampling interval against the highest VDDA or control endpoint in any interval that could overlap after channel skew. It adds the voltage bounds on both channels. This catches a reversed rail or a control above VDD even when all five controls are below 100 mV. It cannot prove the order of unresolved simultaneous drops. Include the falling tail while the differences are resolvable. Keep the raw record through full discharge and qualify the tail separately, including leakage, backfeed and restart. See [Sharp pp. 23–25](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=25) and the [clear length caveat](../../firmware/nrf/README.md#planned-shutdown).

A nonzero exit means the trace cannot establish the sequence. The screen sums independent voltage errors, requires the entire stable-level band including both rail boundaries and bounds edges between guaranteed DC levels. It can reject an edge that meets the 10–90% limit or a shared-rail difference too small to resolve. Investigate with appropriate differential measurements. Do not shrink uncertainty to force a pass. A zero exit covers only the supplied window. It cannot establish continuous inversion, actual pixel clearing, power-failure detection, causality, unseen glitches outside the stated bounds or compliance across loads. Run `python3 studies/W1D/electrical/lcd_capture.py --self-test` for invented traces only.

[Availability #11](https://github.com/bddap-bot/w1/issues/11). [Sharp](https://sharpsecd.com/memory-in-pixel-lcds-product) lists the module. [Arrow](https://www.arrow.com/en/products/ls013b7dh03/sharp.html) says active while [Mouser](https://hu.mouser.com/en/ProductDetail/Sharp-Microelectronics/LS013B7DH03?qs=La0%252B8xZSm19d3Mbp4mkNrQ%3D%3D) says obsolete. Secure samples before committing to tooling.
