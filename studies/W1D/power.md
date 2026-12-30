# W1D charging and supply study

Use a normal 5 V USB-C cable for everyday charging. A single photovoltaic strip can extend time between charges. BLE remains the firmware interface. These are component selections and hand calculations. The board, charging curve, runtime and thermal behavior are unverified.

## One charger for both inputs

The [e-peas AEM13920, v2.5](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf) combines a solar boost converter, a wired charger and thermistor monitoring in a 5 × 5 mm QFN40. A valid wired input automatically disables harvesting (§5.7). There is one storage node, STO. The protected pouch and a separate 3.0 V converter share that node. Budget about 14 × 12 mm for power management, supervisor, two inductors and local passives, plus the USB front end and pack connector. This is a placement allowance pending routing.

| Function | Starting configuration |
| --- | --- |
| Solar | Connect one [ANYSOLAR KXOB25-05X3F](https://www.digikey.com/en/products/detail/anysolar-ltd/KXOB25-05X3F-TB/9990459) to SRC1. Set SRC1_MODE high and SRC1_CFG[4:0] to HLHLH for 80% of open-circuit voltage, 29 ms settling every 1.862 s. Start with 33 µH rated for at least 135 mA peak and 10 µF on BUFSRC1. Verify settling in dim light. Ground SRC2 and BUFSRC2, leave SWBOOST2 open (§5.2, tables 10, 12–13). |
| Pouch | Target a keyed three-wire, 150 mAh, nominal 3.7 V pack rated for 4.2 V charging with independent cell protection and bonded thermistor. STO_CFG[2:0] = HLH selects nominal 3.00 V overdischarge, 3.30 V ready and 4.13 V overcharge. Start with 47 µF on STO and 10 µF on VINT (tables 10, 14). |
| Temperature | TH_REF through 22 kΩ to TH_MON, then the pack's 10 kΩ NTC, β = 3380 K, to ground. Nominal 0–45 °C charge window with that curve, sampled every 7.45 s (figure 12, tables 8, 15). Validate thresholds with tolerances and reject incompatible pack thermistors. |
| Hardware control | Leave high straps open per §6.1.1 and ground low straps. Ground SHIP_MODE, VDDIO, SDA, SCL and LOAD_CFG[2:0]. Leave IRQ, ST_STO, SWBUCK and LOAD open. The internal buck tops out at 2.5 V. Keep charger control inaccessible to application code. |

**Pack approval blocks fabrication.** The default wired mode applies constant current and tapers by pulsing near the upper threshold. Conventional constant-voltage operation requires volatile I²C setup (§§5.7, 6.8). Require written pack approval of both this profile and intermittent solar charging, including recovery current, maximum voltage with tolerances, temperature limits and long-term connection. If the cell requires a different profile, change the charger before layout freeze. Specify independent pack overvoltage, undervoltage, overcurrent, short-circuit and discharge temperature protection. The PMIC's discharge temperature gate controls its own buck and cannot disconnect the external converter.

## Everyday charging

Use the [GCT USB4135-GF-A](https://www1.futureelectronics.com/doc/Global%20Connector%20Technology/USB4135.pdf) with separate 5.1 kΩ sink resistors from CC1 and CC2 to ground. Join both VBUS contacts and both grounds respectively. Include port ESD protection. No data or higher-voltage negotiation is needed.

Keep the directly exposed [Type-C sink capacitance](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/USB-Type_2D00_C-Spec-R2.4-_2D00_-October-2024.pdf) within 1–10 µF. Put the larger reservoir behind a [TPS259470A](https://www.ti.com/lit/ds/symlink/tps25947.pdf) with reverse-current blocking, adjustable overvoltage shutdown and controlled slew. Its minimum current-limit setting is 0.5 A. Set the much lower charge current at the PMIC. Target a 10 ms controlled rise for the downstream bulk capacitance. The first schematic adds 4.7 µF directly at the eFuse output, ahead of the 2.2 Ω series resistor and 47 µF reservoir. A nominal 0.513 V/ms slew into 51.7 µF needs about 26.5 mA for capacitor charging alone. Verify total attach current including charging, capacitance spread and start-up transients.

Use 2.2 Ω in series and 47 µF at 5V_IN as a starting point from the e-peas example. Verify effective capacitance above 22.8 µF to keep RC above 50 µs after voltage bias, tolerances and temperature. The PMIC needs at least 3.6 V and 200 mV above STO. At 4.13 V and 61 mA, allow at least 4.47 V before the resistor, plus switch loss and margin. **5.5 V is the absolute maximum on 5V_IN.** Set and test the overvoltage trip with worst-case tolerances, response time and cable ringing. A high-end 5 V source may trip a conservatively set switch. Resolve this input window before claiming universal charger compatibility.

- An 820 Ω resistor on 5V_IMAX targets 50 / 820 A ≈ 61 mA, about 0.41 C. Below the PMIC overdischarge threshold the datasheet lists 6.75 mA. Check both currents against the actual pack.
- At constant 61 mA, replacing 150 mAh would take 2.46 hours. Recovery, taper and use while charging add time. The reduced charge ceiling and early cutoff also change usable capacity.
- At 5 V in and 3 V on STO, the linear path would dissipate about 122 mW at full current. The datasheet's 50 °C/W package figure suggests roughly 6 °C junction rise if all that loss were in the IC. Measure the cell, enclosure and skin-contact surface in the assembled watch, including bright sun. Package thermal resistance alone cannot establish safe touch temperatures.
- The load takes part of the available charge current. At 3.7 V and an assumed 90% conversion efficiency, 40 mA at 3 V draws about 36 mA from STO, leaving about 25 mA for the cell during full-current charging. At the D2 allowance of 70 mA, STO supplies about 63 mA. The pack could discharge even while plugged in. Test recovery with a depleted pack and a runaway app. A physical recovery request must be able to hold the app off while charging.

## Panel attachment

D2 reserves access to both ends of the solar cell so the assembler can complete normal SMT before fitting the panel. The [panel process and validation plan](assembly.md#solar-assembly) needs a separate quote. Test USB-C charging independently of available solar input.

### Display bias current

Keep LCD inputs low while the processor is held in reset. Once running, a 100 kΩ pull-down on the high DISP control costs 30 µA at 3 V. The same value on the 50% duty inversion signal averages another 15 µA, even if the face never changes. With a nominal 150 mAh × 3.7 V pack, 90% conversion and zero solar input, those two paths alone use the available energy in about **154 days**. This example omits every other load and all cell losses. See the generated `rail.txt` for the active component values.

Before increasing either resistance, bound high-temperature leakage for the pin, receiver, board and contamination, check the worst low threshold and verify discharge during reset. Confirm the enabled waveform with a scope. Also measure sleep current with each peripheral group unpowered, and check static current from the rest of the pull network.

## Solar contribution

The 23 × 8 mm strip is rated at 1.67 V × 18.4 mA ≈ 30.7 mW under rated illumination. The 80% setting gives 1.66 V for 2.07 V open circuit. At an assumed 70% net harvesting efficiency and 3.7 V on STO, one equivalent hour at rated power could supply **5.8 mAh** before watch loads and charge taper. Ten equivalent minutes would supply roughly 0.97 mAh, or a 40 µA daily average at the battery. Actual wrist exposure remains unknown. Budget zero solar contribution for guaranteed operation. Measure under the actual cover with shade, sleeves, oblique light and indoor lighting.

## Keeping arbitrary apps stable

Use a [TPS63900](https://www.ti.com/lit/ds/symlink/tps63900.pdf) buck-boost converter in 2.5 × 2.5 mm WSON. Set SEL low, CFG1 and CFG2 to ground and CFG3 to ground through 13.3 kΩ, 1%, for 3.0 V and unrestricted input current mode (tables 7-2 and 7-3). Start with 2.2 µH, 10 µF input and two 47 µF output positions. Check inductor saturation during startup and faults, and check effective capacitance after derating. TI gives 5 µF input and 10 µF output minima at its reference operating point. Require **33 µF effective** at C20 and C21 together, after tolerance, bias, ageing and temperature. The nominal 94 µF must retain at least 35.1%. [TI §8.2.2.3](https://www.ti.com/lit/ds/symlink/tps63900.pdf#page=20) permits larger output capacitance. Verify the actual response time, input surge, leakage, package size and cold startup with the chosen parts. TI specifies over 400 mA at 3.3 V out and at least 2 V in. Use **100 mA continuous at 3.0 V** as the initial board qualification target subject to the selected pack, layout and measured transients.

Drive EN from a [TPS3840PL33DBVR](https://www.ti.com/lit/ds/symlink/tps3840.pdf) on STO, nominal 3.30 V falling and 3.50 V rising. Check reset delay, worst-case hysteresis and pack rebound under repeated starts. The separate supervisor keeps heavy loads off during deep recovery. Define the supported battery range from loaded voltage, threshold tolerances and measured sag. For example, the worst-case rising threshold is about 3.60 V. A pack at 3.30 V open circuit cannot guarantee startup. At 3.3 V with 85% efficiency, 100 mA on the rail needs about 107 mA at the pack. Require discharge and protection limits with headroom for input pulses.

A first idle budget adds 275–460 nA typical for the AEM in sleep or supply with its buck disabled, 75 nA for the converter and 300 nA for the supervisor. That gives **0.65–0.84 µA** for these three ICs under their respective datasheet conditions. Add protector current, leakage, thermistor sampling, light-load conversion loss, self-discharge and the watch itself before estimating runtime.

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
