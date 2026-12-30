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

Keep the directly exposed [Type-C sink capacitance](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf) within 1–10 µF. Put the larger reservoir behind a [TPS259470A](https://www.ti.com/lit/ds/symlink/tps25947.pdf) with reverse-current blocking, adjustable overvoltage shutdown and controlled slew. R16 at 6.49 kΩ ±2% including drift stays within TI's 549–6650 Ω setting range. Equation 7 gives about 514 mA nominal. Do not credit this as enforcement of the USB current budget. R18 limits PMIC charge current separately.

The [input screen](electrical/check.py) checks the following assumptions. All require bench confirmation.

| Check | Model | Acceptance test |
| --- | --- | --- |
| Input window | TI §8.2.2.2 ladder from VBUS through 31.6 kΩ, 2.49 kΩ and 10 kΩ to GND, with UV and OV taps in that order. Independent ±0.1% initial tolerance and ±25 ppm/K over 60 K, both pin leakages ±0.1 µA, comparator extremes from §6.5. UV rising 4.155–4.338 V. OV rising 5.189–5.420 V, release 4.719–4.946 V. | Sweep 4.75–5.15 V at J2 with a current-limited supply and battery simulator. Some high 5 V sources can trip lockout and may need unplugging to retry. Test sag, reconnect, rapid removal and reverse leakage. |
| Overvoltage | **5.50 V absolute maximum at U4.15.** Only about 80 mV remains above the highest calculated trip. The ESD clamp and static threshold do not establish transient protection. | Before using a cell, bound hot-plug ringing and turn-off delay. Scope J2, U3 OUT, U4.15 and STO simultaneously. Check both cable orientations. Revise protection if peak margin is inadequate. |
| Startup current | 3.9 nF at dVdT gives 0.513 V/ms nominal, about 9.75 ms to 5 V. The 4.7 µF at OUT plus 47 µF at 5V_IN demand about 26.5 mA while ramping. | Include exposed C11, PMIC current, tolerance and the RC transient in a measured attach waveform. Verify the allowed source load during startup and faults. |
| PMIC input | [e-peas §6.8 and table 10](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=36) require a rise of at least 50 µs and 22 µF effective. R17 at 2.49 Ω with 2% total error gives at least 53.68 µs RC at that capacitance. With STO at 4.20 V, 200 mV overhead, a 70 mA test load, high R17 and 50 mV other path loss, J2 must supply 4.628 V or more. | Confirm 5V_IN stays at least 3.60 V and 200 mV above STO when charging. Verify the actual rise, pack limits, switch loss, pulse energy and fault heating. The 70 mA and 50 mV figures are test assumptions. |

C13 uses the polarized [KEMET T527I476M010ATE200](https://search.kemet.com/download/specsheet/T527I476M010ATE200), 47 µF ±20% at 10 V. Its low tolerance endpoint is 37.6 µF before other effects. The [16 V ceramic candidate](https://product.tdk.com/en/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c3216x5r1c476m160ab_20190710.pdf) loses roughly 65% at 5 V on its typical curve, leaving only about 16 µF. Check actual polymer capacitance, reverse bias, 200 mΩ ESR and leakage. KEMET lists 47 µA after five minutes at 25 °C. Check whether any reverse path sustains that node from the cell when unplugged.

[C11 and C43](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c1608x5r1c475k080ae.pdf) initially use 16 V, 4.7 µF X5R parts. At 5.15 V the graph suggests roughly one third retained, or 1.2 µF after separate ×0.9 tolerance and ×0.85 temperature factors. Verify 1–10 µF total at J2 and **above 1 µF** low ESR directly at U3 OUT over life. These graph readings cannot guarantee either bound.

**R17 fault heating blocks release.** A 400 mA partial short downstream of R17 could dissipate 398 mW continuously in the trial 0402 resistor without reaching the nominal eFuse limit. At 514 mA that rises to 658 mW while conducting. A standard small resistor cannot be assumed to survive this. Resolve with independent current limiting or qualified fail-safe protection. On a protected bench fixture with a battery simulator, test a sustained partial short, startup into a short and repeated automatic retries. Verify resistor, trace and enclosure temperatures and failure behavior before pack testing.

- An 820 Ω resistor on 5V_IMAX targets 50 / 820 A ≈ 61 mA, about 0.41 C. Below the PMIC overdischarge threshold the datasheet lists 6.75 mA. Check both currents against the actual pack.
- At constant 61 mA, replacing 150 mAh would take 2.46 hours. Recovery, taper and use while charging add time. The reduced charge ceiling and early cutoff also change usable capacity.
- At 5 V in and 3 V on STO, the linear path would dissipate about 122 mW at full current. The datasheet's 50 °C/W package figure suggests roughly 6 °C junction rise if all that loss were in the IC. Measure the cell, enclosure and skin-contact surface in the assembled watch, including bright sun. Package thermal resistance alone cannot establish safe touch temperatures.
- The load takes part of the available charge current. At 3.7 V and an assumed 90% conversion efficiency, 40 mA at 3 V draws about 36 mA from STO, leaving about 25 mA for the cell during full-current charging. At the D2 allowance of 75 mA, STO supplies about 68 mA. The pack could discharge even while plugged in. Test recovery with a depleted pack and a runaway app. A physical recovery request must be able to hold the app off while charging.

## Panel attachment

D2 reserves access to both ends of the solar cell so the assembler can complete normal SMT before fitting the panel. The [panel process and validation plan](assembly.md#solar-assembly) needs a separate quote. Test USB-C charging independently of available solar input.

### Display bias current

Keep LCD inputs low while the processor is held in reset. Once running, a 100 kΩ pull-down on the high DISP control costs 30 µA at 3 V. The same value on the 50% duty inversion signal averages another 15 µA, even if the face never changes. With a nominal 150 mAh × 3.7 V pack, 90% conversion and zero solar input, those two paths alone use the available energy in about **154 days**. This example omits every other load and all cell losses. See the generated `rail.txt` for the active component values.

Before increasing either resistance, bound high-temperature leakage for the pin, receiver, board and contamination, check the worst low threshold and verify discharge during reset. Confirm the enabled waveform with a scope. Also measure sleep current with each peripheral group unpowered, and check static current from the rest of the pull network.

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
| STO | 43.43 mm | 278.69 | 7 | 150 mA | 54.35 mV |
| VBUS | 15.58 mm | 103.89 | 0 | 70 mA | 9.09 mV |
| VSAFE | 4.17 mm | 27.82 | 0 | 70 mA | 2.43 mV |
| VIN5 | 8.81 mm | 27.28 | 2 | 70 mA | 2.67 mV |

The calculation puts every branch of a net in series. This overcounts branched tracks and leaves out pads, planes, ground return, contacts, wiring and component losses. The three USB nets alone consume about 14 mV of the 50 mV path allowance outside R17. Measure the full return path under load. At 150 mA, the STO screen and [two pack contacts](assembly.md#j3-and-the-pack-lead) account for about 69 mV before cell sag and the remaining path. Capture U5 VDD, U6 VIN and the pack terminals separately to check where the supervisor senses the drop. Review STO via count, trace width, ground continuity and plane necks before release.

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

### Simultaneous operation

[rail.py](rail.py) allows 40 mA for the MCU with its DC/DC disabled and other loads, plus the 30 mA above. It separately adds 1 mA for [U12](https://www.vishay.com/docs/84968/veml3328.pdf#page=3) and 4 mA for all four [bus pull-ups](electrical/README.md) held low. The 75 mA total is an allowance pending measurement. There is no credit for application scheduling.

The switched sensor bank is 5.40 µF nominal plus the 0.22 µF compass reference. Allow 20% and round up to 7 µF. Keep an oversized 11.5 µF case. The table assumes 50 µs of equivalent charge deficit or surplus, ±85 mV static error including ripple and 0.10 Ω effective series resistance. The voltage columns describe the shared rail before the sensor switch.

| Scenario | Step | 22 µF effective | 33 µF effective |
| --- | ---: | ---: | ---: |
| 7 µF at 1 V/ms | 82 mA | 2.720–3.280 V | 2.783–3.217 V |
| 7 µF at 2.3 V/ms | 92 mA | 2.697–3.303 V | 2.766–3.234 V |
| 11.5 µF at 1 V/ms | 87 mA | 2.709–3.291 V | 2.774–3.226 V |
| 11.5 µF at 2.3 V/ms | 102 mA | 2.673–3.327 V | 2.750–3.250 V |
| Qualification step | 100 mA | 2.678–3.322 V | 2.753–3.247 V |
| Stress pulse | 127 mA | 2.614–3.386 V | 2.710–3.290 V |

The fast oversized case exceeds the 100 mA continuous qualification target. At 127 mA even 33 µF leaves only about 10 mV before the LCD limits. The model leaves the window beyond 52.6 µs of equivalent error at that load. Measure the waveform and integrate current error under both load application and release. Verify the switch slew rate, both LCD supplies, SENS at U12 and the regulator and pack limits independently. No case demonstrates hardware stability.

### Tests still required

1. [Simultaneous operation #4](https://github.com/bddap-bot/w1/issues/4). Run the CPU, BLE, RGB, mic and sounder together. Repeat with MCU DC/DC disabled and both emitters and the receiver active. Exercise the load steps in the table with aged and cold packs, near cutoff, during source changes and through charge taper. Scope STO, the 3 V rail at the LCD and MCU, sensor power, resets and radio behavior. Require every device to stay within specifications without app-managed staggering.
2. [Backfeeding #7](https://github.com/bddap-bot/w1/issues/7). Use switched-domain pull-ups and hardware isolation with powered-off protection for signals that can energize an unpowered sensor or microphone. Exercise every driven level during reset, sleep and power removal. Check SWD, battery sensing, VBUS unplug, dark panel and pack disconnect for reverse current. Firmware pin discipline alone cannot guarantee isolation for arbitrary apps.
3. Verify startup from an empty or protection-tripped pack, failed or disconnected NTC, unplug during radio and flash activity, charge cutoff under sustained use and safe behavior with a missing pack. Test thermal limits off-wrist before wear trials. Record actual charge curves, dark current and recovered solar energy before quoting runtime.
