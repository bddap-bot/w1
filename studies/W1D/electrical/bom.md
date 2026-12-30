# D2 parts and placement review

**Engineering review only.** One D2 board has **138 component positions in 77 review groups**. The rear accounts for 134 positions. C36, D4, U12 and PV1 face the display. All have draft footprints. Manufacturer part numbers, substitutions and the assembly process still need approval. Never send these CSVs for procurement or pick-and-place.

Run `python3 studies/W1D/electrical/bom.py` after the [circuit and board checks](README.md), or use `make preview`. Read both reports from the same build under `dist/W1D/electrical/`.

| Report | How to read it |
| --- | --- |
| `BOM-review.csv` | Each row groups positions sharing a category, value or design ID, draft footprint and proposed criteria. The quantity includes untuned parts. A group can still need multiple order codes. |
| `placement-audit.csv` | Each row identifies one reference, its group, fitted side, footprint, nets and checks. A CAD reservation identifies a space allowance. Resolve the individual checks before consolidating a group. |

The [audit](bom.py) compares the circuit, `design.json`, `layout.json` and the emitted KiCad board. It checks the reference partition, values, paths, identified pad nets and selected manufacturer land patterns. TP1–14 explain the difference between 152 electrical references and 138 component positions. These contacts, fiducials and H1 (microphone drill) stay out of the BOM. Stencil openings and unnumbered mechanical anchors add no electrical terminals. Check [routing and assembly clearance](board.md) separately.

## General-purpose 0402 resistors

The two rear footprints below cover 41 positions. The [Panasonic land drawing, p. 1](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL17.pdf#page=1) gives an example for ERJ 1005 (0402) with a 0.50–0.60 mm gap, 1.40–1.60 mm outer span and 0.40–0.60 mm width. Each pattern uses the [ERJ2R maximum body](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=4) of 1.05 × 0.55 mm. Allow 0.40 mm for the part height before solder.

| Footprint | Positions | Land length × width, mm | Gap, mm | Outer span, mm |
| --- | --- | --- | --- | --- |
| `R_0402` | 40, including R11 | 0.50 × 0.55 | 0.52 | 1.52 |
| `R_0402_CC` | R10 beside J2 | 0.45 × 0.46 | 0.50 | 1.40 |

The router reserves a larger rectangle around each land. Its launch points at R10 sit 0.015 mm inward and 0.020 mm toward twelve o’clock relative to the pad centres. The maximum R10 body clears the USB-C body by 0.170 mm in the placement model. Confirm etch, mask and rounded corners with the assembler, particularly at the lower limits of the recommended range on R10. Check paste release and the [two-reflow limit](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL14.pdf).

The candidate codes apply only to these footprints and the listed values. R12, R13, R15 and R16 use ERA2A. R17 uses a 0603 high-power pattern. R18 and R19 have separate narrow lands. R21–25 use TNPW0402.

| Design value | Panasonic candidate |
| --- | --- |
| 100R | [ERJ2RKF1000X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1000X) |
| 169R | [ERJ2RKF1690X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1690X) |
| 680R | [ERJ2RKF6800X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF6800X) |
| 1k | [ERJ2RKF1001X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1001X) |
| 2k2 | [ERJ2RKF2201X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF2201X) |
| 5k1 | [ERJ2RKF5101X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF5101X) |
| 10k | [ERJ2RKF1002X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1002X) |
| 13k3 | [ERJ2RKF1332X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1332X) |
| 100k | [ERJ2RKF1003X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1003X) |
| 133k | [ERJ2RKF1333X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1333X) |
| 1M | [ERJ2RKF1004X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1004X) |

[Panasonic rates ERJ2RK](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=3) at ±1%, ±100 ppm/K and 100 mW at 70 °C. Derate above 70 °C. Check R38 and R39 in continuous operation and under faults. The [endurance limits on p. 4](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=4) leave R14's 2% total error budget unproven. Check ageing and temperature drift on R14 and R20 before accepting the current limit or regulated voltage.

## Lifecycle checks

Evidence reviewed 2026-12-30 for [issue 11](https://github.com/bddap-bot/w1/issues/11). Catalog status does not establish assembler stock or delivery.

- **Display.** [Sharp lists LS013B7DH03](https://sharpsecd.com/memory-in-pixel-lcds-product). The distributor records conflict. [DigiKey 425-2903-ND](https://www.digikey.com/en/products/detail/sharp-microelectronics/LS013B7DH03/5300387) lists Active and [Mouser 852-LS013B7DH03](https://www.mouser.in/en/ProductDetail/Sharp-Microelectronics/LS013B7DH03?qs=La0%252B8xZSm19d3Mbp4mkNrQ%3D%3D) lists Obsolete. Keep the exact unsuffixed part provisional. Confirm supply and the current delivery drawing with Sharp or a franchised distributor. Check the [actual glass, tail and latch](../display.md) before committing the board. No drop-in alternative has been qualified.
- **Barometer.** [ST lists LPS22HBTR](https://www.st.com/en/mems-and-sensors/lps22hb.html) as active and in volume production in the 2 × 2 × 0.8 mm HLGA-10L package. Confirm actual lots and assembly availability. Check any substitute against the land pattern, port, straps and driver.

## Ordering-code checks

The design IDs include package families. The following candidates clarify ambiguous suffixes and supplier notes. Confirm current drawings, availability, reel orientation and the assembler's library entry before freezing any selection.

| Position | Candidate and checks |
| --- | --- |
| J1 | [Hirose FH34SRJ-10S-0.5SH(50)](https://www.hirose.com/en/product/p/CL0580-1251-5-50). Check the [Sharp flex](../display.md), contact order, latch travel and stencil. |
| U2, U13, U14 | [SN74LVC1G17DCKR](https://www.ti.com/product/SN74LVC1G17/part-details/SN74LVC1G17DCKR) has five pins. U14 uses the six-pin [SN74AUP2G17DCKR](https://www.ti.com/product/SN74AUP2G17/part-details/SN74AUP2G17DCKR). Verify powered-off isolation and timing. |
| U8, U15 | [TPS22918DBVR](https://www.ti.com/ods/sysadd/pm/symlink/tps22918_pm.pdf#page=2), six-pin DBV. Check timing and quick discharge. |
| D3 | [CUW Y3SH.B2-GFJD-5J6T-Z242-Z](https://ams-osram.com/products/leds/white-leds/osram-micro-sideled-3806-cuw-y3sh-b2), ordering code Q65113A2530, is one bin to evaluate. Measure brightness at the much lower D2 current. |
| M1 | [Syntiant SPH0641LU4H-1](https://www.digikey.com/en/products/detail/syntiant/SPH0641LU4H-1/5332438) appears under Knowles in the [drawing](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf). Confirm the current bottom-port drawing, H1 alignment and cleaning constraints. |
| BZ1 | [PUI SMTB-0940-T-3V-R](https://puiaudio.com/file/specs-SMTB-0940-T-3V-R.pdf) needs external drive. Check MSL 4 handling, reflow profile and the top aperture facing the caseback. Verify sound with R45 installed. |

## Power and assembly gates

- **USB input.** Check [TPS259470ARPWR](https://www.ti.com/product/TPS25947/part-details/TPS259470ARPWR) at U3. C11 and C43 share [C1608X5R1C475K080AC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X5R1C475K080AC), 4.7 µF, 16 V. The larger AE variant exceeds the modeled body limit. Verify 1–10 µF total at J2 and over 1 µF effective directly at U3 OUT. Check the [ERA2A divider, current setting and C12 slew](../power.md#everyday-charging).
- **Charge branch.** Keep the latch-off suffix on [TPS2553DRVR-1](https://www.ti.com/product/TPS2553-1/part-details/TPS2553DRVR-1) at U17. Require 133 kΩ R14 within 2% including drift and at least 100 nF effective at C44. Qualify [CRCW06032R49FKEAHP](https://www.vishay.com/docs/20043/crcwhpe3.pdf), 2.49 Ω, against the [thermal and reverse-pulse cases](../power.md#charge-branch-protection). C13 uses [T527I476M010ATE200](https://search.kemet.com/download/specsheet/T527I476M010ATE200), 47 µF, 10 V polymer, positive pad 1 on VIN5. Verify at least 22 µF effective, polarity and leakage after unplugging.
- **Storage and regulation.** Review [10AEM13920J0001](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf) charging modes with the pack supplier. Check L2 and L3 for saturation, heating and startup. Verify the [C19–C21 candidates](../power.md#converter-capacitance) after DC bias, ageing and temperature. C20 and C21 together target 33 µF effective. Check the opposite extreme at startup. The [diagnostic divider](../power.md#switched-pack-measurement) requires 30 kΩ R23 and 2 kΩ R24, both 0.1% and 25 ppm/K.
- **Other passives.** Verify pulse and temperature derating, especially the 100 mW minimum R38 and R39. Check [C37](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C3216C0G1H104J160AA) height and microphone pickup. Use at least 16 V for C26 and C40. Y1 remains open pending crystal load, ESR and startup checks. The 13 pF C3 and C4 values are trials. Choose C5 and C6 after measuring the mounted NFC coil.
- **Solar.** Count PV1 once. Its lands omit paste. Qualify [factory attachment after ordinary SMT](../assembly.md#solar-assembly) before fitting glass, adhesive or pack. The separate operation needs supplier confirmation.

## Count separately

J3 covers only the top-entry [BM03B-SURS-TF(LF)(SN)](https://www.jst-mfg.com/product/pdf/eng/eSUH.pdf) header. Specify a protected three-wire LiPo with a bonded NTC and a factory-crimped SUHR-03V-S housing with three SSUH-003T-P0.15 contacts. Verify the [harness](../assembly.md#j3-and-the-pack-lead) before mating. Pin 1 is protected positive, 2 is NTC and 3 is protected negative. Mechanical fit alone cannot confirm wiring.

Allow one LS013B7DH03 LCD with integral flex, two display pads, five insulating supports, insulation sheet and two pack adhesive strips. Budget the enclosure, front window, microphone gasket, caps, strap and retention hardware separately. Confirm the stackup and stencil, then independently review polarity, centroid and rotation against the assembler's preview. These reports provide no placement coordinates.
