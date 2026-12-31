# D2 electrical study

**Routed and unbuilt.** The [KiCad layout](board.md) covers all 153 circuit references. Release still requires independent footprint and pin review, a qualified [parts list](bom.md), a confirmed stackup and stencil process, and [bench and fit tests](../review.md). No physical measurements are available.

**Display hold.** Discard electrical previews that show SCLK on J1.1. The [folded panel](../display.md#glass-flex-and-seat) requires SCLK on J1.10. Check the delivered glass and all ten connections before applying power.

| Check | Current D2 result |
| --- | --- |
| Board | 45.90 × 31.40 × 0.80 mm. From the display toward the wrist, F.Cu, In1 GND, In2 signals, In3 V3 with STO and a short RUN crossing, In4 GND and B.Cu. |
| Connectivity | 460 connected terminals on 97 nets. The 510 pads with identifiers also include 50 intentional opens. This count excludes unnumbered anchors and stencil apertures. |
| Routing | Track and via counts are recorded in `layout.json`. KiCad checks the refilled copper and compares the board and schematic with the circuit. |
| Coverage | 139 component positions and 14 fixture contacts. The [library](library.py) emits 52 distinct footprint definitions including board features. |

From the repository root, with the [build dependencies](../../../RELEASING.md) installed, run the following.

```sh
python3 studies/W1D/fit.py
python3 studies/W1D/electrical/check.py --kicad
python3 studies/W1D/electrical/board.py --kicad
python3 studies/W1D/electrical/bom.py
```

Open `W1D-Schematic.pdf` in the verified electrical ZIP, `dist/W1D/electrical/W1D-Schematic.pdf` after a local verification, or the corresponding KiCad project. Matching labels connect across the sheet. A cross marks an intentional open, including internal high straps on U4. Use `design.json` for net membership, pad names, sensor addresses, peripheral allocation and CAD reservations. `checks.json` records the electrical screens and 122 rejected wiring, label and component faults plus 1,820 rejected swaps between distinct Raytac pin names. `layout.json` lists land assignments, [supply track estimates](../power.md#routed-supply-loss) and small pad-to-body gaps. Omit `--kicad` to build the schematic sources and run the Python checks without the PDF, KiCad ERC or XML round trip.

[design.py](design.py) specifies the circuit. [pins.csv](pins.csv) supplies both U1 and the [Rust BSP](../../../firmware/bsp). Preserve pad order and leave unused nets as `-`. An independent transcription of the [Raytac K pin map](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=16) checks every CSV entry and symbol pin. This can catch mistakes shared by the firmware and circuit. Use the [first article plan](first-article.md) to review the remaining hardware checks. [check.py](check.py) checks critical connections, injects wiring mistakes, checks the nominal microphone path and assigns the two rows of fixture pads. [schematic.py](schematic.py) uses embedded review symbols and compares every connected terminal exported by KiCad against the source. Many pins have passive or bidirectional types. ERC and exact readback can miss a shared wrong pin assignment. Independent symbol, footprint and net review are required.

## Firmware contract

| Function | D2 assignment and constraints |
| --- | --- |
| Radio and clock | [MDBT50Q-1MV2 §§2.5–2.6](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=16). VDD and VDDH share V3. [Ground the unused USB input on U1 pad 32](https://devzone.nordicsemi.com/f/nordic-q-a/103819/nrf52840---schematic-without-usb). Keep port VBUS separate. Reserve P0.00/01 for Y1. Verify space, loading and BLE clock accuracy. Use standard drive and ≤10 kHz on RF-restricted pads. |
| Recovery | SW1 grounds P0.18. Program both UICR reset selections during provisioning and preserve them across updates. KEY1, KEY2 and KEY3 pull low from the upper to lower right. R46–R48 limit contention on the three keys to roughly 3 mA each at 3 V. SW1 has no such series resistor. The recovery loader must retain control of reset, boot protection and wipe confirmation. |
| Display | SPIM2 leaves both TWIM controllers available. Use the [Sharp interface](../display.md) with EXTMODE tied high. Generate continuous 64 Hz EXTCOMIN independent of app execution while the panel is enabled. U2 drives C7. Scope the 50 ns DISP edges at the connector. Verify flex contact order and LCD power transitions. |
| Motion | TWIM0 always powered. [LIS3DH](https://www.st.com/resource/en/datasheet/lis3dh.pdf#page=9) at 0x19 with CS and SA0 high. INT1 wakes via P0.03. |
| Sensors | TWIM1 at 100 kHz initially. [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf#page=3) at 0x1E, [LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf#page=9) at 0x5C, [VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf#page=6) at 0x10 with repeated-start word reads. Enable SENS, wait for the ramp and individual startup times, check identities, then configure. |
| Microphone | [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf#page=9) on SENS. Use native PDM with SELECT low, latch data on rising edges, 1.024–2.475 MHz standard mode. Keep CLK low before power-up. Verify ≤3 ns clock edges, startup latency and round-trip timing including U13, U14 and R33. |
| Light and infrared | PWM0 drives IR_TX on P0.21 at 38 kHz. P0.19 receives IR_RX. PWM1 controls FLASH and PWM2 sinks three [common-anode LED channels](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf). IR_EN powers the active-low [VSOP38338](https://www.vishay.com/docs/82748/vsop383.pdf#page=2). Ignore its output during power transitions. Test range in daylight. |
| Sound | PWM3 on P0.27 drives BZ1 through 1 kΩ R45. Begin at 4 kHz and 50% duty cycle. Return BUZZ low when idle. Check the [piezo load](#loads-and-charging) and acoustic path. |
| Cell sense | BAT_EN on P1.15 switches Q2 and Q1. R23/R24 (30 kΩ/2 kΩ) put STO/16 on BAT_DIV. C22 is 1 nF. R25 feeds P0.28/AIN4 through 10 kΩ. Use the [diagnostic procedure](#pack-voltage-diagnostic). |
| NFC | Reserve P0.09/10 for NFCT. Select C5/C6 after [measuring the mounted coil](../assembly.md#nfc-experiment). |

The assignment covers hardware resources. Actual driver support varies. Preserve GPIO ownership for privileged features. Push-pull contention, raw register writes and external loads are outside the simultaneous-use model.

### Pack voltage diagnostic

With V3 valid, enable BAT_EN and allow 5 ms for switching and settling. Use single-ended 12-bit SAADC, no pulls, gain 1, internal 0.6 V reference and 40 µs acquisition. Nominal STO in mV is `9600 × code / 4096`. Disable BAT_EN on every exit, including ADC failure. At 4.20 V the divider alone draws about 131 µA while enabled.

Use this reading for diagnostics only. An intact divider with Q1 stuck on can leave just 36 mV of modeled headroom to the absolute limit on an unpowered AIN4. R25 alone cannot keep the voltage safe under a divider fault. [Check leakage, collapse and backfeed](../power.md#switched-pack-measurement) with a battery simulator before connecting a cell. Charging protection and the decision to accept an update must work independently of this measurement.

## Off-state and load checks

### Display reset and standby

[Sharp tables 4-1 and 4-1-1](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=16) require defined boot levels. R53, R54 and R5 pull SCLK, SI and SCS low during reset. R6 and R7 pull U2's input and EXTCOMIN low.

**Battery-life blocker.** With the display enabled at 3 V, R6 draws 30 µA continuously and R7 averages 15 µA for a 50% square wave. Verify this 45 µA overhead separately from panel consumption. Increasing R6 to 180 kΩ could allow 0.90 V from [U2's 5 µA input leakage limit](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf#page=6) alone, above its 0.89 V minimum falling threshold at 3 V. Keep 100 kΩ until lower-leakage biasing is qualified. Include MCU leakage, contamination, supply ramps, temperature and reset timing in the tests.

### Sensor power

- For [U11](https://www.st.com/resource/en/datasheet/lps22hb.pdf#page=9), pin 3 is a required ground alongside 8 and 9. Pin 5 low selects 0x5C and pin 6 high enables I²C. Verify VDD and VDD_IO at the package and C34/C35 on the switched rail. The [clock diagnostic](../../../firmware/nrf/README.md#sensor-ids) can detect a missing response but cannot verify these joints or the sensor's accuracy.

- [TPS22918](https://www.ti.com/lit/ds/symlink/tps22918.pdf#page=14) switches U8 and U15 use 2.2 nF timing capacitors rated for at least 16 V per table 3, pull-downs and quick discharge. Table 2 gives a typical 3.58 ms 10–90% ramp at 3.3 V. The instantaneous maximum and fast re-enable behavior need testing. The [rail model](../rail.py) screens both 1 and 2.3 V/ms using 7 and 11.5 µF banks. TI §9.2.2.2 prefers 10 times as much capacitance at the input as at the load. The 1 µF local input bypass at U8 alone falls short, and even a shared 33 µF bank provides less than that ratio. Check inrush, distribution impedance, discharge and reverse current at the switch pins.
- [Nexperia AN10441 §2](https://assets.nexperia.com/documents/application-note/AN10441.pdf#page=3) supplies the open-drain interface. [Q5 and Q6](https://assets.nexperia.com/documents/data-sheet/PMZB290UNE2.pdf#page=2) have their gates on SENS and their sources on the sensor side. With SENS discharged, both gates are low and each body diode blocks the MCU pull-up from feeding a dead sensor. This avoids the [TCA9406 OE sequencing requirement](https://www.ti.com/lit/ds/symlink/tca9406.pdf#page=23). No software delay establishes isolation. Lows can still propagate during transitions. Test partial power, fast cycling, leakage and reverse current if V3 collapses first.
- R49 and R50 use 10 kΩ on the MCU side. R51 and R52 follow Vishay's 2.2 kΩ recommendation on the switched side. The two lines together draw at most 3.70 mA with both sides at 3.3 V, both lines low and 1% resistors. [First-order RC limits](https://www.ti.com/lit/an/slva689a/slva689a.pdf#page=3) at 100 kHz and 1 µs rise are 117 pF and 531 pF respectively, before the bus specification, switch capacitance and coupling impose tighter limits. Check rise and fall, the 0.40 V low-level limit, and the roughly 1.85 mA total sink requirement per line. Keep internal pulls off.
- U12 operates from 2.6 to 3.6 V. Verify local droop at C36 after switch and routing loss, including with every LED on. The [VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf#page=3) has a 1 mA maximum active current under the specified test conditions. Shut down between readings when possible.
- U13 is a [partial-power-down buffer](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) supplied by SENS. U14 [buffers](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf) microphone data and IR output toward the MCU. Verify startup and falling-rail behavior with all signal states.

### Loads and charging

- Keep critical status on the LCD even when RGB is absent. [Kingbright V.7B](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf#page=2) lists 2.65 V typical and 3.1 V maximum for blue and green at 2 mA. R42–44 are 2.2 kΩ. At 3.3 V and 1% low resistance, each channel draws at most 1.52 mA even with zero forward drop. Use high drive for sinking and check the [GPIO budget](../power.md#simultaneous-operation). Bench-check visibility at lower current. The audit verifies each D4 cathode through its resistor to the active-low GPIO.
- Q3 and Q4 default off. Use 1%, 100 mW minimum R38/R39 for first tests. A shorted emitter dissipates up to 65.1 or 16.2 mW respectively in its resistor. Check derating and enclosure temperature. Even assuming zero forward drop at 3.3 V, the series paths stay under 20 and 5 mA respectively. **Expect lower brightness and range.** At 3 V and a hypothetical 2.66 V white LED drop, 680 Ω gives only 0.50 mA. The [5 mA allowance](../power.md) is a stress budget. Verify optical safety and temperature at continuous drive.
- [PUI SMTB-0940-T-3V-R](https://puiaudio.com/file/specs-SMTB-0940-T-3V-R.pdf) is an externally driven piezo. Its 12 nF ±30% capacitance is specified at 100 Hz. With 3.3 V, 1% R45 and the high capacitance corner, the RC model gives an initial step up to 3.33 mA and a time constant up to 15.76 µs. Resonance can change the current at 4 kHz. Verify GPIO drive, voltage at BZ1, acoustic output at the caseback and behavior under stuck DC. Measure bare, enclosed and against a wrist surrogate.
- Check the [USB4135 and protection chain](../power.md#everyday-charging) on a battery simulator. The [TPS259474L](https://www.ti.com/lit/ds/symlink/tps25947.pdf) three-resistor ladder gives 5.17–5.39 V static rising trips in the tolerance screen. Verify connector polarity, protection response, ESD, slew and attach current before using a pack. U4.15 has a 5.5 V absolute maximum.
- C43 bypasses U3 OUT. Include C43 and C44 [charge redistribution](../power.md#input-transients) after U3 opens. [U17](../power.md#charge-branch-protection) connects VSAFE to VLIM and latches off on sustained overload. R14 sets the limit. R17 at 4.30 Ω feeds VIN5 and polarized C13 from VLIM. R18 at 1.50 kΩ programs 33.33 mA nominal wired charging. Test delayed startup, marginal cables, partial shorts, reverse discharge, replug and thermal behavior. U17 cannot isolate a short on its own supply. A downstream fault below the trip threshold can still dissipate about 1.06 W locally.
- [AEM13920](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=10) tables 1–3 and 12–14 set SRC1 to 80% MPPT, STO to nominal 4.13 V cutoff and internal buck off. The diagram grounds unused source inputs and leaves unused source configuration pins open per example 3 text. Ground both the exposed pad and pin 36. The [TPS3840PL33](https://www.ti.com/lit/ds/symlink/tps3840.pdf) controls [TPS63900](https://www.ti.com/lit/ds/symlink/tps63900.pdf) EN directly. Qualify the actual charge profile, NTC and independent pack protection. Test recovery under a depleted pack and sustained loads.

The [simultaneous-use requirement](../power.md#simultaneous-operation) applies across the supported battery range. Exercise CPU and BLE, all emitters, sensors, sound, the display and switched-load transients together. Check the local rails, ground shifts, reset behavior, pack current and temperatures under USB, solar and battery power. The load model gives no credit for app-managed sequencing.

## Physical handoff

Look through the display with +Y toward twelve o’clock. In the electrical coordinate frame the board center is (1.00, 1.00) mm. The lower left and upper right limits are (−21.95, −14.70) and (23.95, 16.70) mm. KiCad uses `(100 + x, 100 − y)` mm. Mirror the horizontal order below when looking directly at the rear.

| Rear contacts | Y (mm) | Increasing X in front view |
| --- | ---: | --- |
| TP1–7 | 11.88 | SWDCLK, SWDIO, GND, RESET, VTREF, GND, AUX1 |
| TP8–14 | 13.15 | AUX2, AUX3, AUX4, AUX5, AUX6, GND, VMON |

Both rows start at X = −1.10 mm and use 1.27 mm pitch. VTREF and VMON each sense V3 through 1 kΩ. Keep the debugger disconnected until the target is powered. Do not inject power at any pad. AUX6 is low-frequency only. Mechanically key the fixture and qualify ESD protection for the exposed contacts.

CAD reservations locate envelopes. Verify mounted heights, connector polarity, bends, stencil openings and the [pack harness](../assembly.md#j3-and-the-pack-lead) independently. Recheck the 3.8 mm antenna strip on all six copper layers after routing changes. Validate operation bare and cased, including [solar attachment](../assembly.md#solar-assembly), acoustic paths, radio range and NFC tuning.
