# D2 electrical study

**Unbuilt.** The [partial layout](board.md) includes the display interface, module, switched sensor bus, solar contacts, edge optics, microphone, switches, fixture contacts, fiducials and trial routes. The [BOM audit](bom.md) separates missing parts from placed ones. The power system and several interfaces still need land patterns. Manufacturer drawings and capacitor derating must be checked before signoff. The [power](../power.md), [assembly](../assembly.md) and [physical review](../review.md) gates remain open.

From the repository root, with the [build dependencies](../../../RELEASING.md) installed, run the following.

```sh
python3 studies/W1D/fit.py
python3 studies/W1D/electrical/check.py --kicad
python3 studies/W1D/electrical/board.py --kicad
python3 studies/W1D/electrical/bom.py
```

Open `dist/W1D/electrical/W1D-Schematic.pdf` or the corresponding KiCad project. Matching labels connect across the sheet. A cross marks an intentional open, including internal high straps on U4. Use `design.json` for net membership, pad names, sensor addresses, peripheral allocation and CAD reservations. `checks.json` records the scope of the run. Omit `--kicad` to build the schematic sources and run the Python checks without the PDF, KiCad ERC or XML round trip.

[design.py](design.py) specifies the circuit. [pins.csv](pins.csv) supplies both U1 and the [Rust BSP](../../../firmware/bsp). Preserve pad order and leave unused nets as `-`. [check.py](check.py) checks critical connections, injects wiring mistakes, checks the nominal microphone path and assigns the two rows of fixture pads. [schematic.py](schematic.py) uses embedded review symbols and compares every connected terminal exported by KiCad against the source. Many pins have passive or bidirectional types. ERC and exact readback can miss a shared wrong pin assignment. Independent symbol, footprint and net review are required.

## Firmware contract

| Function | D2 assignment and constraints |
| --- | --- |
| Radio and clock | [MDBT50Q-1MV2 §§2.5–2.6](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=16). VDD and VDDH share V3. [Ground the unused USB input on U1 pad 32](https://devzone.nordicsemi.com/f/nordic-q-a/103819/nrf52840---schematic-without-usb). Keep port VBUS separate. Reserve P0.00/01 for Y1. Verify space, loading and BLE clock accuracy. Use standard drive and ≤10 kHz on RF-restricted pads. |
| Recovery | SW1 grounds P0.18. Program both UICR reset selections during provisioning and preserve them across updates. KEY1, KEY2 and KEY3 pull low from the upper to lower right. The 1 kΩ series resistors limit contention. The recovery loader must retain control of reset, boot protection and wipe confirmation. |
| Display | SPIM2 leaves both TWIM controllers available. Use the [Sharp interface](../display.md) with EXTMODE tied high. Generate continuous 64 Hz EXTCOMIN independent of app execution while the panel is enabled. U2 drives C7. Scope the 50 ns DISP edges at the connector. Verify flex contact order and LCD power transitions. |
| Motion | TWIM0 always powered. [LIS3DH](https://www.st.com/resource/en/datasheet/lis3dh.pdf#page=9) at 0x19 with CS and SA0 high. INT1 wakes via P0.03. |
| Sensors | TWIM1 at 100 kHz initially. [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf#page=3) at 0x1E, [LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf#page=9) at 0x5C, [VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf#page=6) at 0x10 with repeated-start word reads. Enable SENS, wait for the ramp and individual startup times, check identities, then configure. |
| Microphone | [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf#page=9) on SENS. Use native PDM with SELECT low, latch data on rising edges, 1.024–2.475 MHz standard mode. Keep CLK low before power-up. Verify ≤3 ns clock edges, startup latency and round-trip timing including U13, U14 and R33. |
| Light and sound | PWM0 drives IR_TX at 38 kHz, PWM1 controls FLASH, PWM2 sinks three [common-anode channels](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf), PWM3 feeds a provisional high-impedance piezo. IR_EN powers the active-low [VSOP38338](https://www.vishay.com/docs/82748/vsop383.pdf#page=2). Ignore its output during power transitions. Scope noise and test range in daylight. |
| Cell sense | BAT_EN turns on Q2 then Q1. R23/R24 halve STO for P0.28/AIN4. Allow at least 5 ms initially for the nominal 0.5 ms RC. Verify gate timing, leakage, ADC acquisition time, accuracy and discharge after a collapse of V3. Voltage alone cannot establish safe update power. |
| NFC | Reserve P0.09/10 for NFCT. Select C5/C6 after [measuring the mounted coil](../assembly.md#nfc-experiment). |

The assignment covers hardware resources. Actual driver support varies. Preserve GPIO ownership for privileged features. Push-pull contention, raw register writes and external loads are outside the simultaneous-use model.

## Off-state and load checks

### Display reset and standby

[Sharp tables 4-1 and 4-1-1](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=16) require defined boot levels. R53, R54 and R5 pull SCLK, SI and SCS low during reset. R6 and R7 pull U2's input and EXTCOMIN low.

**Battery-life blocker.** With the display enabled at 3 V, R6 draws 30 µA continuously and R7 averages 15 µA for a 50% square wave. Verify this 45 µA overhead separately from panel consumption. Increasing R6 to 180 kΩ could allow 0.90 V from [U2's 5 µA input leakage limit](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf#page=6) alone, above its 0.89 V minimum falling threshold at 3 V. Keep 100 kΩ until lower-leakage biasing is qualified. Include MCU leakage, contamination, supply ramps, temperature and reset timing in the tests.

### Sensor power

- [TPS22918](https://www.ti.com/lit/ds/symlink/tps22918.pdf#page=14) switches U8 and U15 use 2.2 nF timing capacitors rated for at least 16 V per table 3,, pull-downs and quick discharge. Table 2 gives a typical 3.58 ms 10–90% ramp at 3.3 V. The instantaneous maximum and fast re-enable behavior need testing. The [rail model](../rail.py) screens both 1 and 2.3 V/ms using 7 and 11.5 µF banks. TI §9.2.2.2 prefers 10 times as much capacitance at the input as at the load. The 1 µF local input bypass at U8 alone falls short, and even a shared 33 µF bank provides less than that ratio. Check inrush, distribution impedance, discharge and reverse current at the switch pins.
- [Nexperia AN10441 §2](https://assets.nexperia.com/documents/application-note/AN10441.pdf#page=3) supplies the open-drain interface. [Q5 and Q6](https://assets.nexperia.com/documents/data-sheet/PMZB290UNE2.pdf#page=2) have their gates on SENS and their sources on the sensor side. With SENS discharged, both gates are low and each body diode blocks the MCU pull-up from feeding a dead sensor. This avoids the [TCA9406 OE sequencing requirement](https://www.ti.com/lit/ds/symlink/tca9406.pdf#page=23). No software delay establishes isolation. Lows can still propagate during transitions. Test partial power, fast cycling, leakage and reverse current if V3 collapses first.
- R49 and R50 use 10 kΩ on the MCU side. R51 and R52 follow Vishay's 2.2 kΩ recommendation on the switched side. The two lines together draw at most 3.70 mA with both sides at 3.3 V, both lines low and 1% resistors. [First-order RC limits](https://www.ti.com/lit/an/slva689a/slva689a.pdf#page=3) at 100 kHz and 1 µs rise are 117 pF and 531 pF respectively, before the bus specification, switch capacitance and coupling impose tighter limits. Check rise and fall, the 0.40 V low-level limit, and the roughly 1.85 mA total sink requirement per line. Keep internal pulls off.
- U12 operates from 2.6 to 3.6 V. Verify local droop at C36 after switch and routing loss, including with every LED on. The [VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf#page=3) has a 1 mA maximum active current under the specified test conditions. Shut down between readings when possible.
- U13 is a [partial-power-down buffer](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf) supplied by SENS. U14 [buffers](https://www.ti.com/lit/ds/symlink/sn74aup2g17.pdf) microphone data and IR output toward the MCU. Verify startup and falling-rail behavior with all signal states.

### Loads and charging

- Keep critical status on the LCD even when RGB is absent. [Kingbright V.7B](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf#page=2) lists 2.65 V typical and 3.1 V maximum for blue and green at 2 mA. Even the typical voltage plus 2 V across the series resistor exceeds the supply. Bench-check visibility at lower current. The audit verifies each D4 cathode through its resistor to the active-low GPIO.
- Q3 and Q4 default off. Use 1%, 100 mW minimum R38/R39 for first tests. A shorted emitter dissipates up to 65.1 or 16.2 mW respectively in its resistor. Check derating and enclosure temperature. Even assuming zero forward drop at 3.3 V, the series paths stay under 20 and 5 mA respectively. **Expect lower brightness and range.** At 3 V and a hypothetical 2.66 V white LED drop, 680 Ω gives only 0.50 mA. The [5 mA allowance](../power.md) is a stress budget. Verify optical safety and temperature at continuous drive. BZ1 needs a real low-power sounder. A tempting [5 mm magnetic type](https://shoppui.com/Asset/SMT-0540-S-R.pdf) has a 100 mA rating and would consume the whole rail budget alone.
- Verify [USB4135](https://www1.futureelectronics.com/doc/Global%20Connector%20Technology/USB4135.pdf) pin orientation, ESD and input capacitance. The [TPS259470A](https://www.ti.com/lit/ds/symlink/tps25947.pdf) divider gives roughly 5.10–5.30 V static rising trips with 0.1% resistors and ±0.1 µA leakage. Some valid chargers can trip it. Ringing, fall hysteresis, plug-in current, effective C13 and the absolute 5.5 V limit at U4 need measurement before connecting a battery.
- Place low-ESR C43 directly at U3 OUT before R17 with a short ground return. Require [more than 1 µF effective](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=61) after DC bias, temperature, tolerance and aging. [Equations 13–14](https://www.ti.com/lit/ds/symlink/tps25947.pdf#page=44) give 0.513 V/ms for C12 at 3.9 nF, or 9.75 ms to 5 V. Nominal C43 plus C13 is 51.7 µF, about 26.51 mA of capacitive ramp current. This excludes plug-side C11, PMIC loading and the brief RC transient through R17.
- [AEM13920](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=10) tables 1–3 and 12–14 set SRC1 to 80% MPPT, STO to nominal 4.13 V cutoff and internal buck off. The diagram grounds unused source inputs and leaves unused source configuration pins open per example 3 text. Ground both the exposed pad and pin 36. The [TPS3840PL33](https://www.ti.com/lit/ds/symlink/tps3840.pdf) controls [TPS63900](https://www.ti.com/lit/ds/symlink/tps63900.pdf) EN directly. Qualify the actual charge profile, NTC and independent pack protection. Test recovery under a depleted pack and sustained loads.

## Physical handoff

Use the Fit Lab coordinate frame in millimeters, origin at PCB center, looking through the front, +Y toward twelve o’clock. TP1–7 span the row nearer the center left-to-right, TP8–14 the row nearer the upper edge. Reverse the horizontal order when viewing the rear. VTREF and VMON each sense V3 via 1 kΩ. Keep the debugger disconnected until the target is powered. Do not inject power at any pad. AUX6 is low-frequency only. The rear legend marks signal identity. Mechanically key the fixture and add exposed-pad ESD protection.

CAD links locate nominal package envelopes only. Refer to the [layout notes](board.md) for the draft footprints and the separate [assembly checks](bom.md) for unresolved parts. Complete the power, charging and sound circuits, including the keyed pack socket, battery monitor, sounder and transient protection. Confirm part numbers, rated capacitors and pad orientation before ordering. Recheck the 3.8 mm antenna strip across all layers after every routing change. Validate the board bare and cased.
