# W1D charging and supply study

Use a normal 5 V USB-C cable for everyday charging. A single photovoltaic strip can extend time between charges. BLE remains the firmware interface. These are component selections and hand calculations. The board, charging curve, runtime and thermal behavior are unverified.

## One charger for both inputs

The [e-peas AEM13920, v2.5](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf) combines a solar boost converter, a wired charger and thermistor monitoring in a 5 × 5 mm QFN40. A valid wired input automatically disables harvesting (§5.7). There is one storage node, STO. The protected pouch and a separate 3.0 V converter share that node. The [routed board study](electrical/board.md) includes the USB front end, charger, regulator, supervisor and pack connector.

| Function | Starting configuration |
| --- | --- |
| Solar | Connect one [ANYSOLAR KXOB25-05X3F](https://www.digikey.com/en/products/detail/anysolar-ltd/KXOB25-05X3F-TB/9990459) to SRC1. Set SRC1_MODE high and SRC1_CFG[4:0] to HLHLH for 80% of open-circuit voltage, 29 ms settling every 1.862 s. Start with 33 µH rated for at least 135 mA peak and [6.9 µF on BUFSRC1](#solar-buffer-and-cold-start). Verify settling in dim light. Ground SRC2 and BUFSRC2, leave SWBOOST2 open (§5.2, tables 10, 12–13). |
| Pouch | Target a keyed four-wire, 150 mAh, nominal 3.7 V pack rated for 4.2 V charging with independent cell protection and bonded thermistor. STO_CFG[2:0] = HLH selects nominal 3.00 V overdischarge, 3.30 V ready and 4.13 V overcharge. Start with 47 µF on STO and 10 µF on VINT (tables 10, 14). |
| Temperature | TH_REF through 22.6 kΩ R19 to TH_MON, then the pack’s isolated 10 kΩ NTC to ground. Use the [3950 K curve and narrower charge window](#pack-temperature-screening). Test actual trips and the nominal 7.45 s sampling interval (figure 12, tables 8, 15). |
| Hardware control | Leave high straps open per §6.1.1 and ground low straps. Ground SHIP_MODE, VDDIO, SDA, SCL and LOAD_CFG[2:0]. Leave IRQ, ST_STO, SWBUCK and LOAD open. The internal buck tops out at 2.5 V. Keep charger control inaccessible to application code. |

**Pack approval blocks fabrication.** The default wired mode applies constant current and tapers by pulsing near the upper threshold. Conventional constant-voltage operation requires volatile I²C setup (§§5.7, 6.8). Require written pack approval of both this profile and intermittent solar charging, including recovery current, maximum voltage with tolerances, temperature limits and long-term connection. If the cell requires a different profile, change the charger before layout freeze. Specify independent pack overvoltage, undervoltage, overcurrent, short-circuit and temperature protection for both charge and discharge. The PMIC's discharge temperature gate controls its own buck and cannot disconnect the external converter.

### Charger checks before connecting a pouch

- **Do not assume the nominal temperature window holds.** Verify the [thermistor curve, fault response and sleep behavior](#pack-temperature-screening) on a battery simulator. Do not assume a safety timer, a latched end of charge or an open-wire response.
- **Cold start depends on an external source.** From RESET, U4 charges VINT from the panel or 5V_IN, then samples the straps and STO. [Tables 7–9 and §5.9](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=28) give typical panel cold-start values of 275 mV and 1.5 µW and a typical 2.30 V VINT threshold. The external converter can start directly from a charged pack in the dark. Test that separately from charger startup. Verify recovery from a tripped protector and a simulated disconnected cell. Reject uncontrolled restart cycles when STO rises on the charger alone. No live cell until pack qualification, including its permitted deep-discharge recovery behavior.
- **Use effective component values.** [Tables 10 and 78](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=17) give example capacitor families and operating limits. Require 3.3–10 µF effective on C14 and C45 together and at least 5 µF each on C15 and C16 after DC bias, temperature, tolerance and ageing. Check C15 at cold start and C16 through the full charging range. Measure ripple at BUFSRC1 against the 10% target. Check both charge paths with simultaneous peripherals, including noise coupled into the crystal from VIN5 and IMAX.
- **Inductance is a hard limit.** Without I²C the boost timing is ×3. [Table 37](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=51) warns of permanent damage below 9.9 µH effective. The smaller [Taiyo Yuden LSQPB201616T330K](https://www.mouser.com/pdfDocs/LS_ferrite_all_e2.pdf#page=49) is a 33 µH ±10% candidate with 270 mA saturation and 240 mA temperature-rise ratings. Its 13 MHz minimum self-resonant frequency alone cannot qualify the required 10 MHz switching performance. Verify inductance at peak current and temperature, winding and core losses, EMI and interaction with L3 before accepting it.

### Solar buffer and cold start

Use **C14 = 4.7 µF** on PVBUF in parallel with **C45 = 2.2 µF**. C14 uses the same [Murata GRM188Z71C475KE21D](https://search.murata.co.jp/Ceramy/image/img/A01X/G101/JPN/GRM188Z71C475KE21-01.pdf) candidate as C28. C45 shares the [TDK C1608X7R1A225K080AC](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X7R1A225K080AC) candidate and lands with C43. Both codes are already used elsewhere. Verify assembly cost and reel identity. [Table 10 and notes 1, 5 and 6](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=17) specify both limits on **effective** source capacitance. The 22 µF example assumes about 5 µF under **5 V** bias. The [example part's graph](https://datasheet.octopart.com/GRM188R61A226ME15J-Murata-datasheet-138742833.pdf#page=2) instead suggests about 14 µF at 1.66 V and 12–13 µF at 2.07 V, both above the 10 µF maximum. These are approximate readings at 25 °C and 0.5 V RMS. Panel voltages are test points. Measure the actual BUFSRC1 waveform separately from SRC1.

The [circuit check](electrical/check.py) applies independent ±10% tolerance and ±15% temperature factors to both parts. This gives 5.28–8.73 µF before bias, excitation and ageing. To exceed 3.3 µF the pair needs **more than 62.52%** combined retention at that low corner. At 75% the result is 3.96 µF and at 60% it is 3.17 µF. C14 alone at 90% gives only 3.24 µF. Two 4.7 µF parts would reach 11.89 µF at the upper corner. The [DC and AC curves](https://media.ret.hu/datasheet/GRM188Z71C475KE21.pdf#page=3) and Murata temperature test at half rated voltage do not guarantee that margin. Qualification requires effective capacitance across operating conditions and assembled ripple measurements. Take no credit for the lower-limit exception without evidence.

For a sensitivity check only, use a single triangular current pulse from zero to 135 mA and back to zero. The peak is an illustrative stress at the minimum inductor rating. Actual peak and switching times are unknown. With 33 µH, fixed input and output voltages, ideal boost slopes and no panel replenishment, the charge in µC is `0.5 × 33 × 0.135² × (1/Vin + 1/(Vsto − Vin))`. Divide by 10% of Vin for the capacitance threshold.

| Vin → STO | Pulse charge | Capacitance for 10% ripple |
| --- | ---: | ---: |
| 1.66 → 3.00 V | 0.406 µC | 2.44 µF |
| 1.66 → 2.40 V | 0.588 µC | 3.54 µF |
| 0.80 → 3.00 V | 0.513 µC | 6.41 µF |

The latter two cases can fail even with 3.3 µF. The 0.8 V stress also exceeds the modeled 5.28 µF lower corner before bias. Scope peak current, bursts, recovery between pulses, ground bounce, MPPT pauses and cold start with a panel simulator. Require ripple below 10% across the supported range. If measured current or effective capacitance requires more margin, revisit the bank within the upper limit.

**C15 uses the same 0603 part as C1 and C25.** At 2.30 V the [Murata curve](https://datasheet.octopart.com/GRM188Z71A106KA73D-Murata-datasheet-140705911.pdf#page=3) suggests about 76% retention with 1 V AC at 25 °C. Applying ×0.90 initial tolerance, ×0.85 temperature and ×0.95 ageing gives **5.52 µF** against the 5 µF minimum. The separate AC amplitude curve at zero DC bias shows about 27% loss at small excitation. Adding a hypothetical ×0.73 factor gives **4.03 µF**. These two curves cannot establish the combined response. Measure C15 under actual VINT bias, ripple amplitude, temperature and ageing. Confirm startup with weak illumination and after partial discharge. A passing nominal rating alone is insufficient.

### Charger strap faults

Check the **assembled** QFN joints even if the USB clock face works. The [circuit audit](electrical/check.py) decodes 18 configuration leads in register order, including the skipped pins between the solar bits. CI injects every single ground-to-open or open-to-ground change. The [board check](electrical/bom.py) compares each actual land with the circuit. These checks cannot detect a real solder defect.

[e-peas tables 14–15](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=34) give these nominal storage profiles. The last column assumes the manufacturer's reference thermistor and divider. Use the [D2 temperature screen](#pack-temperature-screening) only for the intended profile.

| Assembly condition | STO[2:0] | Discharge / ready / upper, V | Reference charge range, °C |
| --- | --- | --- | --- |
| Intended | HLH | 3.00 / 3.30 / 4.13 | 0 to 45 |
| Pin 22 bridged to ground | HLL | 3.51 / 3.60 / 3.90 | 0 to 45 |
| Pin 23 open | HHH | 2.61 / 2.70 / 3.90 | −40 to 85 |
| Pin 24 bridged to ground | LLH | 3.00 / 3.21 / 3.90 | 0 to 45 |

A lower upper threshold can coexist with loss of the intended thermal protection. Require independent temperature protection in the pack. On an approved simulator measure the actual taper, cutoff and inhibition on both sources across several monitoring cycles. Verify that measured bands distinguish all three faults after uncertainty. Repeat after sleep, mechanical stress and thermal cycling. Quarantine ambiguous results. [§6.1.1 and table 8](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=31) describe periodic sampling, typically 1.86 s for the GPIO and 7.45 s for temperature.

An open on pin 27 selects ZMPP while pin 1 floats. Also inspect pin 30, which sets solar timing. A missing joint at 9, 10 or 11 can select 0.6, 0.9 or 1.5 V respectively on a buck with no fitted inductor. Verify cold startup separately since [§6.6.1](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=35) restricts LOAD configuration changes to RESET.

### Pack temperature screening

Require a **factory-fitted isolated thermistor with an approved resistance curve**. Target 10 kΩ at 25 °C and B25/50 of 3950 K. Use the min/max resistance data for [Analog Technologies ATH10KR55B3950K, pp. 3–5](https://www.analogtechnologies.com/document/ATH10KR55B3950K.pdf#page=3) as an electrical reference. Specify the curve at the plug, including the leads. A beta label alone does not define it. That reference has a glass bead and bare leads. Require pack-maker insulation, strain relief, thermal bonding, pressure relief, clearance for swelling and dimensional approval of the finished pack. Never press a hard bead into the pouch or crimp its bare wires into J3.

**Detect a wrong sensor before connection.** Check sensor assemblies at equilibrium with negligible self-heating, before bonding to a cell. Include test uncertainty in the limits. At 25 °C the target is 9.901–10.101 kΩ and at 10 °C it is 19.733–20.411 kΩ. A 10 kΩ, 3380 K part can pass the first test. Even with +1% on both R25 and beta its constant-beta model reaches only 18.525 kΩ at 10 °C. Require curve and lot traceability to the finished pack. The two checks catch this substitution without qualifying the full curve.

The [divider test](electrical/check.py) estimates the pin-configured HLH thresholds using [e-peas tables 10 and 15](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=34) and [§6.7](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=35). With their reference 3380 K curve and 22 kΩ, the 0 and 45 °C ratios correspond to 143.862 and 46.658 on the scale `256 × TH_MON / TH_REF`. These are estimates of GPIO-mode thresholds. D2 never commits I²C register defaults. A steeper sensor curve pulls both transitions inward. [R19 at 22.6 kΩ](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB2262X) balances the two margins near the ends.

| Sensor temperature | Modeled ratio × 256 with ±1% total R19 and sensor spread | Expected side of thresholds |
| --- | --- | --- |
| 1 °C | 146.728–150.697 | Cold |
| 5 °C | 133.977–137.717 | In range |
| 39 °C | 49.444–51.416 | In range |
| 44 °C | 41.813–43.688 | Hot |

All nine sampled points retain the expected classification with an additional ±2 counts of error. Only 0.786 count remains at the tightest point. At 22 kΩ the 44 °C case would already miss that error budget. This is a **sensitivity test**. U4 threshold error, hysteresis, leakage, thermal lag, bonding, sampling latency and behavior on a fault remain unknown. The narrower range can delay charging in cold air or direct sun. Verify charge availability at expected wrist temperatures.

**Check sleep explicitly.** [§5.7](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=26) lists valid temperature and START, SUPPLY or OVDIS for wired charging. [§5.9.6](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=30) also describes charging below the upper storage threshold during SLEEP, a state reachable on invalid temperature. Do not infer inhibition from the state name or from solar shutdown.

1. With a battery simulator, verify both trip directions using the complete sensor curve. Measure charge current into simulated storage, including brief pulses. Check dark USB attach from sleep, bright solar alone and transitions between them, including removal and rapid replug.
2. Start cold, hot, open and shorted. Inject each fault during charging and interrupt each lead separately. Include startup, depleted and near-full storage, sustained loads and the interval just after a temperature sample. Verify no unsafe charge before the first sample or during any fault. Bound remaining energy through shutdown and verify recovery.
3. Require independent pack-side charge and discharge temperature protection. Establish safe thresholds and response times with the pack maker, including cell-to-sensor lag through the nominal 7.45 s sampling interval. Keep real cells on hold until these safeguards and the charge profile are qualified.

### Battery contact sequencing

**Keep the temperature sensor electrically isolated from the cell and protection circuit inside the pack.** The [four-contact harness](assembly.md#j3-and-the-pack-lead) uses J3.2 and J3.4 for protected power and J3.1 and J3.3 for the thermistor. The returns meet on the PCB. Losing the power return now opens the battery circuit independently of the sensor, even if both thermistor contacts remain made.

The [contact check](electrical/check.py) enumerates every subset of the four contacts. Any make or break sequence, including contact bounce, visits only these static states. Numbers below identify the mated contacts. No timing, stray capacitance, leakage or charger behavior is implied.

| Complete paths | Mated contacts | Required simulator check |
| --- | --- | --- |
| Neither | None, 1, 2, 3, 4, 12, 14, 23, 34 | No unintended path or pin stress |
| Protected power only | 24, 124, 234 | Inhibit charge with either or both sensor leads open |
| Sensor only | 13, 123, 134 | A plausible temperature with the pack disconnected must be safe, including under USB and solar power |
| Both | 1234 | Verify trip limits, loaded voltage and protection |

With TH_REF driven and a nominal 10 kΩ thermistor, the ideal TH_MON tap is 10/32.6 of TH_REF. An open sensor leaves only R19 to TH_REF. Verify U4's actual response and sample timing. [Table 4](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=13) limits TH_MON and TH_REF to −0.30…2.75 V. No permissible injection current is assumed.

**Reject a pack-side ground tie.** With only 2 and 3 made, an incorrect tie references the thermistor to STO minus pack voltage. With empty STO and a 4.20 V pack, the ideal divider gives −2.912 to −2.068 V at TH_MON for a driven 0 to 2.75 V TH_REF, before any clamping. With just 1 and 2 made the same fault can route pack current through the sense return. Verify isolation off-board before connection. Never apply those modeled excursions to U4. Keep pack connection on hold until the harness, transients, temperature sensing and charge profile are qualified.

## Everyday charging

Use the [GCT USB4135-GF-A](https://gct.co/files/drawings/usb4135.pdf) with separate 5.1 kΩ sink resistors from CC1 and CC2 to ground. Join both VBUS contacts and both grounds respectively. Include port ESD protection. No data or higher-voltage negotiation is needed.

[Type-C R2.4 table 4-3](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf#page=153) limits receptacle VBUS-to-GND capacitance outside Attached.SNK to 10 µF. The [USB-IF inrush update](https://compliance.usb.org/index.asp?Format=Standard&UpdateFile=Electrical) removed the former 1 µF minimum. Retain 1 µF as a W1 bypass target for [TI §8.3.1](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=61). Put the larger reservoir behind a [TPS259474L](https://www.ti.com/lit/ds/symlink/tps25947.pdf) with reverse-current blocking, adjustable overvoltage shutdown and controlled slew. R16 at 6.49 kΩ ±2% including drift stays within TI's 549–6650 Ω setting range. [TI equation 5](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=30) gives about 514 mA nominal. Do not credit this as enforcement of the USB current budget. R18 limits PMIC charge current separately. TI's 425–575 mA range is specified at 6.65 kΩ. Do not apply it as guaranteed bounds here.

U3 is the [TPS259474LRPWR](https://www.ti.com/product/TPS25947/part-details/TPS259474LRPWR) circuit breaker. [TI §§6.5 and 7.3](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=27) cover three separate behaviors.

- Overvoltage shuts off the path. Crossing back below the release threshold reapplies the C12 ramp. Pins 3 and 4 are PG and PGTH, both open as in TI's test conditions. No circuit relies on PG.
- A sustained overload after startup trips the breaker. Leave ITIMER open for the shortest delay. Breaker and thermal latch-off require VIN to reach zero or EN to cross below shutdown. A dip below UVLO alone may leave the path off. Test the actual unplug interval with residual capacitance.
- Startup uses active limiting. A severe short can fast-trip, retry after about 30 µs and remain current limited until thermal shutdown. Measure this separately from a mild overload. The breaker delay and peak surge are unqualified.

The [input model](electrical/input_power.py) reads the resistor values from the circuit. U3 uses the [TI §8.2.2.2](https://www.ti.com/lit/ds/symlink/tps25947.pdf) ladder from VBUS through R12 (6.81 kΩ), R13 (680 Ω) and R15 (2.21 kΩ) to ground. The UV tap precedes R13 and the OV tap follows it. The ladder draws 515 µA at 5 V while plugged in. Sweep independent ±0.1% initial errors plus ±25 ppm/K over 60 K, ±0.1 µA pin leakages and §6.5 comparator extremes. A second sweep allows ±0.50% total resistance error to test sensitivity to assembly and ageing.

| U3 threshold | Rising (V) | Falling (V) | Rising with ±0.50% (V) |
| --- | --- | --- | --- |
| Undervoltage | 3.9555–4.1205 | 3.5976–3.7601 | 3.9417–4.1351 |
| Overvoltage | 5.1709–5.3901 | 4.7031–4.9187 | 5.1510–5.4110 |

With VBUS at 4.75–6.50 V the wider model puts OVLO at 1.074–1.493 V. Respect [TI §§6.1–6.3](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=8) including pin voltage, current and input slew limits. TI §6.3 note 2 recommends at least 350 kΩ for an EN pull-up above 5 V or with reverse exposure. R12 is the 6.81 kΩ upper leg of a loaded divider, and EN sees a fraction of the positive input. Review whether the guidance applies to this topology before qualification. Simply scaling the entire ladder raises its sensitivity to pin leakage. At U3 IN verify both the rising 100 V/µs and falling 10 V/µs absolute slew limits. Reverse-current blocking does not establish reversed-input protection. Use positive 5 V sources only.

| Check | Model | Acceptance test |
| --- | --- | --- |
| Input window | 4.75–5.15 V at J2 is a local test range. The lowest stressed OV threshold clears the upper end by only 1 mV. A [prior high source voltage](#usb-source-history) can keep charging off even after J2 returns to 5 V. | Sweep with a current-limited supply and battery simulator. Test sag, reconnect, rapid removal, hysteresis and reverse leakage. Verify interoperability separately. |
| Overvoltage | [**5.50 V absolute maximum at U4.15**](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=13). Only 89 mV remains above the highest stressed trip. Residual charge can push VIN5 over this limit [after cutoff](#input-transients). | Before using a cell, bound ringing and turn-off delay. Scope J2, U3 OUT, U4.15 and STO simultaneously through settling in both cable orientations. Revise protection if peak margin is inadequate. |
| Startup current | 3.9 nF at dVdT gives 0.513 V/ms nominal, about 9.75 ms to 5 V. The 2.2 µF C43 and 0.22 µF C44 demand 1.24 mA on this ramp at nameplate capacitance. Total capacitor current would be 25.3 mA if 47 µF C13 tracked it. U17 can start later and cause a larger pulse. | Include exposed C11, PMIC current, tolerance and the RC transient in a measured attach waveform. Verify the allowed source load during startup and faults. |
| PMIC input | [e-peas §6.8 and table 10](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=36) require at least 50 µs rise time and 22 µF effective. With R17 at its 3.942 Ω low extreme, RC is 86.72 µs. At 45 mA total VIN5 load, 4.658 Ω R17, 150 mΩ U17 and 50 mV other path loss, J2 must supply at least 4.6664 V to deliver 4.40 V. That leaves 84 mV at 4.75 V. The model runs out of margin at 62.40 mA. | During charging confirm 5V_IN ≥ 3.60 V and ≥ STO + 200 mV. Verify actual rise, current, switch loss, heating and pack limits. Measure U3 drop in low-current reverse-blocking regulation before accepting the 50 mV assumption. |

C13 uses the polarized [KEMET T520A476M010ATE045](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=23), 47 µF ±20% at 10 V. Applying an additional independent ±20% sensitivity for temperature and life gives 30.08–67.68 µF. These are trial scenarios. The [qualification tests](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=5) do not guarantee that range for this assembly. At 30.08 µF and low R17 the RC term is 118.58 µs. Even at the 22 µF effective floor an ideal 5.50 V step with no load and zero ESR reaches 5 V in 86.72 × ln(11) ≈ 208.0 µs. Scope the actual waveform including any immediate rise due to ESR. The [16 V ceramic candidate](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c3216x5r1c476m160ab_20190710.pdf) loses roughly 65% at 5 V on its typical curve, leaving only about 16 µF. Check actual polymer capacitance, reverse bias, ESR and leakage. The 45 mΩ rating at 100 kHz does not establish the series impedance during hot-plug. KEMET lists 47 µA after five minutes at 25 °C. Check whether any reverse path sustains that node from the cell when unplugged.

R12, R13, R15 and R16 use [Panasonic ERA2A](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/AOA0000C307.pdf#page=3) body limits of 1.10 × 0.60 × 0.40 mm and [recommended reflow lands](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL17.pdf#page=1) with a 0.50 mm gap, 1.40 mm total span and 0.46 mm width. Verify divider drift and leakage after assembly and ageing. [C12](https://datasheet.octopart.com/GRM1555C1H392JE01J-Murata-datasheet-138739584.pdf#page=1) is a 3.9 nF, ±5%, C0G timing capacitor.

[C11 on exposed VBUS](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1608x5r1c475k080ac.pdf) uses TDK C1608X5R1C475K080AC, 16 V, 4.7 µF X5R. Use the [maximum 1.70 × 0.90 × 0.90 mm body](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X5R1C475K080AC). The soft-termination AE part is too large for the selected clearances. At 5.15 V the graph suggests roughly one third retained, or 1.2 µF after separate ×0.9 tolerance and ×0.85 temperature factors. Verify at least 1 µF effective at U3 IN and the 10 µF limit on total exposed capacitance at J2 over life.

[C43 at U3 OUT](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1608x7r1a225k080ac.pdf) uses TDK C1608X7R1A225K080AC, 10 V, 2.2 µF X7R. Its [reflow lands](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X7R1A225K080AC) and maximum body match C11. At 6.5 V, approximate retained fractions from the graphs give 2.2 × 0.66 × 0.90 × 0.85 = **1.11 µF** for C43. Moving the VBUS part here would give 4.7 × 0.25 × 0.90 × 0.85 = 0.90 µF. Require **above 1 µF** low ESR directly at U3 OUT. Verify local capacitance under bias, temperature and ageing and qualify the voltage rating including transients. The graph and independent multipliers cannot establish a guaranteed minimum.

#### USB source history

**A return to 5.00 V can leave the charger disconnected.** The [USB-IF VBUS ECN](https://compliance.usb.org/index.asp?UpdateFile=Electrical) allows up to 5.50 V. Source voltage and the voltage actually reaching J2 can differ. Check J2 at light load before the watch starts drawing charge current. The 4.75–5.15 V range above is a narrower project screen.

[TPS259474L §7.3.3](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=26) requires OVLO to fall below its lower threshold to restart. In the ±0.50% sweep the rising thresholds span 5.1510–5.4110 V and the falling thresholds span **4.6850–4.9377 V**. Starting at 5 V leaves the path available in all 128 cases. Increase J2 to the indicated peak, then descend through the columns. Each entry counts the cases still inhibited by OVLO.

| Settled peak at J2 | 5.00 V | 4.90 V | 4.75 V | 4.60 V |
| --- | ---: | ---: | ---: | ---: |
| 5.15 V | 0 | 0 | 0 | 0 |
| 5.20 V | 48 | 44 | 24 | 0 |
| 5.25 V | 64 | 52 | 24 | 0 |
| 5.40 V | 112 | 96 | 48 | 0 |
| 5.50 V | 128 | 104 | 48 | 0 |

The [calculation](electrical/input_power.py) keeps three resistor errors, two pin leakages and both OV comparator thresholds fixed through each history. This is a count of independent endpoint combinations. It gives no probability or time to trip. The 4.60 V column checks OV release above the highest UV threshold. It does not establish charging headroom. Returning to 5.00 V after that dip allows startup in the OV model. A breaker or thermal latch has a different reset requirement.

**Changing only R12, R13 and R15 cannot solve the input window.** Ignore leakage, allow continuously variable resistor values and let `s = (1 + d)/(1 − d)` for independent resistance errors ±d. For divider ratio `k = (R12 + R13)/R15`, the low and high trip extremes are `1.183 × (1 + k/s)` and `1.223 × (1 + k × s)`. At ±0.50% the best possible high trip while clearing 5.15 V is at least 5.4070 V. That leaves at most 4.1 mV improvement over the present design. Clearing 5.25 V already requires at least 5.5125 V in the opposite corner, beyond U4's absolute maximum. The same conflict exists at 5.50 V even with perfect resistors. A wider usable input range needs a different protection or regulation strategy.

Even with exact resistors, zero leakage and a 5.15 V minimum trip, the high trip is at least 5.32413 V. Start just below that high corner and repeat the [forced VSAFE calculation](#charge-remaining-after-overvoltage-cutoff) at 6.50 V for 3 µs with 3.942 Ω, 22 µF, 3.0613 µF bypass and zero ESR. VIN5 is 5.36411 V at cutoff but settles to **5.50287 V**. This is a counterexample within the model. The pulse and capacitances still require bounds.

Keep the release gate open. For approved bench studies use a protected surrogate at the output, independently confirm the U3 state, monitor the OV pin with known loading, and compare direct attach and recovery at equal final voltage. Preserve the entire source, connector and output history. Do not use the fault models as instructions to expose U4 or a cell to unqualified voltages.

#### Leakage at the overvoltage divider

With the wider resistor spread the weakest clean margin at 5.15 V is **1.036 mV at J2**. The [divider check](electrical/input_power.py) sweeps both pin leakages and solves for one additional DC path at OV. It then recomputes the tap voltage with the path resistance shifted by ±1% to check both sides.

| Additional path | First modeled crossing at any corner |
| --- | --- |
| Current injected at OV | +139 nA lowers the trip to 5.15 V |
| VBUS to OV | 28.54 MΩ also lowers it to 5.15 V |
| OV to ground | 236.13 kΩ raises the high trip to 5.45 V |

These are boundaries, rounded for review. Less resistance worsens each result. At a trip, the comparator fixes the OV voltage. Each additional ampere drawn from the tap raises the required VBUS by R12 + R13 in volts per ampere. With injection the shift reverses. Probe loading can hide a marginal cutoff or change its timing. Compare results with and without a probe on OV. Check leakage after cleaning, humidity and contamination exposure. Include UV leakage, simultaneous paths, ground offsets, tolerances and capacitive coupling in a separate qualification. A single-path bound cannot guarantee operation on an exposed board.

#### Charge branch protection

Use a [TPS2553DRVR-1](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf) on VSAFE between U3 and R17. EN follows VSAFE, FAULT is open drain and unused. Require the latch-off **-1** version. The switch adds current protection downstream of its output. Keep U3 for overvoltage and cable reverse blocking. Verify at least 0.1 µF effective at IN from [C44](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1A224K050BB) and measure VSAFE at both ends of its route.

| Screen | Result and required check |
| --- | --- |
| Current | R14 at 133 kΩ with ±2% total error gives about 172–236 mA by TI equations 1–3. At the high end, 4.30 Ω [CRCW06034R30FKEAHP](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=7) dissipates 260 mW, about 79% of the 70 °C rating. [Vishay PCN p. 3](https://www.tti.com/content/dam/ttiinc/products/PCN/Vishay/Vishay-PCN-DBR-00001-2025-REV-0.pdf#page=3) lists the exact code. Combine ±2% for tolerance and temperature with ±(4% + 0.10 Ω) from the 8,000 h endurance row at 70 °C for 3.942–4.658 Ω. Its 330 mW rating at 70 °C assumes adequate cooling. Verify mounted temperatures. A fault below the threshold can still dissipate roughly 1.06 W locally. A VSAFE short bypasses U17. |
| Startup | At 45 mA immediate load the modeled current-limit interval reaches 2.524 ms at 67.68 µF and **2.840 ms** at [76.14 µF](#startup). Measure actual attach, charger startup, marginal cables, rapid replug, cold start and retained charge. |
| Fault duration | [TI §§6.5 and 8.3](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=7) give 3–11 ms overcurrent deglitch before latch-off. At 236 mA over 11 ms the regulated interval draws about 14.06 mJ from VSAFE. R17 can dissipate up to 2.86 mJ of that total. A short directly at U17 OUT bypasses R17. The 2 µs response at 5 V is typical. Measure initial surge, thermal cycling and latch recovery after full and partial power cycles. |
| Reverse discharge | The 3–7 ms reverse turnoff timing at 5 V does not characterize a VSAFE collapse that also removes EN. Assume an immediate discharge path here. C13 at 5.411 V stores 0.991 mJ at 67.68 µF or 1.115 mJ at 76.14 µF. A VSAFE short could impose roughly 1.37 A and 7.43 W peak on low R17, [equivalent to rectangular pulses](https://www.vishay.com/docs/31049/carbcompcrossref.pdf#page=7) of 133 or 150 µs respectively, ignoring other losses. Check the actual peak, pulse train, average power and resistance drift against the Vishay curves on page 5. Measure unplugged leakage. |

### USB to solar handoff

[Table 7, note 4 and §5.7](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=14) define wired presence by voltage even when no current goes to the pack. Both solar boosters are disabled while 5V_IN meets both thresholds. C13 can keep that condition true after unplug. U17 has no quick output discharge and the polymer leakage spec supplies no guaranteed minimum discharge current.

At a constant net discharge of 10 µA, 76.14 µF starting at 5.411 V reaches 4.40 V after 7.70 s with STO at 4.20 V. At 3.40 V STO or lower, wired presence can persist down to 3.60 V, or **13.79 s** under the same assumptions. A drop in STO from 4.20 to 4.00 V with VIN5 still at 4.30 V would satisfy the presence conditions again without plugging in. These are threshold crossings using the 25 °C table. Verify actual hysteresis, latency and release over temperature. At zero net draw this model has no finite timeout. Test bright-panel handoff with full, low and temperature-inhibited simulated packs. Capture VIN5, STO, VINT and panel current through disconnect, latch and replug. Check for backfeed or persistent loss of harvesting before adding any bleed path.

### Input transients

[Sensitivity tests](electrical/input_power.py) reproduce adverse results in CI. **Input protection remains unqualified.**

#### Startup

Ramp VSAFE to 4.75 or 5.411 V at 0.18, 0.513 or 1 V/ms. Connect U17 at its high UVLO threshold of 2.45 V plus 0, 3 or 20 ms delay. The earliest case extrapolates below its 2.5 V recommended operating minimum. The longest delay forces a fully charged supply. Sweep path resistance, current limit, two C13 values per scenario and 0–200 mΩ ESR. Integrate in 2 µs steps with a constant sink from its first threshold crossing. Check the hard step against the exact constant-current solution down to 0.5 µs steps.

The first sweep uses the 22 µF PMIC floor and 67.68 µF high sensitivity. The second uses [KEMET’s humidity test, page 6](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=6). After 500 hours without load at 60 °C and 90% RH, the T520A criterion allows −5% to +35% change from initial capacitance. Footnote 1 excludes T520A from the alternate limits. Applying those factors directly to 47 µF ±20% gives **35.72–76.14 µF**. This separate qualification scenario does not predict capacitance in service.

| Total sink | Onset | 22 / 67.68 µF longest | Cases ≥ 3 ms | 35.72 / 76.14 µF longest | Cases ≥ 3 ms |
| --- | --- | --- | --- | --- | --- |
| 45 mA | 3.60 V | 2.022 ms | 0 | 2.274 ms | 0 |
| 45 mA | Immediate | 2.524 ms | 0 | **2.840 ms** | 0 |
| 55 mA | 3.60 V | 2.074 ms | 0 | 2.332 ms | 0 |
| 55 mA | Immediate | 2.740 ms | 0 | **3.084 ms** | **24** |
| 70 mA | 3.60 V | 2.170 ms | 0 | 2.440 ms | 0 |
| 70 mA | Immediate | 3.144 ms | 48 | 3.536 ms | 72 |

Each count covers 576 simulated cases. The 45 mA load is the [programmed-current sensitivity](#charge-rate-and-use-while-plugged-in). The two higher demands are stress tests. Reaching [TI’s minimum 3 ms deglitch interval](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=7) indicates a possible latch. The model continues current limiting for the full interval. At 171.93 mA current limit and low R17 the ideal step reaches 3 ms at **80.45 µF** with 45 mA immediate demand. Raising C13 from 67.68 to 76.14 µF lowers the immediate demand boundary from 65.15 to 51.80 mA. Verify actual current draw before and after the PMIC detects USB, including cold attach and warm replug. The model's 150 µs regression margin is a design target. Silicon timing and current still require qualification.

#### Cold-start charge budget

**A short extra load can use up the 160 µs margin.** [U4 starts its internal VINT supply](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=28) before reading its configuration and sensing STO. Wired power can feed that start. C15 is behind U4. Adding it directly in parallel with C13 or assuming the normal battery charge current flows throughout reset would misrepresent the circuit.

Keep the [recommended 10 µF nominal](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=17) for C15. Verify ≥5 µF effective, including at the typical 2.30 V startup threshold, and check leakage under weak illumination. If tolerance, temperature and ageing retain 90%, 85% and 95% respectively, bias and excitation together must retain at least 68.8%. These independent factors are a screen. Obtain combined limits or measurements on the actual parts.

Take the high-capacitance hard step above with zero ESR. The charge available for **extra** VIN5 draw before the first possible latch in a single continuous clamp is

`Qextra = (Ilimit − Iload) × (3 ms − ton) − C13 × (Vcut − Von)`

Here `ton = C13 × Von / Ilimit` and `Vcut = VSAFE − R17 × Ilimit`. This assumes no load before Von. At 76.14 µF, 5.411 V, 171.93 mA limit and 45 mA baseline, the budget is **20.39 µC** for immediate onset or **92.14 µC** at 3.60 V. This counts only the extra charge drawn during current limiting. A long pulse may continue after limiting ends.

Use 27.6 µC (12 µF × 2.30 V) and twice that as synthetic VIN5 pulses. The first preserves a +20% aggregate stress even with a ±10% initial tolerance. Neither is a prediction or bound on charge at VIN5. Compare 4 mA during the pulse followed by 45 mA with the deliberate stress of a full 45 mA throughout. The [model](electrical/input_power.py) checks 16 cases against a piecewise solution and brackets both charge boundaries to ±1%.

| Onset | Extra charge over 500 µs | 45 mA after pulse | 45 mA throughout |
| --- | --- | --- | --- |
| Immediate | 27.6 µC | 2.895 ms | **3.057 ms** |
| Immediate | 55.2 µC | **3.113 ms** | **3.274 ms** |
| 3.60 V | 27.6 µC | 2.330 ms | 2.492 ms |
| 3.60 V | 55.2 µC | 2.548 ms | 2.709 ms |

The 2 ms pulses also cross 3 ms for both immediate, concurrent cases. All eight 3.60 V cases stay below. Check cold starts and warm replugs with dark and lit PV1. Measure the current through R17 from the differential voltage and measured resistance, together with VIN5, VSAFE and STO. Correlate with VINT only if the probe loading has been qualified. Separate U4 input current from C13 charging current before comparing extra charge. Require margin on the actual uninterrupted current-limit interval, including timing uncertainty. Check for failed starts, stale latch state and repeated resets under the complete [power test](#tests-still-required).

#### Charge remaining after overvoltage cutoff
Start at either high trip and force VSAFE to 6 or 6.5 V for 1.2 or 3 µs before opening U3. [TI specifies 1.2 µs typical to the start of output decay](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=11). The actual time to isolation remains unknown. Assume no load, U17 held on with zero loss, no current limiting, R17 at 3.942 Ω and C13 ESR of 0, 45, 90 or 200 mΩ. These synthetic pulses impose a voltage downstream of U3. Cable, source, clamp, switch and parasitic behavior still need characterization. The 6.5 V case is already at the recommended maximum of U17 IN and EN. Do not use the simulated faults as bench stimuli.

When U3 opens, charge on C43 and C44 can still flow into C13. Let Cs represent their combined effective capacitance. The settled voltage is `(Cs × Vpulse + C13 × Vc) / (Cs + C13)`, where Vc excludes C13's ESR drop at cutoff. In this model VIN5 moves monotonically from its value at cutoff to that equilibrium. An independent 1 ns integration checks both rising and falling examples.

For a 5.411 to 6.5 V step lasting 1.2 µs with 45 mΩ ESR, changing only the bypass capacitance can change the result even with identical VIN5 at cutoff.

| C13 (µF) | Cs (µF) | At cutoff (V) | Settled (V) | Time from cutoff to 5.50 V |
| --- | --- | --- | --- | --- |
| 22 | 1.72 | 5.43793 | 5.50370 | 18.30 µs |
| 30.08 | 1.72 | 5.43402 | 5.48017 | Below limit |
| 30.08 | 2.40 | 5.43402 | 5.50152 | 33.61 µs |
| 47 | 1.72 | 5.43018 | 5.45616 | Below limit |

Sweep Cs at 1.10, 1.72, 2.42 and 3.0613 µF. These represent the bypass target boundary, an example biased value, the sum of the labels and that sum times 1.10 × 1.15. The 2.40 µF control in the table is separate. Of 384 cases, zero reach 5.50 V at cutoff, **71 reach it after cutoff**, and 313 stay below. Counts describe this sweep and give no failure probabilities. An extra 300 mΩ ESR case verifies detection of an early crossing. With the same 1.2 µs pulse and 30.08 µF C13 but zero ESR, equilibrium reaches 5.50 V at Cs = 2.3469 µF. At the 22 µF floor this falls to 1.6285 µF for 1.2 µs and 1.1431 µF for 3 µs.

A second model lets the bypass capacitance vary with voltage. Approximate retained fractions for [C43](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1608x7r1a225k080ac.pdf) and [C44](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1005x7r1a224k050bb.pdf) are 76.5% and 81% at 5 V, 66% and 71% at 6.5 V. Interpolate linearly and integrate the capacitance from the final voltage to 6.5 V. Equate that released charge to the charge gained by C13. The check brackets each result with constant capacitances at both ends of the voltage interval.

| C13 (µF) | Settled V at ×0.765 | Typical curve estimate (V) | Settled V at ×1.265 |
| --- | ---: | ---: | ---: |
| 22 | 5.486 | **5.503** | **5.521** |
| 30.08 | 5.466 | 5.479 | 5.494 |
| 47 | 5.447 | 5.456 | 5.465 |

The multipliers apply to both bypass capacitors. Assume the same 5.411 to 6.5 V forced step, 1.2 µs drive, 45 mΩ ESR, zero load and lossless switches. This deliberately severe example still violates the design target at nominal C13. The DC curves cannot establish actual high-frequency or large-signal response. Confirm charge, bias, switch timing and the complete transient before accepting either part.

**Shrinking C43 alone cannot provide a 50 mV reserve.** With 22 µF and the 1.2 µs pulse, the 5.45 V screen requires Cs below 0.5033 µF, incompatible with [more than 1 µF at U3 OUT](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=61) and ≥0.1 µF at U17 IN. Verify capacitance under bias and capture the complete voltage tail with margin.

#### Fault restart

**A short can disappear from view before the latch operates.** [U17 §§8.3, 9.1.1](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=14) only latches after the overcurrent deglitch interval and resets on a power cycle or enable toggle. [U3 table 7-3 and §8.3](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=60) distinguish undervoltage recovery from a latched breaker trip. The source should support more than the programmed U3 current limit to avoid fault droop.

**Routed order, weak source.** The [restart model](electrical/input_power.py) deliberately stresses the source with 5 V behind 6.5 Ω, 1 mA background, 10 µF at J2 and 3.0613 µF at VSAFE. Treat both switches as ideal until isolation. At 45 mA additional draw the connector still reaches 4.701 V, above the modeled 4.666 V charging minimum. Start unloaded at 4.9935 V and short U17 OUT in the model. Ignore the initial surge. At the 236.14 mA high limit the steady source voltage would be 3.459 V, below both 3.585–3.773 V falling UV corners. At 171.93 mA the corresponding 3.876 V stays above both. This is a source sensitivity, not a cable rating.

| At the higher U17 current | Low UV corner | High UV corner |
| --- | ---: | ---: |
| Source resistance at DC crossing | 5.9666 Ω | 5.1725 Ω |
| Time to UV threshold | 211.9 µs | 134.5 µs |
| Time from short to empty VSAFE in the model | 307.7 µs | 231.6 µs |
| J2 recovery to highest rising UV threshold after isolation | 34.7 µs | 29.9 µs |

The source time constant is 6.5 Ω × (10 + 3.0613) µF before isolation and 6.5 Ω × 10 µF afterwards. Assume 50 µs from UV crossing to isolation, then allow U17 the full remaining VSAFE charge at constant limit current all the way to zero. Even this extrapolation cannot sustain 3 ms. Actual turnoff, residual charge, early recovery and retries depend on the devices. Source recovery does not give the time to re-enable.

**Reversing the switches also has a failure mode.** Consider J2 → ADP7105 → U17 → U3 → 2.70 Ω → VIN5, returning the original divider to U3 IN. This restores independent steady-state overvoltage protection at U4, while moving cable exposure and early shorts ahead of both switches. It also removes the divider bleed from J2. The U17 limit is far below the 514 mA nominal U3 setting, in conflict with TI's source guidance.

On a shorted VIN5, assume U3 ramps at 0.244 V/ms with 8.2 nF per [equation 4](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=30). At 2.438 Ω the resistive current alone reaches the minimum U17 limit after 1.719 ms. For slope `s`, the input capacitor then supplies the growing deficit `s × elapsed / R17`. Even with 2.783 µF initially at 5 V the integrated deficit reaches the low UV corner after another **281 µs**, with only 200 mA demanded. This example ignores bias and output capacitance, assumes an ideal tracking ramp and uses no guaranteed UV response time. It cannot establish a latch or a retry rate. Do not credit the programmed slew on fast-trip or reverse recovery.

**Acceptance.** With a protected surrogate and approved fault setup, compare stiff and current-limited sources, both U17 current extremes and hot replug. Observe the source, both switches, EN and fault current synchronously. Retain long records beyond the first pulse and first thermal recovery. Bound repetitive energy, temperatures and restart behavior at persistent faults. A quiet gap alone cannot demonstrate latch-off. Reject uncontrolled cycling. No live cell or wearable tests at this stage.

#### Connector inrush

A switch can avoid latching and still disturb a USB port. [Type-C R2.4 §4.6.2.1](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf#page=226) applies the USB 2.0 inrush requirement to a power-sinking device taking up to 500 mA on default Rp. Use the [USB-IF procedure](https://compliance.usb.org/index.asp?Format=Standard&UpdateFile=Electrical) and official USBET results for qualification. Count charge **above** 100 mA by region. The largest region matters. Do not average over the entire attach.

The [branch calculation](electrical/input_power.py) closes U17 late onto an empty 76.14 µF C13 at 4.75 V with 3.942 Ω, minimum current limit 171.93 mA and zero ESR. Assume an ideal source and instantaneous current regulation. Until release, charge above 100 mA is the excess current times the clamp duration. Then the current approaches the load exponentially with time constant R17 × C13. Integrate to 100 mA and cross-check with 0.1 µs steps.

| Immediate VIN5 demand | U17 time in limit | Excess during clamp | Excess with tail |
| --- | ---: | ---: | ---: |
| 0 mA | 1.803 ms | 129.72 µC | **135.04 µC** |
| 45 mA | 2.443 ms | 175.71 µC | **183.49 µC** |

Both release before 3 ms. These are internal currents. Source resistance, C11, U3, C43, C44, load onset and contact bounce can change the waveform at J2. Verify total J2 current, source droop and all switch states together. Test both orientations and both power states of the watch, each with default, 1.5 A and 3 A Rp and in the unattached condition. Review VBUS discharge and reverse current separately on detach.

**Offline precheck.** Save raw current at J2 in amperes, positive into W1, with header `time_us,J2_A,clipped`. Mark an independently observed contact at zero and retain at least 100 µs of zero-current baseline and 100 ms after both contact and first event. Use ≥1 MS/s, no smoothing, 0 for known unclipped samples only and 1 for overload. Keep the final 100 µs below threshold. Preserve instrument settings, cable, orientation, source state, battery simulator state, temperature and synchronized voltage records. A current trace alone cannot prove that charging started.

Run [usb_inrush.py](electrical/usb_inrush.py) with measured scope rails and positive calibrated error and bandwidth allowances. The numbers below only illustrate the syntax.

```sh
python3 studies/W1D/electrical/usb_inrush.py attach.csv --rails-a -0.5 2 --error-ma 1 --unseen-ma 2
```

The check uses the larger endpoint per interval, then repeats with both allowances added. It merges regions until at least 100 µs continuously below threshold. It includes late events in the entire submitted record. Exit 0 requires strictly less than **40 µC** guarded per region, a W1 engineering target equivalent to charging 8 µF through 5 V. Exit 1 means insufficient margin. Exit 2 indicates unusable evidence, including a flat trace with no resolved current. Repeat quiet captures and investigate attach and probe operation. Test the unattached state separately for sourcing and leakage.

#### Regulator placement trial

**Unpopulated. Keep the fabrication hold.** Study J2 → U3 → U17 → [ADP7105ACPZ-5.0-R7](https://www.analog.com/media/en/technical-documentation/data-sheets/ADP7105.pdf#page=6) → R17 → U4. This puts the startup ramp **after** the last hard switch. Keep the latch-off U17 and R14 at 133 kΩ. At U3 try R12 = 7.68 kΩ with R13 and R15 unchanged. At ±0.50% the static model admits 5.50 V and releases at 5.00 V after an OV trip.

| Trial UV rise | Trial OV rise | Trial OV release |
| --- | --- | --- |
| 4.294–4.507 V | 5.612–5.897 V | 5.104–5.382 V |

| Candidate connection | Required review |
| --- | --- |
| ADP7105 3 × 3 mm CP-8-5. Pin 8 IN and 5 EN at U17 OUT. Pins 1 OUT and 2 SENSE together before R17. Pins 3, 6 and exposed pad to GND. Pin 7 PG open. Pin 4 SS to 10 nF to GND. | Add local 2.2 µF ceramics at IN and OUT. Verify each exceeds 0.7 µF effective and 1–200 mΩ ESR per [table 2](https://www.analog.com/media/en/technical-documentation/data-sheets/ADP7105.pdf#page=4). Check stability with remote C13 and at no load, sense continuity, thermal pad, ground return and NFC clearance. |
| R17 = 2.70 Ω, R18 = 2.21 kΩ. Nominal charge falls to 22.62 mA. Use 32 mA after the same tolerance and overhead assumptions. | With 175 mV LDO drop, 50 mV miscellaneous loss, 150 mΩ switch and 2.962 Ω R17, only **25.4 mV** remains at J2 = 4.75 V. The installed 45 mA, 4.30 Ω combination misses by 91.4 mV. The [175 mV value](https://www.analog.com/media/en/technical-documentation/data-sheets/ADP7105.pdf#page=3) is specified at 150 mA with VIN = 5 V. Accuracy across load and temperature starts at 6 V input. Neither guarantees performance here. |

Use a provisional 5.10 V output ceiling. [ADI p. 19](https://www.analog.com/media/en/technical-documentation/data-sheets/ADP7105.pdf#page=19) gives 12.2 ms nominal from 10 nF, 1.22 V and 1 µA. Placing the LDO **before** U17 still permits closure onto empty C13 at 2.45 V. Even with no load, the 5.10 V ramp produces 1.104 ms of modeled limiting and 79.39 µC excess before the tail. With the LDO **after** U17, the first connection instead puts up to 16.41 µC into its input capacitor in the 2.783 µF, 5.897 V example. Qualify additional inrush at U3 and the port. The events may overlap.

For the subsequent ideal ramp use 76.14 + 2.783 µF, 32 mA immediate demand and 4 mA additional upstream overhead. This requires more than 6.289 ms to stay below 100 mA. At 12.2 ms the result is 68.99 mA. At half that time it reaches 101.98 mA. Adding the 55.2 µC cold-start sensitivity over 500 µs raises the nominal case to 179.39 mA, enough to enter current limit. The unconstrained 39.70 µC excess during that burst leaves almost no room against the project target if another event overlaps. Test retained SS charge on quick replug, delayed turn-on and a broken or shorted SS capacitor.

**Upstream alternative.** A fixed 5 V [TPS7B84-Q1 in DRB](https://www.ti.com/lit/ds/symlink/tps7b84-q1.pdf#page=5) before the existing U3 would put the regulated DC maximum at 5.0375 V for 5.50 V input and 0.1–150 mA. That clears the 5.151 V trip, but even 5.00 V is above every modeled release threshold. An overshoot could still lock charging out. At the 4.75 V input corner the installed 45 mA path leaves only 83.6 mV for dropout under the assumptions above. TI specifies up to 43 mV at ≤1 mA and 175 mV at 105 mA, with no matching bound here. Its 180–260 mA current limit overlaps U17. Keep this option off the BOM pending transient, dropout and protection evidence.

**Single-fault veto.** A shorted pass device exposes U4 to a sustained input above 5.50 V before the new U3 trip point. Even a working LDO leaves U17 exposed to spikes. Repeat the synthetic 6.50 V, 3 µs forced output with 22 µF C13, zero ESR and low R17. Isolating the LDO input at cutoff leaves 2.783 µF and a 5.32482 V peak. Shorting the pass device and coupling all 8.6273 µF behind U3 gives **5.54907 V**. These examples assume the stated starting conditions and do not simulate the regulator control loop. Verify independent voltage protection, current and temperature under downstream shorts, replug, reverse blocking, sudden load removal, dropout recovery and SS discharge on a protected surrogate. Do not increase R12 on the routed board.

#### Input filter tradeoff

**Hold. No board or BOM change.** The [filter study](electrical/usb_filter.py) leaves the divider and TVS at J2. It puts a hypothetical resistance between J2 and C11 at U3 IN. Unlike the [forced downstream test](#charge-remaining-after-overvoltage-cutoff), the step is imposed at J2. Start just at the 5.411013 V trip corner, use 22 µF at C13, and sweep the same four bypass and four ESR values. Assume fixed capacitances and lossless switches. Before opening, C11 and the bypass share the fast node. At opening remove only C11 from that node. Solve both RC modes analytically and check the worst examples by integrating currents at 0.5 ns steps. Include subsequent charge sharing in every maximum.

For a 2.50 µF effective C11, compare the minimum added resistance that holds VIN5 to 5.45 V against the maximum allowed by DC charging. Use 45 mA VIN5 demand, an extra 1 mA through the input filter, 150 mΩ U17 and 50 mV other loss. At J2 = 4.75 V require VIN5 ≥ 4.40 V. The first column uses existing R17 values **with a hypothetical filter**. The other changes R17 to 2.70 Ω (2.438–2.962 Ω) and R14 to 124 kΩ. Treat the delays as assumptions. [TI §6.6](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=11) gives only typical time to the start of decay.

| Additional series resistance | R17 = 4.30 Ω | R17 = 2.70 Ω |
| --- | ---: | ---: |
| DC maximum | 1.818 Ω | 3.477 Ω |
| 6.5 V for 1.2 µs minimum | 0.642 Ω | 0.653 Ω |
| 6.5 V for 3 µs minimum | 1.672 Ω | 1.737 Ω |
| 6.5 V for 5 µs minimum | 2.903 Ω | 3.065 Ω |
| 8.6 V for 3 µs minimum | 5.417 Ω | 5.586 Ω |

The last row is deliberately outside the recommended OV pin range. [ESD441 §5.6](https://www.ti.com/lit/ds/symlink/esd441.pdf#page=6) gives 7.6 V typical for the proposed DPL and 8.6 V typical for DPY at 6 A on an 8/20 µs surge. Keep 8.6 V as an independent high stress case. Neither value gives a maximum clamp voltage. The rectangular step predicts neither the waveform nor switch operation. **Do not apply these steps to hardware.**

A [250 mA fuse](https://www.bourns.com/docs/product-datasheets/sf-0603fp-f.pdf#page=1) and [1.50 Ω CRCW0603-HP](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=1) illustrate the compromise. Use 1.095 Ω ±25% with a separate ±10% sensitivity, plus 1.31–1.69 Ω, giving 2.049–3.196 Ω. The fuse measurement covers only ≤25 mA at 25 °C. The [larger 0805 C11](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x7r1e475k125ae.pdf) would need new lands and clearance. Both 2.50 and 0.90 µF are sensitivity values only.

- With lower R17 the 6.5 V, 3 µs case peaks at 5.44474 V, or **5.45767 V** with 0.90 µF. At 5 µs even 2.50 µF reaches 5.46603 V. At 8.6 V for 3 µs the pin is only 5.43075 V at cutoff but later reaches **5.50978 V**.
- The lower R17 option leaves only 13 mV DC reserve. At 184.61 mA modeled minimum limit and 76.14 µF, the [ideal hard step](#startup) reaches 2.706 ms without extra cold-start load. The reverse peak could reach 2.22 A.
- A short at C11 bypasses both switches. At 490 mA a 1.69 Ω resistor dissipates **406 mW**, above 330 mW at 70 °C. The SF-0603FP025F-2 has no guaranteed clearing deadline at that current. Even 500 mA allows 5 s at 25 °C. A higher terminal-temperature rating requires thermal evidence. Evaluate current-limited sources, faults before the fuse, fuse heating, inrush, contact bounce and repeated pulses. Verify unpowered U3 pin currents if the ladder remains powered with the fuse open.

#### U17 with its output disconnected

Check the same hypothetical filter at U17 IN and EN. If U17 has already latched off, C13 stops absorbing charge from the fast node. The ideal open-switch voltage at cutoff is `source − (source − initial) × exp(−duration / (series × (C11 + bypass)))`. Compare it to the connected two-capacitor solution. The script cross-checks the connected state at 0.5 ns and the disconnected state at 1 ns.

| At 8.6 V for 3 µs, 2.049 Ω series | 0.90 µF C11 | 2.50 µF C11 |
| --- | ---: | ---: |
| U17 on, 4.30 Ω lower corner | 6.833 V | 6.384 V |
| U17 on, 2.70 Ω lower corner | 6.723 V | 6.337 V |
| U17 latched off, either path | **7.066 V** | 6.477 V |

The smaller C11 case exceeds the [TI operating limit](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=5) while connected and the absolute limit when disconnected. With 1.10 µF bypass and 0.90 µF C11 the off case needs 2.175 Ω to stay at 7 V, or 3.591 Ω at 6.50 V. The latter already exceeds both DC budgets. At 2.049125 Ω the same 6.50 V screen requires at least 2.405 µF effective C11 rounded up. That alone still fails to cover VIN5. Treat these as reasons to reject the example, subject to the [same waveform limitations](#input-filter-tradeoff). Review both switch states on a protected surrogate before considering hardware.

#### Interruption at each pin

A falling edge can also damage the branch. [TPS25947 §§6.1 and 8.3.1](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=60) describes negative spikes at OUT when current is interrupted. Its −0.80 V exception for pulses shorter than 1 µs applies only to U3. [TPS2553-1 §6.1](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf#page=5) limits U17 IN, EN and OUT to −0.30…7 V, with IN and EN operating up to 6.50 V. [AEM13920 table 4](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=13) gives −0.30…5.50 V at U4.15. The present layout has no local negative clamp on VSAFE. Review any proposed Schottky against actual pulse current, forward drop, leakage and loop inductance.

For each approved interruption test, inspect separate raw traces at U3.6, U17.6 and U17.4 on VSAFE, U17.1 on VLIM and U4.15 on VIN5. Reference each to local ground. Include unplug, load release and protection trips on dedicated samples. Retain the board and event identifiers, raw data, temperature, settings, bandwidth and probe details. Review both polarities and the full ring-down. Never infer a remote pin voltage from a shared net name.

For an existing record run `python3 studies/W1D/electrical/usb_capture.py capture.csv --pin U17.6 --rails-v "$LOW_V" "$HIGH_V" --error-mv "$ERROR_MV" --unseen-mv "$UNSEEN_MV"`. Use the exact header `time_us,U17.6_V,clipped`, substituting the selected pin. Mark the last driven sample at zero. Use at least 5 µs of stable data before the edge and 250 µs after it. A trace without a stable pre-event level and resolved fall needs separate review. Use the same calibration and sampling rules as for [cutoff](#review-a-usb-cutoff-capture), with uncertainty covering **both** extrema. Fast ringing can require much more than 100 MS/s.

The pin check subtracts both uncertainty terms from the minimum and adds both to the maximum. It flags bounds reaching −0.25 V or the upper screen of 6.50 V (5.45 V at U4.15). These screens only identify gross transient risks. Independently verify all operating ranges, input/output differential limits, U3 input slew, pulse duration, C13 polarity, and final settling. A falling-edge check cannot replace the light-load cutoff test or establish a safe reverse bias.

#### How much charge can reach VSAFE?

A separate check puts a bound on the rise for an arbitrary current waveform in this same two-capacitor model. Start both nodes at 5.411013 V. Integrate **positive current at U3 OUT**, including the first edge, cutoff tail and retries until the circuit returns to its initial state. Do not subtract reverse current or substitute the current at the USB connector. Use the calibrated upper error bound on charge. The nominal switch response time alone cannot bound that integral.

With fixed capacitors Cs and C13, series resistance R17 and C13 ESR, a unit charge impulse causes a divider step at VIN5 and then settles monotonically. The larger endpoint is the greatest possible rise per µC. By superposition, the total rise is at most `Q × max(1/(C13+Cs), ESR/((R17+ESR)×Cs))` with capacitors in µF. The check compares this against every voltage-pulse case and tests that an impulse reaches the bound.

| C13 ESR | Charge to reach 5.50 V (µC) | Charge for a 5.45 V screen (µC) |
| --- | ---: | ---: |
| 0 to 90 mΩ | 2.05560 | 0.90060 |
| 200 mΩ | 2.02721 | 0.88816 |

These rounded examples use 22 µF, 1.10 µF and 3.942 Ω. The 50 mV reserve is illustrative. Staying strictly below the unrounded charge limit bounds this model. A larger integral calls for waveform analysis. It does not prove damage. Validate actual starting voltages, bias-dependent capacitance, resistance, inductive spikes and feedthrough. Require a direct measurement at U4.15 including uncertainty regardless of the charge result.

**Release requires physical fault testing.** Use a protected bench fixture and a battery simulator. Include a sustained resistive short, a hard short at attach and during charging, and incomplete input power cycles. Record charger voltage, connector current, R17 voltage and local temperatures on the bare board and inside the enclosure. Check that reset, replug and the thermal response are safe before using a cell.

#### Review a USB cutoff capture

**Keep the board unpowered.** [usb_capture.py](electrical/usb_capture.py) reviews one previously acquired, lightly loaded event. An approved bench procedure and independent current instrumentation are still needed. Review the raw waveforms as well, including any excluded or failed captures. A source removal cannot demonstrate U3 isolation.

Export synchronized raw samples with exactly the header `time_us,VBUS_V,VSAFE_V,VIN5_V,clipped`. Measure VIN5 at U4.15 against local ground. Use 0 only for samples known clear of overload on all channels and 1 if clipped. Use the common usable range of the probes and scope. Preserve the original acquisition. Do not interpolate, smooth, or omit samples. Normalize the time origin at an existing sample and preserve the trigger and deskew evidence.

- For `--cutoff u3`, mark loss of drive from an independent observation such as the U3 output current. VBUS must remain above the worst-case trip and separate from the declining VSAFE.
- For `--cutoff source`, mark the last driven sample before generator removal. VBUS must drop below VSAFE or switch off within 1 µs and stay down.
- Supply positive bounds in mV for measurement error and unseen peaks. Include calibration, loading, offset, gain, timing skew, bandwidth and intersample excursions. Without defensible bounds the capture cannot establish margin.
- The selection rules require at least 100 MS/s, 5 µs of steady matched baseline, a resolved rise, VSAFE decay and 250 µs or more after cutoff with a settled final 50 µs. The first sample where VBUS and VSAFE both exceed their own baseline maxima by twice the measurement error defines the resolved input rise. VIN5 must stay within a 20 mV band until then and show a resolved increase above its entire pre-rise maximum. Check deskew and the raw timing manually. These criteria only select traces for this analysis. Longer records, greater bandwidth and a higher sample rate may be necessary. A loaded or ringing event outside these rules requires separate review.

Run from the repository root, substituting measured parameters.

```sh
python3 studies/W1D/electrical/usb_capture.py capture.csv --cutoff u3 \
  --rails-v "$LOW_V" "$HIGH_V" --error-mv "$ERROR_MV" --unseen-mv "$UNSEEN_MV"
```

The JSON report separates the peak through the marker, the later peak and the maximum over the whole record. It adds both allowances to each maximum. Exit 0 requires an upper bound strictly below the 5.45 V design target on this record. Exit 1 flags insufficient margin, including possible violations of the [5.50 V absolute maximum](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=13). Exit 2 rejects invalid or incomplete evidence. For a well-formed record with a usable marker that fails event selection, the report still shows the observed peaks and the rejection reason. Treat any high sample as a warning even on a rejected trace. None authorizes release.

Run `python3 studies/W1D/electrical/usb_capture.py --self-test` to exercise both trigger modes, missing samples, premature VIN5 changes, flat inputs, clipping, incomplete tails, exact threshold equality and independently sampled versions of the charge-sharing model. The first example above clears 5.45 V through cutoff even with 10 mV uncertainty and exceeds 5.50 V afterward. This is synthetic data.


### Charge rate and use while plugged in

- [R18 at 1.50 kΩ](https://industrial.panasonic.com/ww/products/pt/high-precision-chip-resistors/models/ERA2AEB152X) on 5V_IMAX programs [50 / 1500 A](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=36) or 33.33 mA nominal, about 0.22 C at 150 mAh. Require pack approval for this current and for the pulse taper. The 6.75 mA wired overdischarge value in table 7 is typical. Verify recovery from each source separately, especially solar with a depleted or protection-tripped pack.
- The 45 mA input test assumes +20% on programmed current, −0.5% on R18 (40.20 mA combined) and 4 mA other PMIC draw rounded up in total. [Section 9.17](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=66) shows variation. Measure limits across operating conditions before relying on these allowances.
- At constant 33.33 mA, replacing 150 mAh would take 4.50 hours. Recovery, taper and use while charging add time. The reduced charge ceiling and early cutoff also change usable capacity.
- At 5 V in and 3 V on STO, the linear path would dissipate about 67 mW at full current. The datasheet's 50 °C/W package figure suggests roughly 3.3 °C junction rise if all that loss were in the IC. Measure the cell, enclosure and skin-contact surface in the assembled watch, including bright sun. Package thermal resistance alone cannot establish safe touch temperatures.
- The load takes part of the available charge current. At 3.7 V and an assumed 90% conversion efficiency, 40 mA at 3 V draws about 36 mA from STO. The pack would discharge at roughly 2.7 mA even with full charging current. At the D2 allowance of 98 mA, STO supplies about 88 mA and the pack contributes about 55 mA while plugged in. The supply must support simultaneous loads without application scheduling. Test recovery with a depleted pack and a runaway app. A physical recovery request must be able to hold the app off while charging.

## Panel attachment

D2 reserves access to both ends of the solar cell so the assembler can complete normal SMT before fitting the panel. The [panel process and validation plan](assembly.md#solar-assembly) needs a separate quote. Test USB-C charging independently of available solar input.

### Display bias current

Keep LCD inputs low while the processor is held in reset. Once running, a 100 kΩ pull-down on the high DISP control costs 30 µA at 3 V. The same value on the 50% duty inversion signal averages another 15 µA, even if the face never changes. With a nominal 150 mAh × 3.7 V pack, 90% conversion and zero solar input, those two paths alone use the available energy in about **154 days**. This example omits every other load and all cell losses. See the generated `rail.txt` for the active component values.

Before increasing either resistance, bound high-temperature leakage for the pin, receiver, board and contamination, check the worst low threshold and verify discharge during reset. Confirm the enabled waveform with a scope. Also measure sleep current with each peripheral group unpowered, and check static current from the rest of the pull network.

### Switched pack measurement

Q1 is a P-channel high-side switch. Its source faces STO, so the body diode blocks the cell with the gate high. Q2 pulls the gate low when BAT_EN is driven high. R21 and R22 bias the circuit off on reset. Use pin 1 gate, 2 source and 3 drain per [PMZB220VPE](https://assets.nexperia.com/documents/data-sheet/PMZB220VPE.pdf) and [PMZB290UNE2](https://assets.nexperia.com/documents/data-sheet/PMZB290UNE2.pdf). The [SOT883B](https://assets.nexperia.com/documents/package-information/SOT883B.pdf#page=3) drawing supplies separate copper, mask and paste dimensions. Check body diode direction, both gate waveforms and hot leakage on assemblies. The 1 µA drain leakage figures apply to the manufacturers' named VDS tests at VGS = 0, 25 °C. With 1 µA as a sensitivity case, Q2 can shift BGATE by 100 mV through R21 and Q1 can raise BAT_DIV by about 2 mV through R24. Actual leakage over temperature, gate bias, contamination and humidity remains unknown.

Use [Vishay TNPW0402 e3](https://www.vishay.com/docs/28758/tnpw_e3.pdf#page=3) candidates with [IPC-7351 reflow lands](https://www.vishay.com/docs/28950/recsoldpaddims-drabeyresfus.pdf). R23 at 30 kΩ and R24 at 2 kΩ each target 0.1% initial and 25 ppm/K. [TDK C1005X7R1H102K050BA](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1H102K050BA) is a 1 nF, ±10%, 50 V X7R candidate. PA, PB and PC are 0.40, 0.40 and 0.55 mm. Verify effective capacitance and actual order codes. The enabled divider draws 131.25 µA at 4.20 V plus 42 µA through R21 and about 30 µA from V3 through R22. Turn BAT_EN off on every exit.

[SAADC](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/saadc.html?section=topic) uses AIN4, pulls disabled, gain 1, internal 0.6 V, single-ended 12 bits and 40 µs acquisition. The scaling is 9600 mV × code / 4096, giving 2.34375 mV per count at STO. With 0.25% total per ratio resistor over a 60 K excursion, 1 Ω on Q1, R25 within 2% and C22 plus parasitics at most 1.3 nF, source impedance is at most 12.08 kΩ and initial 12-bit half-LSB settling takes about 22 µs **after** switching. Keep a separate 5 ms settling delay pending gate tests. Divider error alone spans −0.471 to +0.470%. Combining that with the −3 to +4% unity gain specification gives −3.457 to +4.489%, excluding ADC gain drift, loading, offset, noise and nonlinearity. A hypothetical static 1 MΩ ADC load would subtract up to 1.194%. The published >1 MΩ input resistance and 2.5 pF sample capacitor at highest gain are typical values. Sweep voltage, temperature, simultaneous loads, acquisition delay and ADC calibration against an independent meter before using readings for policy.

The [nRF52840 absolute limits](https://docs-be.nordicsemi.com/bundle/nRF52840_PS_v1.8/raw/resource/enus/nRF52840_PS_v1.8.pdf) in §9 distinguish VDD + 0.3 V from the operating limit of VDD in §6.23.2. Even with Q1 stuck on at 4.2 V, an intact divider produces at most 0.263733 V in the static model. With VDD absent, just 36.27 mV of margin remains to the absolute limit. A hypothetical zero-volt clamp initially draws up to 26.91 µA through R25. C22 discharges through R24 with a modeled 2.61 µs time constant after Q1 opens. An open R24 or a shorted R23 can expose AIN4 to STO. R25 limits current and cannot bound the unpowered voltage alone. Measure injection, input overshoot and V3 backfeeding during battery connection, load collapse, supervisor cutoff, resets, watchdog recovery, interrupted sampling and USB-only operation. Probe with a high-impedance instrument under controlled bench limits. Do not infer safe injection from the voltage limit. Keep charger and update decisions independent of this diagnostic.

## Solar contribution

The 23 × 8 mm strip is rated at 1.67 V × 18.4 mA ≈ 30.7 mW under rated illumination. The 80% setting gives 1.66 V for 2.07 V open circuit. At an assumed 70% net harvesting efficiency and 3.7 V on STO, one equivalent hour at rated power could supply **5.8 mAh** before watch loads and charge taper. Ten equivalent minutes would supply roughly 0.97 mAh, or a 40 µA daily average at the battery. Actual wrist exposure remains unknown. Budget zero solar contribution for guaranteed operation. Measure under the actual cover with shade, sleeves, oblique light and indoor lighting.

## Keeping arbitrary apps stable

Use a [TPS63900](https://www.ti.com/lit/ds/symlink/tps63900.pdf) buck-boost converter in 2.5 × 2.5 mm WSON. Set SEL low, CFG1 and CFG2 to ground and CFG3 to ground through 13.3 kΩ, 1%, for 3.0 V and unrestricted input current mode (tables 7-2 and 7-3). Start with 2.2 µH, 10 µF input and 47 µF plus 100 µF output. Check inductor saturation during startup and faults, and check effective capacitance after derating. TI gives 5 µF input and 10 µF output minima at its reference operating point. Require **33 µF effective** at C20 and C21 together, after tolerance, bias, ageing and temperature. The nominal 147 µF must retain at least 22.45%. [TI §8.2.2.3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=20) permits larger output capacitance. Verify the actual response time, input surge, leakage, package size and cold startup with the chosen parts. TI specifies over 400 mA at 3.3 V out and at least 2 V in. Use **100 mA continuous at 3.0 V** as the initial board qualification target subject to the selected pack, layout and measured transients.

### Startup supervisor

The [TPS3840PL33DBVR](https://www.ti.com/lit/ds/symlink/tps3840.pdf#page=6) monitors STO and drives U6 EN directly. Its active-low push-pull output holds the converter off during deep discharge. Pin 4 uses the internal pull-up. The [circuit checks](electrical/check.py) require the PL33 variant, C17 on STO and a private timing net between pin 5 and C18.

- Applying ±1.5% threshold error and 175–225 mV hysteresis gives 3.2505–3.3495 V falling and 3.4255–3.5745 V rising. The 0.2 V low and 0.8 × VDD high limits clear the [TPS63900 EN thresholds](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=6) of 0.4 and 1.2 V. Check both slow ramps and abrupt load steps.
- TI equations 4, 6 and 7 give 61.94 ms nominal with 100 nF. Assuming 60–120 nF effective for sensitivity testing gives a 21.45–105.07 ms RC contribution, excluding the internal delay. Short sags can leave CT partially charged and shorten the delay. Test repeated collapse and recovery at cold startup and while charging.
- At 3.3 V with 85% efficiency, a 100 mA load at 3 V needs about 107 mA from the pack. A 3.30 V open-circuit pack cannot guarantee startup. Set the supported range from measured loaded voltage, pack resistance, connector loss and rebound. Verify startup with the full capacitor bank and all allowed simultaneous loads. A restart loop fails qualification.

A first idle budget adds 275–460 nA typical for the AEM in sleep or supply with its buck disabled, 75 nA for the converter and 300 nA for the supervisor. That gives **0.65–0.84 µA** for these three ICs under their respective datasheet conditions. Add protector current, leakage, thermistor sampling, light-load conversion loss, self-discharge and the watch itself before estimating runtime.

#### Reconnect and weak-source startup

The [startup checks](electrical/check.py) cover three independent cases. They use lumped path resistance and compare two estimates of the output capacitance. Scope both sides of the pack connector, U5.2, RUN and V3 on an approved simulator. Include contact bounce, protector reclosure, partial discharge and temperature extremes.

1. **Fast reconnect.** [TPS3840 §§6.5–6.6](https://www.ti.com/lit/ds/symlink/tps3840.pdf#page=7) condition POR behavior on slew ≤100 mV/µs and timing on <100 mV/µs. With C16, C17 and C19 totaling 57.22 µF and a 4.20 V step from zero, initial slope is 4.20/(R × C). Paths of 0.25, 0.50 and 1 Ω give 294, 147 and 73 mV/µs. This flags a timing uncertainty. Check for unintended RUN pulses. Increasing series resistance would also reduce loaded voltage.
2. **Pack disconnected with NTC present.** With the solar panel dark, assume STO starts at 4.13 V and must stay above the nominal 3.30 V falling threshold. Credit the entire nominal USB charge current even at the top of charge. The optimistic input energy in this example is `½ Csto (4.13² − 3.30²) + 4.13 × Icharge × t`. Use the [typical TPS63900 ramp](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=11) from the start of output rise. At 500 µs, C20 and C21 alone appear to fit within 245 µJ at unity efficiency. **Including all 13 direct V3 capacitors reverses that result.** See the comparison below. Require a stable start or a stable off state, with no restart loop.
3. **Residual rail voltage.** U5 gates the converter. The processor has a separate reset pin. At 1 mA constant draw, the full direct-bank model below still gives 2.43 V after 61.94 ms without converter output. The LCD is outside its operating window and a processor reset is not assured. [TI §7.3.3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=12) describes restarting into a prebiased output. Check RESET, application progress, DISP and inversion through the whole interruption. Confirm a healthy boot and intact flash on recovery.

#### Startup energy on the routed board

Read every capacitor between V3 and ground from the schematic, including the LCD bypasses with the flex disconnected. C20 and C21 give 147 µF. C1 and C25 add 20 µF, C8, C9, C27 and C41 add 4 µF, and C2, C10, C23, C24 and C39 add 0.5 µF. Total **171.5 µF** nominal. This excludes switched loads, module internals, chip currents and losses. The [calculation](rail.py) compares constant nominal capacitance against a second estimate using the [TDK bias curves](#converter-capacitance) for C20 and C21. Hold the other eleven parts at nominal. Treat C(V) as differential capacitance and integrate C(V) for charge and V × C(V) for energy from zero. Substituting only the final capacitance into ½ CV² undercounts the ramp for a decreasing curve.

| Time and V3 | Optimistic input | Nominal output energy | With bias curves | Input with curves at 80% |
| --- | ---: | ---: | ---: | ---: |
| 500 µs at 1.8 V | 245 µJ | 278 µJ | 248 µJ | 310 µJ |
| 2 ms at 3 V | 452 µJ | 772 µJ | 582 µJ | 727 µJ |

In this USB-only stress case, the 3 µJ first-phase difference at unity efficiency is too small to interpret as a physical prediction. At 80% and with the stated input credit, even this unloaded curve estimate needs at least about 0.97 ms and 4.00 ms respectively. Slower startup could reduce the deficit. Check actual capacitance, prebias, source pulsation, load timing, regulator operation and repeated supervisor cycling together. This calculation cannot establish how the converter reacts or whether a fitted pack starts correctly.

#### Storage capacitance during startup

C16 also loses capacitance under bias. On the [GRM188R60J476ME15 graph](https://datasheet.octopart.com/GRM188R60J476ME15J-Murata-datasheet-149523200.pdf#page=2) at 25 °C and 0.5 V RMS, approximate 13.5, 12.5, 11 and 10.5 µF at 3.30, 3.50, 4.00 and 4.13 V. Hold C17 and C19 at a combined nominal 10.22 µF to isolate C16. Integrating between 3.30 and 4.13 V leaves about **18.36 µC and 68 µJ**. Using a constant 47 µF for C16 would credit 47.49 µC and 176 µJ. The table above is optimistic even before accounting for C19, tolerance, ageing and temperature.

With the same full USB current credit, the adjusted input estimate falls to **137 µJ at 500 µs and 343 µJ at 2 ms**. At 80% efficiency the output curve model would need at least 1.76 and 4.79 ms respectively. This does not predict the actual startup time. Measure the time-dependent input current, STO at U5, RUN and V3 during pack interruption and [watch for repeated or incomplete starts](#review-a-rail-interruption). Check minimum effective C16 at the highest charging voltage separately.

#### How much voltage remains at restart?

Starting at 3.00 V, integrate the same capacitance curves down to 2.70 V. Only 31.34 µC separates these voltages. For a constant current, remove current times elapsed time from the charge inventory and invert it for the residual voltage. Stop at zero. Assume U6 provides no further charge. The outer columns are example RC delays alone. The middle uses the nominal delay including the internal term.

| V3 load | 21.45 ms | 61.94 ms | 105.07 ms |
| --- | ---: | ---: | ---: |
| 0.1 mA | 2.979 V | 2.939 V | 2.897 V |
| 1 mA | 2.792 V | 2.427 V | 2.072 V |
| 2 mA | 2.595 V | 1.926 V | 1.318 V |
| 5 mA | 2.054 V | 0.696 V | 0 V |
| 10 mA | 1.289 V | 0 V | 0 V |

These loads are hypothetical. A zero means the assumed load consumed the modeled charge, with no guarantee that a real load persists down to ground. Actual off time also depends on the fault, CT discharge and U6 behavior. Test interruptions starting in sleep, during display writes and under simultaneous activity. Capture the voltage minimum and physical reset separately. Require correct display recovery even when firmware never restarts.

#### Review a rail interruption

**A running CPU can coexist with a failed screen.** D2 connects both U1 supply pins to V3. In [normal voltage mode](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/power.html) the highest VDD power-fail setting is 2.8 V. At ±5% it can trip at 2.66 V, below the LCD minimum, or 2.94 V, above our 2.915 V static low corner. The System ON brownout range is 1.57–1.63 V. A 2.43 V dip could leave apparently healthy software talking to a panel that lost state. Software readback cannot see lost pixels. Keep the [flash write interlock](../../firmware/nvm/src/driver.rs) for [Nordic erratum 242](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_242.html).

On an approved simulator with the cell and glass disconnected, use [rail_capture.py](electrical/rail_capture.py) for the **slow** sequence. Record synchronized `time_us,STO_V,RUN_V,V3_V,clipped` at U5.2, U6.1 and U1.28 with local ground references. Set zero at the applied stimulus. Include at least 10 ms before it and 250 ms after the last recovery. Use uniform samples at most 5 µs apart with overload flags (0 for unclipped). Bound channel error, missed peaks including bandwidth and relative skew effects on voltage comparisons, and total interval uncertainty including trigger error. If those bounds cannot be justified, repeat at higher bandwidth. The example bounds below illustrate the syntax.

```sh
python3 studies/W1D/electrical/rail_capture.py dip.csv --expect cycle --rails-v -0.5 5 --error-mv 3 --unseen-mv 2 --time-us 1
```

| Expect | Controlled stimulus and required result |
| --- | --- |
| `steady` | Apply simultaneous load or switch sources. Record the stimulus separately. STO stays above 3.3495 V, RUN high and V3 at 2.70–3.30 V throughout. |
| `off` | From discharged, apply a weak source. Hold STO at 2.90 to below 3.2505 V from 10 ms onward for at least 250 ms. RUN and V3 stay low. |
| `start` | From discharged, raise STO and require a single enable followed by one clean output rise. |
| `cycle` | Deliberately interrupt a running board. Take STO below 3.2505 V before RUN falls. Require V3 to fall after disable, discharge and stay off for at least 1 ms before re-enable. Require one clean restart. |

These conservative **fixture criteria** are separate from component limits. Use 0.10 V for discharged, 4.20 V maximum STO and 0.10 V allowance below ground or for RUN above STO. Bracket RUN between 0.4 and 1.2 V within 25 µs. Allow 250 ms from disable to discharge. Require STO above 3.5745 V continuously for at least 20 ms before the earliest possible enable, through the first sample covering the latest possible enable including skew. Require above 3.3495 V thereafter. V3 must begin rising after enable and reach its operating window within 20 ms. Check the time brackets in the JSON before adding the supplied timing error. An ambiguous crossing, repeated transition, partial discharge or unexplained excursion means hold. Exit 1 also covers malformed input. The partial interruption flag specifically identifies excursions proven below 2.70 V with the guarded minimum still above 1.63 V. A cleared flag proves neither reset nor valid power.

Also capture fast STO slew, U5 output margins, U1.30, physical reset, firmware progress, flash contents and the [separate panel timing](display.md#shutdown-capture). Repeat with realistic source impedances and longer observation windows. A clean sequence cannot prove the stimulus, eliminate slower cycling or qualify the LCD. Keep the glass disconnected until the shutdown gap below is resolved.

### Display shutdown reserve

**Hold powered glass tests until the shutdown path is qualified.** U5 turns off U6 without warning the MCU. Reset, a blank DISP pin and orderly power removal are three separate events. The [Sharp off sequence, figure 6-2-2, p. 23](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=25) calls for a memory clear (T5) while DISP is high, a guard of one SCLK period (T7) after SCS falls and at least 30 µs with the control signals low (T6) before supply removal. Neither a processor reset nor additional capacitance issues the clear.

The [rail test](rail.py) asks what happens if U6 stops delivering charge after a 50 µs equivalent deficit, with a constant 127 mA load, a low starting level of 2.915 V and 0.10 Ω combined resistance. At **33 µF effective**, the calculated rail is already at 2.709876 V. Only **2.57 µs** remain above the 2.7 V operating minimum. These are conditional calculations, without driver latency, converter dynamics or measured current. For a required interval in µs the total effective capacitance in µF must be at least `0.127 × (50 + interval) / (2.915 − 0.127 × 0.10 − 2.7)`.

| Assumed work after loss of output | Time used | Minimum effective capacitance |
| --- | ---: | ---: |
| T6 alone, assuming pixels already clear and all signals low | 30 µs | 50.22 µF |
| Two-byte clear at 500 kHz with 8 µs setup, 3 µs hold, 2 µs T7 and 30 µs T6 | 75 µs | 78.47 µF |
| [Planned shutdown](../../firmware/nrf/README.md#planned-shutdown) from a fresh tick, including extra guards | 242 µs | 183.31 µF |
| Finish a just-selected 20-byte line and 8 µs idle, then ideal clear, T7 and T6 | 414 µs | 291.29 µF |

The 75 and 414 µs rows assume ideal software edges. The 242 µs path instead includes a 60 µs TIMER3 sequence for a clear, 1 µs before configuration, 3 µs to drain PPI, BSP delays and RTC2 shutdown. It excludes CPU and bus overhead. The last row gives no time to detect the loss, isolate the running application, stop inversion safely or recover a stalled transfer. Even those lower bounds exceed the design minimum. The planned sequence requires stable power. Waiting for a fresh tick can itself take an additional 7.8125 ms at nominal frequency. CPU delays are minima. U5 provides no warning interval to run this code. Increasing C21 also makes [weak-source startup](#reconnect-and-weak-source-startup) harder.

First test with a panel surrogate. Interrupt STO and RUN while the bus is idle, just after SCS rises and during a blocked transfer. Capture VDD and VDDA at J1, SCS, SCLK, SI, DISP, EXTCOMIN, RUN, reset and current together. Require a design that starts shutdown early enough to complete T5 and T6 while both rails remain in range, including measurement error, or explicit qualification of a different sequence by the panel manufacturer. Repeat across bias, effective capacitance, temperature, restart timing and all loads. Do not assume cooperation from application code.

### Independent display supply screen

**No board change.** One option would give a separate low-power controller sole ownership of the glass, U2 and all five control signals. The host would submit complete rows over an interface tolerant of either supply being absent. The controller could maintain inversion, finish a selected line without waiting for the host and perform the final clear even if the host hangs. It would need its own loss detector, bounded firmware, reset strategy, test access and factory programming. It must never require applications to stagger loads.

Before committing board area, [screen both startup and shutdown](rail.py) together. Consider a linear regulator from STO and a constant effective capacitor at its output. Assume a 600 µs service window at 10 mA, starting at 2.90 V. These are trial limits for the display domain including its controller. The 414 µs ideal busy case above leaves only 186 µs for everything else. The planned nRF path cannot provide this bound.

- Shutdown alone needs 6 µC. At 0.10 Ω the voltage budget is 199 mV down to 2.70 V. That requires **30.15 µF** before reverse transients, leakage, ripple or uncertainty. At 33 and 47 µF, the remaining charge allowances are 0.567 and 3.353 µC. Voltage above 2.70 V alone cannot establish T6 before the start of power removal.
- Repeat the dark, disconnected-pack scenario with STO initially at 4.13 V. At the nominal 3.30 V trip, 57.22 µF has supplied 47.49 µC. Credit the entire R18 charge setting for 2 ms to reach **114.16 µC** total. Even a lossless main converter with just 33 µF reaching 3 V needs at least 35.96 µC at 4.13 V. The linear regulator therefore has at most 78.20 µC to reach 2.90 V, enough for only **26.97 µF**. There is no overlap with the shutdown requirement.
- With a 47 µF reserve the earliest calculated simultaneous start is 3.74 ms, ignoring running loads. Extending startup to 4 ms removes this one mathematical contradiction. It cannot guarantee a working start. Model voltage-dependent charge, regulator stability and the real source, then prove a hardware-controlled start or a stable off state with repeated interruptions.

A possible 3 V regulator to investigate is [Nisshinbo RP173K301B-TR](https://www.nisshinbo-microdevices.co.jp/en/pdf/datasheet/rp173-ea.pdf), pp. 2, 7 and 10. The B option omits auto-discharge. Reverse protection has thresholds and hysteresis. The line regulation test starts at 3.50 V, above the current 3.3745 V loaded screen. Confirm low-current behavior, operation across the full STO range, transient reverse charge and inrush. A passive output reservoir starts drooping immediately on loss of drive. Establish a regulated hold interval and an actual delayed panel cutoff, or obtain explicit panel qualification for the decay. This candidate and the constant-capacitance calculation are insufficient to approve a design.

#### Reserve before the regulator

**Design study only.** Move the reserve capacitor to the input of a second buck-boost converter. Keep the converter running during a loss so the panel sees a regulated voltage through the last clear and low interval. A switch at the panel then disconnects VDD and VDDA in the required order. The [calculation](display_reserve.py) appears in `rail.txt` and `checks.json` under `regulated_lcd_hypothesis`. D2 still has one shared V3 rail and no such switch.

The proposed hardware sequence has four stages.

1. **Precharge.** Qualify a source independently of U5. With the panel disconnected, charge the isolated bank from STO through 180 Ω. Require 3.05 V at the bank before latching a 39 Ω path in parallel. The 3.05 V test is a hypothetical minimum actual voltage, including detector error. Do not rely on a timer or the presence of USB. A weak source must leave the system stably off.
2. **Start with the panel disconnected.** Start the second regulator and local controller. Operate the host independently. Wait for the regulator to settle, the bank to recover and the shutdown path to be ready before powering the panel. Loss during this interval must cancel startup without partially powering the glass, including through signal pins.
3. **Run.** A separate controller owns SCS, SCLK, SI, DISP and inversion. It accepts complete buffered rows over an interface that tolerates either side losing power. Keep a local supply monitor and hardware interlock independent of host reset, application behavior and U5. A panel enable also commits the controller to handling a loss during initialization.
4. **Stop.** Block reverse current, ignore new writes, finish any selected row, clear the panel, complete T7 and T6 and switch off the glass before regulation is lost. Lock out reconnection until a clean restart is possible. Verify a stalled host, a failing controller, shorted paths and repeated source recovery separately.

**Operating assumptions.** Use a 3.3745 V loaded STO floor, 100 mV path loss excluding the resistors, ±1% resistors, 1 mA input-side test allowance and a 10 mA output load at the 3.3 V envelope with 80% conversion efficiency. These allowances are stress cases. Measure sleep current separately. The 180 Ω path alone cannot sustain this constant-power load. At the high resistance corner the high-voltage operating points of the parallel paths are as follows.

| Bypass | Loaded converter input | Against the trial monitor |
| --- | ---: | --- |
| 39 Ω | 2.758 V | Above the highest rising threshold |
| 47 Ω | 2.651 V | Below the highest rising threshold, above the highest falling threshold |
| 56 Ω | 2.527 V | Below the highest falling threshold |

The [TPS3840DL25DBVR](https://www.ti.com/lit/ds/symlink/tps3840.pdf#page=6) is a candidate warning source at 2.50 V ±1.5% with 75–125 mV hysteresis. Use 2.5375 V for the high falling threshold and 2.6625 V for the high release threshold. TI's 30 µs maximum propagation figure has specified overdrive, load and slew conditions. For sensitivity, debit another 10% after the lowest falling threshold and start the 600 µs service window at **2.21625 V**. Measure actual time and voltage at detection, including wake latency. This assumption cannot establish a worst-case bound.

**Shutdown energy.** Stop crediting energy at 1.90 V. A [TPS63900](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=4) has a 1.80 V input floor. Confirm the 100 mV allowance against ESR, input pulses and regulation. At 43.466 mW including the input overhead evaluated at 2.21625 V, budget 26.080 µJ. The isolated case uses half the effective capacitance times the difference of squared voltages. The fault case adds V²/R loss into a shorted STO through both resistors at minimum resistance. It assumes the reverse block failed and bypass stayed closed.

| Effective input bank | Fully isolated | Failed isolation into short |
| ---: | ---: | ---: |
| 33 µF | 494 µs | 121 µs |
| 47 µF | 704 µs | 173 µs |
| 68 µF | 1,018 µs | 250 µs |
| 150 µF | 2,246 µs | 552 µs |
| 220 µF | 3,294 µs | 809 µs |

A longer hold in this table cannot excuse backfeed. Verify the isolator at low input voltage, rapid removal and replug, including reverse charge, sleep drain and failure of enable control. The [MAX40200](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX40200.pdf#page=2) is a part to investigate, with a finite reverse turn-off threshold. No part or spacing has been qualified.

**Startup can set the larger requirement.** For a separate stress case, budget 4 ms at 3 mA output plus 1 mA input overhead charged at 4.20 V, and charge a lumped output capacitance to 3.3 V at 80% energy efficiency. Count the regulator, controller and switched loads once each. Check switching and inrush losses against that efficiency. With a 68 µF bank starting at 3.05 V, spending down to the conservative release guard of 2.6625 V yields only 75.26 µJ. At the minimum source corner the most the high-resistance feed can add in 4 ms above this guard is **201.32 µJ**, from the maximum of V × (3.2745 − V) / R over that range.

| Output test bank | Startup budget | Required feed with 68 µF input | Input bank with zero feed |
| ---: | ---: | ---: | ---: |
| 20 µF | 202.43 µJ | 127.16 µJ | 182.89 µF |
| 33 µF | 290.91 µJ | 215.64 µJ | 262.84 µF |
| 47 µF | 386.19 µJ | 310.93 µJ | 348.93 µF |

The last two cases exceed even the optimistic feed ceiling for that stress budget. The timing screen below tests the first case even when its energy total looks feasible. The [soft-start sequence](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=11) draws pulses. Delaying panel connection until recharge can change these results. Use minimum effective capacitance for hold, maximum charging demand for startup, and integrate the actual C(V) curves. A [prospective MSPM0L1105](https://www.ti.com/lit/ds/symlink/mspm0l1105.pdf#page=13) alone calls for 10 µF at VDD and 470 nF at VCORE. Include its core supply cost, clock accuracy, isolated communication, startup state, debug access and a factory test image in any layout proposal.

**Source and assembly gates.** From 4.20 V, precharge can draw 23.57 mA. Bypass closure at 3.05 V can draw 36.24 mA. Retaining the bypass at 1.90 V during replug raises that to 72.48 mA, or 132.35 mA into an empty bank. These are resistor-only limits for the assumed source, before any other loads. Even the intended handoff plus the existing 160 mA main-branch screen calls for **196.24 mA** at STO if coincident. Test simultaneous loads without application staggering. Include pack protection, charger-only operation, pulses and component heating. A 1.3 mA precharge load already prevents reaching 3.05 V at the low source corner. Reject any implementation that repeatedly powers up on the disconnected pack, delays physical recovery indefinitely, cannot fit or loses the battery-life advantage.

#### Can the auxiliary controller start?

Precharge approaches **3.0927 V** at the low source corner, with 1 mA flowing through 181.8 Ω. The arm detector must always trip between 3.05 V and that asymptote. A symmetric fractional tolerance must be below (3.0927 − 3.05) / (3.0927 + 3.05), or **0.6951%**, before any allowance for noise. A ±1.5% detector set to guarantee the low limit could require 3.143 V. At ±0.5% the corresponding high limit of 3.08065 V takes 68.59 ms to reach with 68 µF. Budget this separately from the 2.50 V shutdown monitor.

[TI §7.3.3 and timing table](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=11) motivate two synthetic profiles for a stable input before enable and unlimited current setting. Use a 1.5 ms delay and 500 µs initial phase to 1.8 V, then fifteen 100 mV steps at 100, 125 or 150 µs per step. Use 3.3 V as a stress target. The panel stays off. Smooth each phase into a ramp or debit its entire capacitor energy at the end of the phase. Continue for another 125 µs. Neither profile bounds the switching waveform. The 3 mA output and 1 mA input allowances are charged at 3.3 V and 4.2 V throughout, including during the delay.

At 0.5 µs intervals add V × (3.2745 − V) / R times the interval to the input bank energy. Subtract the allowances and each increase in stored output energy divided by 0.80. Halving the interval must change minima and endpoints by less than 0.1 mV in all 30 profiles. This checks numerical sensitivity only. Use the following smoothed 125 µs cases as regression targets.

| Input / output µF | Minimum input V | Input at 4 ms V |
| --- | ---: | ---: |
| 68 / 20 | 2.642 | 2.666 |
| 100 / 20 | 2.743 | 2.756 |
| 150 / 33 | 2.653 | 2.664 |
| 220 / 33 | 2.769 | 2.774 |
| 220 / 47 | 2.629 | 2.637 |

Two end readings clear 2.6625 V after dipping below it. This is a conservative startup guard. A dip below it need not trip the falling detector. Charging the 3 mA allowance at the instantaneous output instead raises the 68 / 20 minimum to 2.701 V. Capture both current and voltage at enable, including configuration delays, prebias, pulse peaks, actual board capacitance and startup from a weak source.

For 100 / 20, remove the feed at 125 µs intervals from 0 through 4 ms, assume perfect reverse blocking and force startup to continue. Cuts through 3.375 ms dip below the guard. Cuts from 3.5 ms onward stay above it in this example. **Require independent source qualification even when startup appears successful.** Verify that loss at any point before panel enable leaves the panel isolated and the signals safe. Test restart after incomplete discharge and repeat the sweep during panel enable with a surrogate.

#### Connecting the glass after recharge

Use 20 µF already charged to 2.915 V. In an idealized fast sharing event, connecting two empty 1 µF capacitors at once gives 2.650 V. Connect digital first, let the regulator fully restore the rail, then add analog. The corresponding dips are 2.776 V and 2.783 V. At 1.2 µF each the three results are 2.603, 2.750 and 2.759 V. These are bus disturbances before converter response. Check rail order, rise times and controller margins on both sides of the switches.

For charging from a fixed voltage through a dissipative switch, reserve C × V² from the source. The two 1 µF loads at 3.3 V require 27.225 µJ at 80% conversion efficiency. Half the rail energy ends up stored. Exclude these switched capacitors from the previous startup lump when using this sequence. Verify the extra charge, controller and shutdown loads together on power loss during connection.

### Routed supply loss

[board.py](electrical/board.py) reads the generated track endpoints, widths and via counts back into the `supply_tracks` entry of `layout.json`. The following sensitivity test assumes 1.25 mΩ per square and 2 mΩ per via. A square is one track width of length. These are trial resistance values until a stack-up, finished copper thickness and plating are specified.

| Net | Total track length | Squares | Vias | Assumed current | Modeled drop |
| --- | ---: | ---: | ---: | ---: | ---: |
| STO | 59.46 mm | 173.94 | 7 | 160 mA | 37.03 mV |
| VBUS | 17.49 mm | 106.00 | 0 | 70 mA | 9.27 mV |
| VSAFE | 22.23 mm | 84.64 | 2 | 70 mA | 7.69 mV |
| VLIM | 1.07 mm | 4.86 | 0 | 70 mA | 0.42 mV |
| VIN5 | 8.84 mm | 27.35 | 2 | 70 mA | 2.67 mV |

The calculation puts every branch of a net in series. This overcounts branched tracks and leaves out pads, planes, ground return, contacts, wiring and component losses. The four USB nets alone consume about 20.05 mV of the 50 mV path allowance outside R17. Measure the full return path under load. At 160 mA, the STO screen and [two pack contacts](assembly.md#j3-and-the-pack-lead) account for about 53.03 mV before cell sag and the remaining path. Capture U5 VDD, U6 VIN and the pack terminals separately to check where the supervisor senses the drop. Review STO via count, trace width, ground continuity and plane necks before release.

The supervisor senses STO at a branch upstream of U6. The In3 feed widens to 0.70 mm between via fields and splits into two 0.45 mm connections to C19. Use the pad calculation below to estimate the difference between the voltage U5 senses and the voltage U6 receives, including the local ground difference. Check the actual drop and ripple at both pins. The [rear connection between C20 and C21](electrical/board.md#copper-and-stencil-reconstruction) feeds In3 through two vias. Check current crowding and the return loop during startup and release.

#### Voltage at the pads

The KiCad verification run writes a second estimate to `layout.json` under `copper_dc`. [The solver](electrical/distribution.py) uses the refilled, drilled plots, including pads, branches, bypass routes and both ground planes. For each connected net it solves Kirchhoff's current law at every node. It checks current balance even at the reference nodes, compares injected and dissipated power and rejects splits and shorts. The network uses the same trial sheet and barrel resistances as the series calculation. Both estimates omit component internals, contacts, the flex, leads and solder joints.

- The 10 µm source pixels determine shared copper along each cell boundary. The model approximates resistance by centre spacing divided by shared length in squares. It repeats the calculation at 40 and 50 µm pitch and records the largest change across all reported differences. Cells can merge small features. Only plane interiors use larger squares, up to eight pitches. Sixteen samples 0.15 mm from each drill centre form an ideal ring on each layer. Five equal resistances join those rings vertically. Terminal currents enter and leave at pad centres.
- A test strip with full-width electrodes on two layers and a via must match the analytical series resistance at two widths on both grids. Removing the connecting barrel must break the circuit. Forcing adaptive cells onto the 0.4 mm strip underestimates its resistance by about 3%. Keep all actual traces on the uniform mesh. Neither this test nor agreement between meshes bounds the error on the watch.
- `pack` sends 160 mA from J3.2 to U6.10, returning to J3.4. The 127 mA from U6.6 returns to U6.8 through the loads. These currents include the 98 mA [simultaneous load](#simultaneous-operation) plus 28 mA at C28 and 1 mA at C42. The `near` and `far` trials concentrate module current at U1.28/33 and U1.30/1 respectively and put the panel current through the digital or analog supply pair. They sample two current distributions. Repeat with C20 or C21 alone feeding the load and the converter idle. The [Raytac pin table](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=17) identifies U1.32 as USB VBUS. It is tied to ground on this board but cannot carry module return current. Verification rejects this and five other incorrect current connections that would pass a net-name check.
- `port` forces the whole 70 mA through one contact pair at a time to U4.15 and back from U4.36. This tests routing sensitivity without relying on equal current sharing. `charge` instead draws 45 mA and passes 33 mA to storage. `assist` superimposes that charge path on the running watch, leaving 127 mA net pack draw. Measure the thermistor return J3.1 against U4.36, particularly during changing pack current. The sensor and pack returns meet only on the board.
- All fields in `drop_mV` are supply losses including the corresponding ground return unless the field specifies an individual leg or a signed difference. For example, `u5_minus_u6` compares the supervisor and converter input voltages, each relative to its own ground. Add switch losses, the filter resistor and component tolerances separately. There is no dynamic model of the regulator, inductance, ESR or load edges here. Compare the estimates against differential measurements with a battery simulator before refining the [transient budget](#simultaneous-operation). Avoid counting the same loss twice.

**Regression checks.** With these assumptions, review any layout that reaches 11 mV pack loss, 7 mV supervisor offset, 0.25 mV thermistor ground shift, 18 mV USB path loss, 2 mV at either panel supply, 3 mV at the other modeled loads or 0.20 mV of mesh sensitivity. These are alarms for changes to this model. They cannot establish acceptable cell or device voltages. In particular, the storage voltage at U4 can be higher than the pack contact voltage while charging, then lower under simultaneous loads. Capture both, including when a large load switches off near charge termination.

### Converter capacitance

**The draft capacitors clear the 33 µF estimate. Startup and actual minimum capacitance remain open.** The [rail screen](rail.py) interpolates these approximate losses from TDK's DC bias plots. Operating voltage matters even on 10 V parts.

| Position and TDK curve | Package and rating | Approximate loss by voltage |
| --- | --- | --- |
| [C19 C2012X7R1A106K125AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x7r1a106k125ac.pdf) | 0805, 10 µF ±10%, X7R | 17% at 4 V, 24% at 5 V |
| [C20 C2012X5R1A476M125AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x5r1a476m125ac.pdf) | 0805, 47 µF ±20%, X5R | 0% at 0 V, 12% at 1.25 V, 31% at 2 V, 42% at 2.5 V, 51% at 3.15 V, 62% at 4 V |
| [C21 C3216X5R1A107M160AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c3216x5r1a107m160ac.pdf) | 1206, 100 µF ±20%, X5R | 0% at 0 V, 5.5% at 1 V, 28% at 2 V, 51% at 3.15 V, 62% at 4 V |

At 4.13 V, C19 retains about 8.2 µF. Applying the low tolerance and a separate 15% temperature loss leaves 6.3 µF. At 3.0 V, the output pair retains about 76 µF. Multiplying by 0.80 and 0.85 gives 51.7 µF. A further hypothetical 5% loss leaves **49.1 µF**. At the 3.3 V upper limit, applying all three factors gives **44.7 µF**.

Check startup separately. [TI §7.3.3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=11) describes a typical 500 mA switch peak limit in the first phase. [Table 6.5](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=5) lists 350–830 mA at 3.6 V with unrestricted input. Include probe loading in the 10 pF CFG pin limit in §6.3. Charging the direct 171.5 µF bank from zero to 1.8 V in 500 µs would take 617 mA average output current before load at constant nominal capacitance. The [bias curve estimate](#startup-energy-on-the-routed-board) gives 286 µC, or 572 mA. Switch peak differs from average output current. Allow for a longer ramp. Scope STO, RUN and V3 together with a cold, high-impedance pack near restart. Check regulator startup, supervisor cycling and the timing of LCD and processor resets with and without a prebiased output.

These are sensitivity calculations. Temperature, DC bias, ageing and production spread can interact. The plots give typical behavior and cannot establish a guaranteed minimum. Verify capacitance with bias on mounted samples at the charge and rail extremes, across temperature and life. Check leakage, startup and both polarities of the full load step. Require 5 µF input and 33 µF output after derating. If the parts fall short, qualify higher effective capacitance and recheck inrush, startup and fit.

### D2 flashlight and infrared

The first [schematic](electrical/README.md) uses resistors as conservative current limits. Allow for lower brightness and shorter IR range. The following table sets stress budgets and design targets. It does not predict the resistor-driven optical output.

Use independent hardware current limits on the 3 V rail. Both emitters default off at reset. Size the circuit for an app holding both on continuously, with the receiver powered and all other functions active. PWM may dim the flashlight. Electrical stability must never depend on a duty cycle or timeout.

| Load | Allowance | Design check |
| --- | ---: | --- |
| [Vishay VSMY14940](https://www.vishay.com/docs/84209/vsmy14940.pdf) | 20 mA | Check peak current at 38 kHz and heat and optical safety when stuck on. |
| [OSRAM CUW Y3SH.B2](https://look.ams-osram.com/m/5575751c89d9a86b/original/CUW-Y3SH-B2.pdf) | 5 mA | The 25 °C curve on p. 11 suggests about 2.66 V at 5 mA. Only 40 mV remains at the 2.7 V rail floor. Expect dimming if the driver runs out of headroom. Check cold parts and brightness through the opening. |
| [Vishay VSOP38338](https://www.vishay.com/docs/82748/vsop383.pdf) | 1 mA | Switch off between listening sessions. The 0.35 mA typical value assumes 5 V and zero input current. Measure at 3 V under bright light and during local transmission. |
| Driver overhead, startup and uncertainty | 4 mA | Verify the allocation against actual parts, current tolerances and switched capacitance. |

### Piezo drive

[PUI SMTB-0940-T-3V-R](https://api.puiaudio.com/filename/SMTB-0940-T-3V-R.pdf) is a passive piezo. The [BSP](../../firmware/bsp/src/sound.rs) accepts patterns up to 250 ms. The [hardware adapter](../../firmware/nrf/src/sound.rs) uses PWM3 and requests low idle on errors. Use 4 kHz, 50% drive on P0.27 through R45 (1 kΩ ±1%). With 12 nF ±30% and a 3.3 V rail, a capacitor model gives a 3.33 mA initial step, at most 0.206 mA average supply current at 4 kHz and a 15.76 µs maximum time constant. Count 4 mA in the simultaneous step. The manufacturer's 65 dBA minimum at 10 cm uses its specified 3 Vpp drive. Measure the actual voltage, GPIO current, resonant behavior and sound level bare and in the case.

Check stuck outputs, rapid toggling, reset and loss of power. [Prolonged DC can damage some piezo elements](https://www.murata.com/en-us/support/faqs/sound/sounder/pct/sc0001). Obtain a limit for this part or add and validate a DC blocking capacitor and discharge path before arbitrary apps can drive BZ1.

### Simultaneous operation

[rail.py](rail.py) uses **98 mA** for the simultaneous step before charging either switched bank. These are deliberately rounded bench test allowances. They are neither a prediction of average watch consumption nor a guaranteed maximum. No credit for software scheduling, low PWM duty or intermittent radio use.

| Allowance | Basis |
| ---: | --- |
| 45 mA | U1 with LDO. [Nordic radio](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/radio.html) gives 32.7 mA typical for +8 dBm TX alone. Include CPU, flash and other [peripheral activity](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/chapters/current_consumption/doc/frontpage.html). Measure together, including DMA and startup. |
| 4 + 1 mA | Motion, compass, barometer and microphone share 4 mA. [U12](https://www.vishay.com/docs/84968/veml3328.pdf#page=3) gets 1 mA separately. Verify maximum rates and high resolution. |
| 3 mA | [Sharp display](display.md) active transfer allowance. Measure instantaneous current, inversion and display enable edges separately. |
| 5 + 1 mA | 4.364 mA for both I²C buses held low including R26/27, rounded up. Add 1 mA for fifteen 100 kΩ pulls and R37. Assume normal execution, reset released and no external loads on test pads. |
| 5 mA | RGB through R42–44, 2.2 kΩ each. Check low-rail visibility. |
| 30 + 4 mA | IR, flashlight and drive reserve from the table above, plus BZ1. |

**GPIO current is a separate constraint.** [Nordic recommends](https://devzone.nordicsemi.com/f/nordic-q-a/75999/nrf52840-configuration-and-antenna-design-for-custom-board/317037) keeping total GPIO source plus sink below 15 mA. At 3.3 V, 1% low resistors and zero LED and pin drop, assign 4.545 mA to RGB, 4.364 mA to all six bus pulls, 3.333 mA to the piezo edge and 0.367 mA to eleven GPIO pulls. This **12.609 mA** subtotal excludes dynamic loads. Reverting RGB to 1 kΩ would bring it to 18.064 mA. Use high drive for low outputs on RGB and open-drain high drive for the gated bus. Verify pin voltages, switching edges, aggregate current and BLE with all outputs active.

The sensor bank is 5.40 µF plus the 0.22 µF compass reference. Add 20% and round to 7 µF. Include U15 starting simultaneously with 0.22 µF C42, rounded to 0.30 µF with tolerance. The oversized test substitutes 11.5 µF on SENS. The [load switches](electrical/README.md) have typical ramp data only. Test both ramps and rapid off-on cycles. The table assumes 50 µs of equivalent charge deficit or surplus, ±85 mV static error including ripple and 0.10 Ω series resistance at the shared rail.

| Scenario | Step | 22 µF effective | 33 µF effective |
| --- | ---: | ---: | ---: |
| All outputs on | 98 mA | 2.682–3.318 V | 2.757–3.243 V |
| Qualification step | 100 mA | 2.678–3.322 V | 2.753–3.247 V |
| 7.3 µF at 1 V/ms | 106 mA | 2.663–3.337 V | 2.744–3.256 V |
| 7.3 µF at 2.3 V/ms | 115 mA | 2.642–3.358 V | 2.729–3.271 V |
| 11.8 µF at 1 V/ms | 110 mA | 2.654–3.346 V | 2.737–3.263 V |
| 11.8 µF at 2.3 V/ms | 126 mA | 2.616–3.384 V | 2.711–3.289 V |
| Stress step | 127 mA | 2.614–3.386 V | 2.710–3.290 V |

**Every simultaneous startup case exceeds 100 mA.** Keep that sustained test and add repeated steps to at least 127 mA, including continuous rapid re-enabling. Increase the test levels if measured peaks or sustained demand warrant it. At 127 mA, 3.3 V and 80% efficiency, the converter needs about 155.25 mA at the 3.3745 V input boundary before other STO loads. The trace screen rounds up to 160 mA and reserves at least 1 mA for other STO loads. Test those loads, startup and switching peaks separately. At 150 mAh even 160 mA is about 1.07 C. Include pack and protector limits in the test. The 33 µF case leaves only about 10 mV before the LCD limits. The model leaves the window beyond 52.6 µs of equivalent error at that load. Measure the waveform and integrate current error under both load application and release. Verify the switch slew rate, both LCD supplies, SENS at U12 and the regulator and pack limits independently. No case demonstrates hardware stability.

### Tests still required

1. [Simultaneous operation #4](https://github.com/bddap-bot/w1/issues/4). Run the CPU, BLE, RGB, mic and sounder together. Repeat with MCU DC/DC disabled and both emitters and the receiver active. Exercise the load steps in the table with aged and cold packs, near cutoff, during source changes and through charge taper. Scope STO, the 3 V rail at the LCD and MCU, sensor power, resets and radio behavior. Require every device to stay within specifications without app-managed staggering.
2. [Backfeeding #7](https://github.com/bddap-bot/w1/issues/7). Use switched-domain pull-ups and hardware isolation with powered-off protection for signals that can energize an unpowered sensor or microphone. Exercise every driven level during reset, sleep and power removal. Check SWD, battery sensing, VBUS unplug, dark panel and pack disconnect for reverse current. Firmware pin discipline alone cannot guarantee isolation for arbitrary apps.
3. Verify startup from an empty or protection-tripped pack, failed or disconnected NTC, unplug during radio and flash activity, charge cutoff under sustained use and safe behavior with a missing pack. Test thermal limits off-wrist before wear trials. Record actual charge curves, dark current and recovered solar energy before quoting runtime.
