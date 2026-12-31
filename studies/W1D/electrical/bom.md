# D2 parts and placement review

**Engineering review only.** One D2 board has **139 component positions in 77 review groups**. The rear accounts for 135 positions. C36, D4, U12 and PV1 face the display. All have draft footprints. Manufacturer part numbers, substitutions and the assembly process still need approval. Never send these CSVs for procurement or pick-and-place.

Run `python3 studies/W1D/electrical/bom.py` after the [circuit and board checks](README.md), or use `make preview`. Read both reports from the same build under `dist/W1D/electrical/`.

| Report | How to read it |
| --- | --- |
| `BOM-review.csv` | Each row groups positions sharing a category, value or design ID, draft footprint and proposed criteria. The quantity includes untuned parts. `Manufacturer` and `Manufacturer part number` give one candidate shared by the group. `Qualification status` is `unverified candidate` or `unresolved` with both fields blank. |
| `placement-audit.csv` | Each row identifies one reference, its group, fitted side, footprint, nets and checks. A CAD reservation identifies a space allowance. Resolve the individual checks before consolidating a group. |

The [audit](bom.py) compares the circuit, `design.json`, `layout.json` and the emitted KiCad board. It checks the reference partition, values, paths, identified pad nets and selected manufacturer land patterns. TP1–14 explain the difference between 153 electrical references and 139 component positions. These contacts, fiducials and H1 (microphone drill) stay out of the BOM. Stencil openings and unnumbered mechanical anchors add no electrical terminals. The audit reads both CSVs back. It checks that each reference maps to a single BOM group, matches the board side and footprint and retains its design value, net list and inspection notes. A fault test assigns C11 to C43’s group while leaving its copper unchanged. A design ID alone does not establish an order code. Check [routing and assembly clearance](board.md) separately.

The [passive audit](passives.py) independently checks all 94 assigned resistor and capacitor positions against the exported order codes. It decodes Panasonic resistance exponents and Vishay decimal markers, checks the fixed TE and KEMET orders and compares each ceramic code to its footprint, schematic pF value and stated dielectric, voltage and tolerance. See the [TDK numbering table](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/catalog/mlcc_commercial_general_en.pdf#page=4) and the [Murata model list](https://www.murata.com/-/media/webrenewal/tool/library/common-pdf/static-model/component-list-s-mlcc-2608.ashx?cvid=20261106010000000000&la=en-us#page=191). Tests try every other distinct passive reel at each position and inject changes to individual fields. Decoding does not validate stock, bias behavior or physical reel loading. Check the full label, supplier records and sample measurements before assembly.

## General-purpose 0402 resistors

The two rear footprints below cover 39 positions. The [Panasonic land drawing, p. 1](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL17.pdf#page=1) gives an example for ERJ 1005 (0402) with a 0.50–0.60 mm gap, 1.40–1.60 mm outer span and 0.40–0.60 mm width. Each pattern uses the [ERJ2R maximum body](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=4) of 1.05 × 0.55 mm. Allow 0.40 mm for the part height before solder.

| Footprint | Positions | Land length × width, mm | Gap, mm | Outer span, mm |
| --- | --- | --- | --- | --- |
| `R_0402` | 38, including R11 | 0.50 × 0.55 | 0.52 | 1.52 |
| `R_0402_CC` | R10 beside J2 | 0.45 × 0.46 | 0.50 | 1.40 |

The router reserves a larger rectangle around each land. Its launch points at R10 sit 0.015 mm inward and 0.020 mm toward twelve o’clock relative to the pad centres. The maximum R10 body clears the USB-C body by 0.170 mm in the placement model. Confirm etch, mask and rounded corners with the assembler, particularly at the lower limits of the recommended range on R10. Check paste release and the [two-reflow limit](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL14.pdf).

The candidate codes apply only to these footprints and the listed values. R12–R25 use the dedicated patterns below.

| Design value | Panasonic candidate |
| --- | --- |
| 100R | [ERJ2RKF1000X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1000X) |
| 169R | [ERJ2RKF1690X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1690X) |
| 680R | [ERJ2RKF6800X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF6800X) |
| 1k | [ERJ2RKF1001X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1001X) |
| 2k2 | [ERJ2RKF2201X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF2201X) |
| 5k1 | [ERJ2RKF5101X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF5101X) |
| 10k | [ERJ2RKF1002X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1002X) |
| 100k | [ERJ2RKF1003X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1003X) |
| 1M | [ERJ2RKF1004X](https://industrial.panasonic.com/ww/products/pt/general-purpose-chip-resistors/models/ERJ2RKF1004X) |

[Panasonic rates ERJ2RK](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=3) at ±1%, ±100 ppm/K and 100 mW at 70 °C. Derate above 70 °C. Check R38 and R39 in continuous operation and under faults. Include the [endurance limits on p. 4](https://industrial.panasonic.com/cdbs/www-data/pdf/RDA0000/AOA0000C304.pdf#page=4) when checking threshold or brightness drift.

## Power and measurement resistors

All dimensions are in mm. Length runs along the line between pads. The envelope includes the maximum body before solder. Check placement tolerance, rounded corners, paste and wetting with the assembler.

| Positions | Draft footprint | Max body L × W × H | Land length × width | Gap | Span |
| --- | --- | --- | --- | --- | --- |
| R12, R13, R15, R16 | `ERA2A` | 1.10 × 0.60 × 0.40 | 0.45 × 0.46 | 0.50 | 1.40 |
| R14 | `CPF0402` | 1.05 × 0.55 × 0.35 | 0.50 × 0.55 | 0.50 | 1.50 |
| R17 | `R_0603_HP` | 1.70 × 0.95 × 0.55 | 0.75 × 1.00 | 0.75 | 2.25 |
| R18, R19, R20 | `ERA2A_PMIC` | 1.10 × 0.60 × 0.40 | 0.50 × 0.52 | 0.52 | 1.52 |
| R21–R25 | `TNPW0402` | 1.05 × 0.55 × 0.40 | 0.55 × 0.60 | 0.40 | 1.50 |

The two ERA2A patterns fit the [Panasonic 1005 example](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL17.pdf#page=1). R14 uses the [TE CPF 0402 dimensions, p. 6](https://www.te.com/commerce/DocumentDelivery/DDEController?Action=srchrtrv&DocFormat=pdf&DocLang=English&DocNm=1773200&DocType=Data+Sheet&PartCntxt=1-2176280-2#page=6) including 0.60 ±0.20 width. Its routing targets sit 0.010 outward from the land centres. [Vishay 20043 p. 9](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=9) gives the HP pattern. [Vishay 28950 p. 1](https://www.vishay.com/docs/28950/recsoldpaddims-drabeyresfus.pdf#page=1) gives the IPC-7351 reflow example used for TNPW0402.

### Tolerance and endurance

- **USB divider and current limit.** R12 [ERA2AEB6811X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB6811X), R13 [ERA2AEB681X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB681X), R15 [ERA2AEB2211X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB2211X) and R16 [ERA2AEB6491X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB6491X) use ±0.1%, ±25 ppm/K parts. The [Panasonic table, pp. 2–3](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/AOA0000C307.pdf#page=2) uses a three-digit code for E24 values including 680 Ω. At 60 K the initial tolerance plus linear temperature allowance already consumes 0.25%. Solder heat and 1,000 h endurance at 85 °C each permit a separate 0.1% change. Check cold behavior, divider leakage and aged thresholds. The R16 ±2% window gives 6,360.2–6,619.8 Ω.
- **Current setting at U17.** [TE 1-2176280-2](https://www.te.com/en/product-1-2176280-2.html) is CPF0402B133KE1, 133 kΩ ±0.1%, ±25 ppm/K. [CPF p. 4](https://www.te.com/commerce/DocumentDelivery/DDEController?Action=srchrtrv&DocFormat=pdf&DocLang=English&DocNm=1773200&DocType=Data+Sheet&PartCntxt=1-2176280-2#page=4) permits 0.2% change after 1,000 h rated-voltage cycling at 70 °C, 0.3% in the loaded damp heat test and 0.1% after solder heat. Confirm the 2% total budget over actual board life.
- **Series resistor.** For [CRCW06034R30FKEAHP](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=7), 4.30 Ω ±1%, ±100 ppm/K, the 8,000 h endurance allowance at 70 °C is ±(4% R + 0.1 Ω), or ±0.272 Ω at nominal. Include the absolute term in [both RC and thermal checks](../power.md#charge-branch-protection). Confirm the HP suffix, 330 mW cooling conditions, pulse limits and fault temperatures on mounted parts.
- **PMIC and regulator.** R18 [ERA2AEB152X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB152X), R19 [ERA2AEB2262X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB2262X) and R20 [ERA2AEB1332X](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB1332X) share the same ERA2A grade. Retain the full allowances for the [charge current and NTC window](../power.md). Confirm the regulator decodes R20 correctly across leakage, capacitance, drift and startup.
- **Battery measurement.** [Vishay 28758 pp. 2–4 and 15](https://www.vishay.com/docs/28758/tnpw_e3.pdf#page=2) supports the BEED codes, ±0.1%, ±25 ppm/K on ED tape. Under general-mode conditions with film temperature at most 125 °C, the limits at rated dissipation are 0.05%, 0.10% and 0.30% change after 1,000, 8,000 and 225,000 h. Adding 0.30% to the initial and 60 K allowances gives a sensitivity case of ±0.55% per arm. At 4.20 V, opposite R23/R24 errors alone give 259.81–265.22 mV at BAT_DIV. Verify drift, ADC acquisition, leakage and unpowered behavior in the [complete circuit](../power.md#switched-pack-measurement).

### Dissipation screen

An illustrative 5.50 V across each individual setting or sense resistor at 98% of nominal gives an upper bound of 45.39 mW for the ERA2A group (R13), 0.233 mW for CPF0402 and 15.44 mW for TNPW0402 (R24), from V²/R. The respective ratings are 63 mW at 85 °C, 63 mW at 70 °C and 70 mW at 70 °C in general mode. Derate above those temperatures. The screen excludes R17 and does not authorize driving any IC pin at that voltage. Verify actual stresses, transients, self-heating and long-term drift. Separate endurance tests establish no combined service-life guarantee.

## Bypass and timing capacitors

The draft now assigns order codes to **137 of 139 positions**. C5 and C6 remain open pending mounted NFC measurements. They have physical pads but no selected value. None of the codes authorizes procurement.

| Positions | Part and evidence | Checks before use |
| --- | --- | --- |
| C1, C15, C25 | [Murata GRM188Z71A106KA73D](https://search.murata.co.jp/Ceramy/image/img/A01X/G101/ENG/GRM188Z71A106KA73-01A.pdf) 10 µF, 10 V | Measure effective V3 and [VINT](../power.md#solar-buffer-and-cold-start) bypass capacitance. Check the 1.00 mm maximum height against local clearances with solder. |
| C14, C28 | [Murata GRM188Z71C475KE21D](https://search.murata.co.jp/Ceramy/image/img/A01X/G101/JPN/GRM188Z71C475KE21-01.pdf) 4.7 µF, 16 V | Check [C14 and C45 solar buffer limits](../power.md#solar-buffer-and-cold-start). At C28 verify SENS rise, discharge and inrush including all parallel bypasses. Both GRM18 parts use Murata's X7R classification. |
| C2, C10, C23, C24, C31, C32, C34–C36, C38, C39 | [TDK C1005X7R1C104K050BC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1C104K050BC) 100 nF, 16 V | Same code as C18, with a different land. Verify front C36 spacing to the display and light sensor. |
| C7 | [Murata GRM1555C1H561JA01D](https://search.murata.co.jp/Ceramy/image/img/A01X/G101/ENG/GRM1555C1H561JA01-01A.pdf) 560 pF | Check [Sharp DISP timing](../display.md#electrical-checks). |
| C8, C9, C27, C41 | [TDK C1005X5R1V105K050BC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X5R1V105K050BC) 1 µF, 35 V | Check the full BC suffix. B identifies 2 mm tape pitch and C is a TDK internal code. Check the [bias curve](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1005x5r1v105k050bc.pdf) and X5R temperature ceiling. Verify LCD and switch bypasses under DC bias and ageing. |
| C26, C40 | [Murata GRM1555C1H222JA01D](https://datasheet.octopart.com/GRM1555C1H222JA01D-Murata-datasheet-138739521.pdf) 2.2 nF, 50 V, C0G | Scope both TPS22918 ramps over temperature and simultaneous load. |
| C33, C42 | [TDK C1005X7R1A224K050BB](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1A224K050BB) 220 nF, 10 V | Same code as C17 and C44. [ST p. 13](https://www.st.com/resource/en/datasheet/lis2mdl.pdf#page=13) recommends low ESR on C33. Check the 200 mΩ target and the pin 5–6 loop. |

For these positions the footprint audit checks maximum body rectangles, both lands, side, rotation and paste layers from KiCad. The GRM18 reflow row for ±0.2 mm parts in Murata table 2 permits a 0.7–0.9 mm gap, 0.7–0.8 mm length and 0.8–1.0 mm width. Use 0.80, 0.75 and 0.90 mm with a 1.80 × 1.00 mm body at C1, C15, C25 and C28. [C14](board.md) uses 0.70, 0.70 and 0.90 mm with the same maximum body. For the 1005 metric parts use 0.45, 0.45 and 0.55 mm with a 1.05 × 0.55 mm body. Include C5 and C6 in that latter geometry check and confirm it again after tuning. These checks do not account for pick error, solder lift or component skew.

## Lifecycle checks

Evidence reviewed 2026-12-30 for [issue 11](https://github.com/bddap-bot/w1/issues/11). Catalog status does not establish assembler stock or delivery.

- **Display.** [Sharp lists LS013B7DH03](https://sharpsecd.com/memory-in-pixel-lcds-product). The distributor records conflict. [DigiKey 425-2903-ND](https://www.digikey.com/en/products/detail/sharp-microelectronics/LS013B7DH03/5300387) lists Active and [Mouser 852-LS013B7DH03](https://www.mouser.in/en/ProductDetail/Sharp-Microelectronics/LS013B7DH03?qs=La0%252B8xZSm19d3Mbp4mkNrQ%3D%3D) lists Obsolete. Keep the exact unsuffixed part provisional. Confirm supply and the current delivery drawing with Sharp or a franchised distributor. Check the [actual glass, tail and latch](../display.md) before committing the board. No drop-in alternative has been qualified.
- **Barometer.** [ST lists LPS22HBTR](https://www.st.com/en/mems-and-sensors/lps22hb.html) as active and in volume production in the 2 × 2 × 0.8 mm HLGA-10L package. Confirm actual lots and assembly availability. Check any substitute against the land pattern, port, straps and driver.

## Watch crystal

Specify **NX1610SA, 32.768 kHz, STD-MUD-3** as a set. The [NDK data sheet, pp. 2–4](https://www.ndk.com/en/products/upload/lineup/pdf/NDKX01-00010_en.pdf#page=2) assigns 9 pF to this option. STD-MUD-1 and STD-MUD-2 have different loads. Confirm the reel code, supply and two-pass reflow profile before approval. The [assembly audit](bom.py) checks both copper lands, paste and mask layers and the maximum body on the emitted board.

| Check | NDK candidate | [Nordic LFXO specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html?contentId=nMcWjYNN6DO_ZYBp6LNyMg) |
| --- | --- | --- |
| Load | 9 pF target | 12.5 pF maximum |
| Series resistance | 90 kΩ maximum | 100 kΩ maximum |
| Shunt capacitance | 1.6 pF maximum in the [NDK catalog](https://www.ndk.com/images/products/catalog/c_NX1610SA_e.pdf) | 2 pF maximum |
| Drive | 0.1 µW typical, 0.5 µW maximum | 0.5 µW maximum |

**Still on hold.** The detailed NDK sheet omits shunt capacitance. Require confirmation against the supplied specification. Check drive at the crystal since there is no headroom between the published maxima. Trace lengths alone cannot establish oscillator margin.

With 13 pF on each side, 4 pF typical at each chip pin and **assumed** 1 pF per side for the module and board, the two equal legs in series give 9 pF. With ±5% capacitor tolerance alone this spans 8.675–9.325 pF. Actual module and board parasitics, coupling across XL1 and XL2 and unequal legs remain unknown. The crystal's internal shunt capacitance is a separate parameter. Tune C3 and C4 from [measurements](first-article.md#watch-clock) on the assembled board.

## Ordering-code checks

The design IDs include package families. The following candidates clarify ambiguous suffixes and supplier notes. Confirm current drawings, availability, reel orientation and the assembler's library entry before freezing any selection.

| Position | Candidate and checks |
| --- | --- |
| U1 | [Raytac revision L p. 22](https://www.raytac.com/document-detail/285/#page=22) lists MD-240A3-007 for the tray-packed MDBT50Q-1MV2 with chip antenna. [Raytac K p. 7](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=7) gives a maximum 10.70 × 15.70 × 2.25 mm. The [case](../enclosure.md) adds 0.10 mm for solder. Verify edge alignment, antenna clearance and insulation. |
| L1 | [Abracon AANI-CH-0029-T](https://abracon.com/datasheets/AANI-CH-0029.pdf) reel. Check the mounted resonance and the two-reflow limit. |
| SW1–SW4 | [Panasonic EVQP7J01P](https://industrial.panasonic.com/cdbs/www-data/pdf/ATK0000/ATK0000C378.pdf#page=2) straight terminals without bosses. Verify plunger reach over package and case tolerances. |
| PV1 | [ANYSOLAR tube listing](https://www.digikey.com/en/products/detail/anysolar-ltd/KXOB25-05X3F-TB/9990459) for KXOB25-05X3F-TB. Preserve the [separate attachment process](../assembly.md#solar-assembly) and verify positive end at twelve before joining. |
| Q1–Q6 | Use the Nexperia SOT883B ordering tables for [Q1](https://www.nexperia.com/chemical-content/PMZB220VPE.html) and [Q2–Q6](https://www.nexperia.com/chemical-content/PMZB290UNE2.html). Check [Q1 marking 1001 1101](https://assets.nexperia.com/documents/data-sheet/PMZB220VPE.pdf#page=2) and [Q2–6 marking 0101 0011](https://assets.nexperia.com/documents/data-sheet/PMZB290UNE2.pdf#page=2) using the manufacturer orientation drawings. Through the LCD, gate 1 is lower right for Q1, Q3 and Q4 and upper left for Q2, Q5 and Q6. |
| U7, U10 | ST lists [LIS3DHTR](https://www.st.com/en/mems-and-sensors/lis3dh.html) and [LIS2MDLTR](https://www.st.com/en/mems-and-sensors/lis2mdl.html). Check address straps, axis alignment and supply timing. |
| U12, D4 | Verify [VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf) aperture and [Kingbright APHF1608LSEEQBDZGKC](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf) orientation with one channel active at a time. Test light leakage. |
| U16, D1, D2 | [Vishay drawings and optical tests](../assembly.md#flashlight-and-two-way-infrared). Validate the small detector against actual range and noise requirements. |
| J1 | [Hirose FH34SRJ-10S-0.5SH(50)](https://www.hirose.com/en/product/p/CL0580-1251-5-50). Check the [Sharp flex](../display.md), contact order, latch travel and stencil. |
| U2, U13, U14 | [SN74LVC1G17DCKR](https://www.ti.com/product/SN74LVC1G17/part-details/SN74LVC1G17DCKR) has five pins. U14 uses the six-pin [SN74AUP2G17DCKR](https://www.ti.com/product/SN74AUP2G17/part-details/SN74AUP2G17DCKR). Verify powered-off isolation and timing. |
| U8, U15 | [TPS22918DBVR](https://www.ti.com/ods/sysadd/pm/symlink/tps22918_pm.pdf#page=2), six-pin DBV. Check [13MW mark and reel label](https://www.ti.com/lit/ds/symlink/tps22918.pdf#page=23). DBVT shares the marking but has a different reel quantity. Check timing and quick discharge. |
| D3 | [CUW Y3SH.B2-GFJD-5J6T-Z242-Z](https://ams-osram.com/products/leds/white-leds/osram-micro-sideled-3806-cuw-y3sh-b2), ordering code Q65113A2530, is one bin to evaluate. Measure brightness at the much lower D2 current. |
| M1 | [Syntiant SPH0641LU4H-1](https://www.digikey.com/en/products/detail/syntiant/SPH0641LU4H-1/5332438) appears under Knowles in the [drawing](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf). Confirm the current bottom-port drawing, H1 alignment and cleaning constraints. |
| BZ1 | [PUI SMTB-0940-T-3V-R](https://puiaudio.com/file/specs-SMTB-0940-T-3V-R.pdf) needs external drive. Check MSL 4 handling, reflow profile and the top aperture facing the caseback. Verify sound with R45 installed. |

## Power part identification

Before power, match the reel labels and feeder log to the BOM and both board photos. Verify orientation separately. These marks are a cross-check from TI’s package addenda. Allow for trace codes and recheck the applicable lot documentation. Hold any discrepancy for review.

| Reference | Order code | TI device mark | Inspection concern |
| --- | --- | --- | --- |
| U3 | [TPS259474LRPWR](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=68) | 2ACH | The automatic-retry A variant carries 2ADH. D2 expects latch-off. |
| U17 | [TPS2553DRVR-1](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=30) | CJZ | CHT identifies the constant-current version without the latch-off suffix. |
| U5 | [TPS3840PL33DBVR](https://www.ti.com/lit/ds/symlink/tps3840.pdf#page=35) | PL33 | Verify the threshold and output variant. |
| U6 | [TPS63900DSKR](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=33) | 639 | Verify the CFG resistors and SEL connection independently. |

The audit compares the exported U3, U4, U5, U6 and U17 codes directly to the schematic. It checks both latch-off variants and R14 separately, then decodes all seven Panasonic ERA2A order codes back to ohms without the candidate lookup. The audit also checks the exact six FET and two load-switch assignments. Tests change only the order codes, including swapping R16 and R20, exchanging P- and N-channel devices and changing the approved trial reel size. With SEL grounded, [TI table 7-3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=15) assigns **2.6 V** to 6.49 kΩ at CFG3. R20 must be **13.3 kΩ** for **3.0 V**. Confirm the actual rail during [staged acceptance](first-article.md#staged-checks). Software checks cannot identify an unmarked part loaded from the wrong reel.

## Power and assembly gates

- **USB input.** Check [TPS259474LRPWR](https://www.ti.com/product/TPS25947/part-details/TPS259474LRPWR) at U3. C11 on exposed VBUS uses [C1608X5R1C475K080AC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X5R1C475K080AC), 4.7 µF, 16 V. C43 on VSAFE uses [C1608X7R1A225K080AC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X7R1A225K080AC), 2.2 µF, 10 V. Use that same 2.2 µF reel on C45 at BUFSRC1. Keep both 2.2 µF positions separate from the 4.7 µF C11 reel despite identical copper. The larger AE variant exceeds the modeled body limit. Verify 1–10 µF total at J2 and over 1 µF effective directly at U3 OUT. Check the [ERA2A divider, current setting and C12 slew](../power.md#everyday-charging).
- **Charge branch.** Keep the latch-off suffix on [TPS2553DRVR-1](https://www.ti.com/product/TPS2553-1/part-details/TPS2553DRVR-1) at U17. Require 133 kΩ R14 within 2% including drift and at least 100 nF effective at C44. Qualify [CRCW06034R30FKEAHP](https://www.vishay.com/docs/20043/crcwhpe3.pdf), 4.30 Ω, against the [thermal and reverse-pulse cases](../power.md#charge-branch-protection). C13 uses [T520A476M010ATE045](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=23), 47 µF, 10 V polymer, positive pad 1 on VIN5. Confirm availability of the exact 45 mΩ variant. Verify at least 22 µF effective, polarity, impedance over frequency and leakage after unplugging.
- **Storage and regulation.** Use the same 0603 reel on C15 as C1. The [PMIC example](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=85) uses a 0402 capacitor that does not match these lands. Review [10AEM13920J0001](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf) charging modes with the pack supplier. Check L2 and L3 for saturation, heating and startup. Verify the [C19–C21 candidates](../power.md#converter-capacitance) after DC bias, ageing and temperature. C20 and C21 together target 33 µF effective. Check the opposite extreme at startup. The [diagnostic divider](../power.md#switched-pack-measurement) requires 30 kΩ R23 and 2 kΩ R24, both 0.1% and 25 ppm/K.
- **Other passives.** Verify pulse and temperature derating, especially the 100 mW minimum R38 and R39. Check [C37](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C3216C0G1H104J160AA) height and microphone pickup. Use at least 16 V for C26 and C40. Choose C5 and C6 after measuring the mounted NFC coil.
- **Solar.** Count PV1 once. Its lands omit paste. Qualify [factory attachment after ordinary SMT](../assembly.md#solar-assembly) before fitting glass, adhesive or pack. The separate operation needs supplier confirmation.

## Count separately

J3 covers only the top-entry [BM04B-SURS-TF(LF)(SN)](https://www.jst-mfg.com/product/pdf/eng/eSUH.pdf) header. Specify a protected four-wire LiPo with a bonded NTC and a factory-crimped SUHR-04V-S housing with four SSUH-003T-P0.15 contacts. Verify the [harness](../assembly.md#j3-and-the-pack-lead) before mating. Protected positive is pin 2, protected negative is pin 4. The NTC connects between pins 1 and 3, electrically isolated from both battery terminals until the plug meets the PCB. Reject a shared pack-side return.

Allow one LS013B7DH03 LCD with integral flex, two display pads, five insulating supports, insulation sheet and two pack adhesive strips. Budget the enclosure, front window, microphone gasket, caps, strap and retention hardware separately. Confirm the stackup and stencil, then independently review polarity, centroid and rotation against the assembler's preview. These reports provide no placement coordinates.
