# W1D charging and supply study

Use a normal 5 V USB-C cable for everyday charging. A single photovoltaic strip can extend time between charges. BLE remains the firmware interface. These are component selections and hand calculations. The board, charging curve, runtime and thermal behavior are unverified.

## One charger for both inputs

The [e-peas AEM13920, v2.5](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf) combines a solar boost converter, a wired charger and thermistor monitoring in a 5 × 5 mm QFN40. A valid wired input automatically disables harvesting (§5.7). There is one storage node, STO. The protected pouch and a separate 3.0 V converter share that node. Budget about 14 × 12 mm for power management, supervisor, two inductors and local passives, plus the USB front end and pack connector. This is a placement allowance pending routing.

| Function | Starting configuration |
| --- | --- |
| Solar | Connect one [ANYSOLAR KXOB25-05X3F](https://www.digikey.com/en/products/detail/anysolar-ltd/KXOB25-05X3F-TB/9990459) to SRC1. Set SRC1_MODE high and SRC1_CFG[4:0] to HLHLH for 80% of open-circuit voltage, 29 ms settling every 1.862 s. Start with 33 µH rated for at least 135 mA peak and 22 µF on BUFSRC1. Verify settling in dim light. Ground SRC2 and BUFSRC2, leave SWBOOST2 open (§5.2, tables 10, 12–13). |
| Pouch | Target a keyed three-wire, 150 mAh, nominal 3.7 V pack rated for 4.2 V charging with independent cell protection and bonded thermistor. STO_CFG[2:0] = HLH selects nominal 3.00 V overdischarge, 3.30 V ready and 4.13 V overcharge. Start with 47 µF on STO and 10 µF on VINT (tables 10, 14). |
| Temperature | TH_REF through 22 kΩ to TH_MON, then the pack's 10 kΩ NTC, β = 3380 K, to ground. Nominal 0–45 °C charge window with that curve, sampled every 7.45 s (figure 12, tables 8, 15). Validate thresholds with tolerances and reject incompatible pack thermistors. |
| Hardware control | Leave high straps open per §6.1.1 and ground low straps. Ground SHIP_MODE, VDDIO, SDA, SCL and LOAD_CFG[2:0]. Leave IRQ, ST_STO, SWBUCK and LOAD open. The internal buck tops out at 2.5 V. Keep charger control inaccessible to application code. |

**Pack approval blocks fabrication.** The default wired mode applies constant current and tapers by pulsing near the upper threshold. Conventional constant-voltage operation requires volatile I²C setup (§§5.7, 6.8). Require written pack approval of both this profile and intermittent solar charging, including recovery current, maximum voltage with tolerances, temperature limits and long-term connection. If the cell requires a different profile, change the charger before layout freeze. Specify independent pack overvoltage, undervoltage, overcurrent, short-circuit and discharge temperature protection. The PMIC's discharge temperature gate controls its own buck and cannot disconnect the external converter.

### Charger checks before connecting a pouch

- **Thermistor tolerance can exceed the nominal window.** The ideal divider model in [check.py](electrical/check.py) holds the nominal 0 and 45 °C comparator ratios fixed. Independent ±1% errors in the pack's resistance at 25 °C, beta and R19 alone give trip ranges of about −0.68 to +0.67 °C and 44.20 to 45.82 °C. Actual part tolerances, sensing error, quantization, sampling delay and thermal lag can widen those ranges. Require margin inside the pack limits, including under solar heating. Use an independent safety cutoff or change charger if necessary. With a battery simulator, test both inputs and verify charging stays off with a shorted, open or intermittent NTC from startup through steady state. Do not assume a safety timer, a latched end of charge or an open-wire response.
- **Cold start depends on an external source.** From RESET, U4 charges VINT from the panel or 5V_IN, then samples the straps and STO. [Tables 7–9 and §5.9](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=28) give typical panel cold-start values of 275 mV and 1.5 µW and a typical 2.30 V VINT threshold. The external converter can start directly from a charged pack in the dark. Test that separately from charger startup. Verify recovery from a tripped protector and a simulated disconnected cell. Reject uncontrolled restart cycles when STO rises on the charger alone. No live cell until pack qualification, including its permitted deep-discharge recovery behavior.
- **Use effective component values.** [Tables 10 and 78](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=17) give example capacitor families and operating limits. C14, C15 and C16 start at 22, 10 and 47 µF respectively. Require at least 3.3, 5 and 5 µF respectively after DC bias, temperature, tolerance and ageing. Check C15 at cold start and C16 through the full charging range. Measure ripple at BUFSRC1 against the 10% target. Check both charge paths with simultaneous peripherals, including noise coupled into the crystal from VIN5 and IMAX.
- **Inductance is a hard limit.** Without I²C the boost timing is ×3. [Table 37](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=51) warns of permanent damage below 9.9 µH effective. The smaller [Taiyo Yuden LSQPB201616T330K](https://www.mouser.com/pdfDocs/LS_ferrite_all_e2.pdf#page=49) is a 33 µH ±10% candidate with 270 mA saturation and 240 mA temperature-rise ratings. Its 13 MHz minimum self-resonant frequency alone cannot qualify the required 10 MHz switching performance. Verify inductance at peak current and temperature, winding and core losses, EMI and interaction with L3 before accepting it.

## Everyday charging

Use the [GCT USB4135-GF-A](https://gct.co/files/drawings/usb4135.pdf) with separate 5.1 kΩ sink resistors from CC1 and CC2 to ground. Join both VBUS contacts and both grounds respectively. Include port ESD protection. No data or higher-voltage negotiation is needed.

Keep the directly exposed [Type-C sink capacitance](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf) within 1–10 µF. Put the larger reservoir behind a [TPS259474L](https://www.ti.com/lit/ds/symlink/tps25947.pdf) with reverse-current blocking, adjustable overvoltage shutdown and controlled slew. R16 at 6.49 kΩ ±2% including drift stays within TI's 549–6650 Ω setting range. Equation 7 gives about 514 mA nominal. Do not credit this as enforcement of the USB current budget. R18 limits PMIC charge current separately. TI's 425–575 mA range is specified at 6.65 kΩ. Do not apply it as guaranteed bounds here.

U3 is the [TPS259474LRPWR](https://www.ti.com/product/TPS25947/part-details/TPS259474LRPWR) circuit breaker. [TI §§6.5 and 7.3](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=27) cover three separate behaviors.

- Overvoltage shuts off the path. Crossing back below the release threshold reapplies the C12 ramp. Pins 3 and 4 are PG and PGTH, both open as in TI's test conditions. No circuit relies on PG.
- A sustained overload after startup trips the breaker. Leave ITIMER open for the shortest delay. Breaker and thermal latch-off require VIN to reach zero or EN to cross below shutdown. A dip below UVLO alone may leave the path off. Test the actual unplug interval with residual capacitance.
- Startup uses active limiting. A severe short can fast-trip, retry after about 30 µs and remain current limited until thermal shutdown. Measure this separately from a mild overload. The breaker delay and peak surge are unqualified.

The [input screen](electrical/check.py) checks the following assumptions. All require bench confirmation.

| Check | Model | Acceptance test |
| --- | --- | --- |
| Input window | TI §8.2.2.2 ladder from VBUS through 31.6 kΩ, 2.49 kΩ and 10 kΩ to GND, with UV and OV taps in that order. Independent ±0.1% initial tolerance and ±25 ppm/K over 60 K, both pin leakages ±0.1 µA, comparator extremes from §6.5. UV rising 4.155–4.338 V. OV rising 5.189–5.420 V, release 4.719–4.946 V. Allowing ±0.50% total resistor error for a separate ageing and assembly sensitivity gives UV rising 4.141–4.354 V and OV rising 5.169–5.441 V. | Sweep 4.75–5.15 V at J2 with a current-limited supply and battery simulator. Some high 5 V sources can trip lockout and may need unplugging to retry. Test sag, reconnect, rapid removal and reverse leakage. |
| Overvoltage | **5.50 V absolute maximum at U4.15.** Only about 59 mV remains above the stress trip. The [pulse screen](#input-transients) can exceed the limit with slow cutoff or excessive series impedance. The ESD clamp and static threshold do not establish transient protection. | Before using a cell, bound hot-plug ringing and turn-off delay. Scope J2, U3 OUT, U4.15 and STO simultaneously. Check both cable orientations. Revise protection if peak margin is inadequate. |
| Startup current | 3.9 nF at dVdT gives 0.513 V/ms nominal, about 9.75 ms to 5 V. The 4.7 µF C43 and 0.22 µF C44 demand 2.52 mA on this ramp. Total capacitor current would be 26.6 mA if 47 µF C13 tracked it. U17 can start later and cause a larger pulse. | Include exposed C11, PMIC current, tolerance and the RC transient in a measured attach waveform. Verify the allowed source load during startup and faults. |
| PMIC input | [e-peas §6.8 and table 10](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=36) require a rise of at least 50 µs and 22 µF effective. R17 at 3.60 Ω gives 72.25 µs RC at that capacitance with 3.284 Ω stressed low. With STO at 4.20 V, 200 mV overhead, a 70 mA test load, high R17, 150 mΩ U17 and 50 mV for other path losses, J2 must supply at least 4.735 V. That leaves 15 mV at 4.75 V. At 75 mA the same loss model misses the target. | Confirm 5V_IN stays at least 3.60 V and 200 mV above STO when charging. Verify the actual rise, pack limits, switch loss, pulse energy and fault heating. The 70 mA and 50 mV figures are test assumptions. |

C13 uses the polarized [KEMET T520A476M010ATE045](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=23), 47 µF ±20% at 10 V. Applying an additional independent ±20% sensitivity for temperature and life gives 30.08–67.68 µF. These are trial scenarios. The [qualification tests](https://yageogroup.com/content/datasheet/asset/file/KEM_T2076_T52X-530#page=5) do not guarantee that range for this assembly. At 30.08 µF and low R17 the RC term is 98.78 µs. Even at the 22 µF effective floor an ideal 5.50 V step with no load and zero ESR reaches 5 V in 72.25 × ln(11) ≈ 173.2 µs. Scope the actual waveform including any immediate rise due to ESR. The [16 V ceramic candidate](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c3216x5r1c476m160ab_20190710.pdf) loses roughly 65% at 5 V on its typical curve, leaving only about 16 µF. Check actual polymer capacitance, reverse bias, ESR and leakage. The 45 mΩ rating at 100 kHz does not establish the series impedance during hot-plug. KEMET lists 47 µA after five minutes at 25 °C. Check whether any reverse path sustains that node from the cell when unplugged.

R12, R13, R15 and R16 use [Panasonic ERA2A](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/AOA0000C307.pdf#page=3) body limits of 1.10 × 0.60 × 0.40 mm and [recommended reflow lands](https://industrial.panasonic.com/cdbs/www-data/pdf/RDM0000/DMM0000COL17.pdf#page=1) with a 0.50 mm gap, 1.40 mm total span and 0.46 mm width. Verify divider drift and leakage after assembly and ageing. [C12](https://datasheet.octopart.com/GRM1555C1H392JE01J-Murata-datasheet-138739584.pdf#page=1) is a 3.9 nF, ±5%, C0G timing capacitor.

[C11 and C43](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1608x5r1c475k080ac.pdf) use TDK C1608X5R1C475K080AC, 16 V, 4.7 µF X5R. Use the [maximum 1.70 × 0.90 × 0.90 mm body](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1608X5R1C475K080AC). The soft-termination AE part is too large for the selected clearances. At 5.15 V the graph suggests roughly one third retained, or 1.2 µF after separate ×0.9 tolerance and ×0.85 temperature factors. Verify 1–10 µF total at J2 and **above 1 µF** low ESR directly at U3 OUT over life. These graph readings cannot guarantee either bound.

#### Charge branch protection

Use a [TPS2553DRVR-1](https://www.ti.com/lit/ds/symlink/tps2553-1.pdf) on VSAFE between U3 and R17. EN follows VSAFE, FAULT is open drain and unused. Require the latch-off **-1** version. The switch adds current protection downstream of its output. Keep U3 for overvoltage and cable reverse blocking. Verify at least 0.1 µF effective at IN from [C44](https://product.tdk.com/en/search/capacitor/ceramic/mlcc/info?part_no=C1005X7R1A224K050BB) and measure VSAFE at both ends of its route.

| Screen | Result and required check |
| --- | --- |
| Current | R14 at 133 kΩ with ±2% total error gives about 172–236 mA by TI equations 1–3. At the high end, [CRCW06033R60FKEAHP](https://www.vishay.com/docs/20043/crcwhpe3.pdf#page=7) dissipates 218 mW. Combine ±2% for tolerance and temperature with ±(4% + 0.10 Ω) from the 8,000 h endurance row at 70 °C for 3.284–3.916 Ω. Its 330 mW rating at 70 °C assumes adequate cooling. Verify mounted temperatures. A fault below the threshold can still dissipate roughly 1.10 W locally. A VSAFE short bypasses U17. |
| Startup | With 67.68 µF C13, a 172 mA limit and a 70 mA load starting at 3.60 V, the longest modeled current-limit interval is 2.26 ms. An immediate load can extend this to 3.24 ms and may trip the switch. Measure actual attach, charger startup, marginal cables, rapid replug, cold start and retained charge. |
| Fault duration | TI §§6.5 and 8.3 give 3–11 ms overcurrent deglitch before latch-off. At 236 mA over 11 ms the regulated interval contributes about 2.40 mJ at R17 and about 14.13 mJ at U17 in the static screen. The 2 µs response at 5 V is typical. Measure initial surge, thermal cycling and latch recovery after full and partial power cycles. |
| Reverse discharge | The switch can conduct in reverse for 3–7 ms at 5 V. A 67.68 µF C13 charged to 5.441 V stores 1.002 mJ. A VSAFE short could impose roughly 9.0 W peak on low R17, [equivalent to a 111 µs rectangular pulse](https://www.vishay.com/docs/31049/carbcompcrossref.pdf#page=7) ignoring other losses. Check the actual peak, pulse train, average power and resistance drift against the Vishay curves on page 5. Measure unplugged leakage. |

### Input transients

[Checks](electrical/input_power.py) include two synthetic tests with adverse results. Passing CI means the calculated values reproduce. **Input protection remains unqualified.**

1. **Startup.** Ramp VSAFE to 4.75 or 5.441 V at 0.18, 0.513 or 1 V/ms. These sensitivities span the approximate slopes from scaling TI equation 4 by dVdT pin current and C12 tolerance. Connect U17 at 2.45 V plus 0, 3 or 20 ms of delay. TI's 3 ms turn-on figure uses 1 µF and 100 Ω. The long delay forces a fully charged upstream supply. Sweep series resistance, current limit, 22–67.68 µF and 0–200 mΩ ESR, 576 cases per load policy. Integrate in 2 µs steps with a constant load from its first threshold crossing. Compare continuous limiting to the earliest 3 ms trip. Check the hard step against the exact constant-current solution down to 0.5 µs steps. At 70 mA from startup, 48 of 576 cases reach 3 ms. With load onset at 3.60 V, none do. Under the hard-step assumptions the 3 ms crossing is at 62.71 µF for an immediate load, or a 0.879 V load onset at 67.68 µF. Switch slew, thermal shutdown, source sag and actual PMIC current are unknown.
2. **Overvoltage.** Start C13 at the high trip and force VLIM to 6.0 or 6.5 V for 1.2 µs, the typical U3 response time. This deliberately bypasses U17 limiting. At 22 µF, low R17 and the wider trip corner, a 6.5 V step gives **5.472 V** at 45 mΩ or **5.486 V** at twice that ESR. These cases reach 5.50 V after only 3.22 or 2.27 µs if the pulse persists. With a deliberately adverse 200 mΩ the ESR jump alone exceeds the limit, reaching 5.517 V at 1.2 µs. This is a sensitivity to a hypothetical downstream pulse. No measured VLIM amplitude, maximum cutoff delay, ESL, clamp, cable or source impedance is implied. Bound the actual peaks with margin before release. Observe TI §6.1 input slew limits and §6.3 OVLO pin range. The nominal divider reaches 1.5 V on OVLO at 6.61 V on VBUS. The model covers neither arbitrary source voltages nor reversed polarity.

**Release requires physical fault testing.** Use a protected bench fixture and a battery simulator. Include a sustained resistive short, a hard short at attach and during charging, and incomplete input power cycles. Record charger voltage, connector current, R17 voltage and local temperatures on the bare board and inside the enclosure. Check that reset, replug and the thermal response are safe before using a cell.

- An 820 Ω resistor on 5V_IMAX targets 50 / 820 A ≈ 61 mA, about 0.41 C. Below the PMIC overdischarge threshold the datasheet lists 6.75 mA. Check both currents against the actual pack.
- At constant 61 mA, replacing 150 mAh would take 2.46 hours. Recovery, taper and use while charging add time. The reduced charge ceiling and early cutoff also change usable capacity.
- At 5 V in and 3 V on STO, the linear path would dissipate about 122 mW at full current. The datasheet's 50 °C/W package figure suggests roughly 6 °C junction rise if all that loss were in the IC. Measure the cell, enclosure and skin-contact surface in the assembled watch, including bright sun. Package thermal resistance alone cannot establish safe touch temperatures.
- The load takes part of the available charge current. At 3.7 V and an assumed 90% conversion efficiency, 40 mA at 3 V draws about 36 mA from STO, leaving about 25 mA for the cell during full-current charging. At the D2 allowance of 98 mA, STO supplies about 88 mA. The pack could discharge even while plugged in. Test recovery with a depleted pack and a runaway app. A physical recovery request must be able to hold the app off while charging.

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
- TI equations 4, 6 and 7 give 61.94 ms nominal with 100 nF. Assuming 60–120 nF effective for sensitivity testing gives a 21.46–105.07 ms RC contribution, excluding the internal delay. Short sags can leave CT partially charged and shorten the delay. Test repeated collapse and recovery at cold startup and while charging.
- At 3.3 V with 85% efficiency, a 100 mA load at 3 V needs about 107 mA from the pack. A 3.30 V open-circuit pack cannot guarantee startup. Set the supported range from measured loaded voltage, pack resistance, connector loss and rebound. Verify startup with the full capacitor bank and all allowed simultaneous loads. A restart loop fails qualification.

A first idle budget adds 275–460 nA typical for the AEM in sleep or supply with its buck disabled, 75 nA for the converter and 300 nA for the supervisor. That gives **0.65–0.84 µA** for these three ICs under their respective datasheet conditions. Add protector current, leakage, thermistor sampling, light-load conversion loss, self-discharge and the watch itself before estimating runtime.

### Routed supply loss

[board.py](electrical/board.py) reads the generated track endpoints, widths and via counts back into the `supply_tracks` entry of `layout.json`. The following sensitivity test assumes 1.25 mΩ per square and 2 mΩ per via. A square is one track width of length. These are trial resistance values until a stack-up, finished copper thickness and plating are specified.

| Net | Total track length | Squares | Vias | Assumed current | Modeled drop |
| --- | ---: | ---: | ---: | ---: | ---: |
| STO | 55.53 mm | 186.88 | 5 | 160 mA | 38.98 mV |
| VBUS | 17.47 mm | 105.83 | 0 | 70 mA | 9.26 mV |
| VSAFE | 22.23 mm | 84.83 | 2 | 70 mA | 7.70 mV |
| VLIM | 1.29 mm | 5.87 | 0 | 70 mA | 0.51 mV |
| VIN5 | 8.81 mm | 27.28 | 2 | 70 mA | 2.67 mV |

The calculation puts every branch of a net in series. This overcounts branched tracks and leaves out pads, planes, ground return, contacts, wiring and component losses. The four USB nets alone consume about 20.14 mV of the 50 mV path allowance outside R17. Measure the full return path under load. At 160 mA, the STO screen and [two pack contacts](assembly.md#j3-and-the-pack-lead) account for about 54.98 mV before cell sag and the remaining path. Capture U5 VDD, U6 VIN and the pack terminals separately to check where the supervisor senses the drop. Review STO via count, trace width, ground continuity and plane necks before release.

The supervisor senses STO at a branch upstream of U6. With the same trial resistances at 160 mA, the 16.30 mm of 0.45 mm In3 copper downstream of this junction, one via and the short rear segments contribute about 9.4 mV before ground offsets. This estimate follows the path to the converter and is already covered in the all-branch sum above. Check the actual drop and ripple at both pins. C20 connects to In3 through a single via and a 0.90 mm rear path at 0.15 mm width. Check current crowding and the return loop during startup and release.

### Converter capacitance

**The draft capacitors clear the 33 µF estimate. Startup and actual minimum capacitance remain open.** The [rail screen](rail.py) interpolates these approximate losses from TDK's DC bias plots. Operating voltage matters even on 10 V parts.

| Position and TDK curve | Package and rating | Approximate loss by voltage |
| --- | --- | --- |
| [C19 C2012X7R1A106K125AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x7r1a106k125ac.pdf) | 0805, 10 µF ±10%, X7R | 17% at 4 V, 24% at 5 V |
| [C20 C2012X5R1A476M125AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x5r1a476m125ac.pdf) | 0805, 47 µF ±20%, X5R | 42% at 2.5 V, 51% at 3.15 V, 62% at 4 V |
| [C21 C3216X5R1A107M160AC](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c3216x5r1a107m160ac.pdf) | 1206, 100 µF ±20%, X5R | 28% at 2 V, 51% at 3.15 V, 62% at 4 V |

At 4.13 V, C19 retains about 8.2 µF. Applying the low tolerance and a separate 15% temperature loss leaves 6.3 µF. At 3.0 V, the output pair retains about 76 µF. Multiplying by 0.80 and 0.85 gives 51.7 µF. A further hypothetical 5% loss leaves **49.1 µF**. At the 3.3 V upper limit, applying all three factors gives **44.7 µF**.

Check startup separately. [TI §7.3.3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=11) describes a typical 500 mA switch peak limit in the first phase. Charging a constant 147 µF from zero to 1.8 V in 500 µs would require 529 mA average output current before load. Actual capacitance falls with bias and switch peak differs from average output current. Allow for a longer ramp. Scope STO, RUN and V3 together with a cold, high-impedance pack near restart. Check regulator startup, supervisor cycling and the timing of LCD and processor resets with and without a prebiased output.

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
