# W1 requirements

W1 is a compact everyday watch that its owner can reprogram on a whim and that can be ordered from a fabricator and work the first time. This file is the only statement of what the watch must be and do. Designs, studies, issues and tests cite requirements by ID. Where another document disagrees, this file wins. Anything it does not state is the designer's choice. [Left free](#left-free) lists the current design properties that are deliberately not requirements.

Each requirement names how it is checked: **A** analysis or simulation, **D** datasheet, **I** inspection of the design files or a supplier quote, **M** measurement on a built unit. A design is ready to order when every requirement passes an A, D or I check with the evidence in the repository. M checks confirm those results on the first units and must not be the first place a requirement is tested.

Items marked **open** carry a default that a later decision may change.

## Conditions

All requirements apply from −10 to +45 °C ambient, worn or on a bench, unless a requirement states otherwise.

The **usable battery range** runs from full charge down to a low-battery threshold chosen by the design. That range covers at least 80% of the pack's rated capacity.

## Wearing

- **W1 Size (open).** The cased watch, without its band, fits inside a 50 × 35 × 13.5 mm box. *I*
- **W2 Band.** It accepts an off-the-shelf band on standard spring bars. *I*
- **W3 Everyday exposure (open).** The cased watch survives sweat, rain and hand washing, equivalent to IPX4. It is not intended for swimming. Before ordering, the check is that every opening is sealed by a gasket, a membrane rated IP67 or better or a sealed component. *D, I, M*
- **W4 Static.** The cased watch survives IEC 61000-4-2 discharges of ±4 kV contact and ±8 kV air at any point a person can touch, and ±8 kV contact at the USB-C contacts. It suffers no damage, loses no stored data or time, and recovers without user action. *A, D, M*
- **W5 Safe to wear.** With any load at 30 °C ambient, no skin-contact surface exceeds 43 °C. Every light emitter is in the Exempt Group of IEC 62471. *A, D, M*

## Display and time

- **T1 Always-visible display.** A reflective display shows the time continuously with no backlight. Monochrome is enough. It is readable indoors and in direct sunlight and keeps its image while the processor sleeps. It has at least 128 × 128 pixels and an active area of at least 500 mm². Apps can redraw the full screen at least 10 times per second without ghosting. *D, I*
- **T2 Timekeeping.** After any calibration the firmware applies, the clock drifts no more than 2 s per day at 25 °C. A connected phone or laptop sets the clock. It keeps running through app faults, updates, recovery and the loss of USB power. *D, A, M*
- **T3 Battery life (open).** The default watch app updates once per minute. The radio stays off until a button press enables uploads. With no external power, a full charge lasts at least 60 days at 25 °C. *A, M*
- **T4 Reserve.** When the battery reaches the low-battery threshold, apps stop and the clock keeps running for at least 7 days. *A*

## Inputs and outputs

Apps can use every function below. Each works while the watch is cased and worn, except IO15. Neither the case nor the wrist may block it.

| ID | Function | Minimum |
| --- | --- | --- |
| **IO1** | Buttons | Three, pressable by a bare fingertip through the case, with a tactile click at 1 to 4 N. *D, I, M* |
| **IO2** | Reset | A separate control recessed so a flat fingertip cannot press it. A 1 mm probe such as a pen tip or paper clip operates it. *I* |
| **IO3** | Bluetooth LE | Keeps a connection to a phone 5 m away indoors, in line of sight, while worn. Before ordering, the check is that the layout meets every rule in the radio maker's antenna guide. *D, I, M* |
| **IO4** | NFC tag | Current Android phones and iPhones read it when held within 10 mm of a stated face of the cased watch. *A, M* |
| **IO5** | Motion | A three-axis accelerometer that can wake the processor on motion. *D* |
| **IO6** | Compass | A three-axis magnetometer. *D* |
| **IO7** | Pressure | A barometer vented to the outside air through the case. *D, I* |
| **IO8** | Ambient light | A light sensor that faces outward through the case. *D, I* |
| **IO9** | Microphone | Apps can record audio at 16 kHz or faster. The sound path through the case is no narrower than the microphone's port. *D, I* |
| **IO10** | Sound | A sounder producing at least 60 dB(A) at 10 cm through the case. Before ordering, the rated level minus the modeled case loss meets this with 3 dB to spare. *D, A, M* |
| **IO11** | Flashlight | A white LED producing at least 5 lm. *D* |
| **IO12** | Status light | An RGB LED that can be seen on the face. *D, I* |
| **IO13** | Infrared | Sends and receives 38 kHz consumer remote-control codes at a range of 3 m. Before ordering, emitter intensity and receiver sensitivity close the 3 m link. *D, A, M* |
| **IO14** | Battery state | Apps can read the battery voltage to ±50 mV and whether it is charging. *D, I* |
| **IO15** | Expansion | At least six spare GPIOs, plus the logic supply able to source 20 mA and ground, on solderable pads. *I* |

## Programming and recovery

- **P1 Enrollment and upload.** A new or reset watch shows a QR code. Scanning it lets a current Android phone or a laptop with a Chromium browser upload apps over Bluetooth LE. The host software comes with the release. No cable, programmer, soldering, account or network connection is needed. The watch accepts apps only from its enrolled owner. A 256 KiB app uploads in 60 s or less. *A, M*
- **P2 App room.** Apps run as native code and can drive every function in IO1 to IO15 and the display directly. At least 256 KiB of flash and 128 KiB of RAM are available to them. The loader may keep its own flash, configuration and charging control away from apps. *D, I*
- **P3 Safe update.** After a power loss, crash, hang or failed health confirmation, an interrupted or failing update automatically returns to the last confirmed app. *A, M*
- **P4 Recovery.** Whatever the app does, a physical control reaches protected recovery. That includes hanging, masking interrupts, reconfiguring pins, locking peripherals or draining the battery. In recovery the enrolled owner can upload an app or start a factory reset. Apps cannot modify the loader, recovery path or owner credentials. *A, M*
- **P5 Factory reset.** After a deliberate physical confirmation, the watch erases its apps and owner credentials. All earlier credentials are revoked. It generates a fresh enrollment secret from on-device entropy and shows its QR code. *A, M*
- **P6 Private first boot.** The watch generates its first enrollment secret only after delivery. Factory test and the release files never contain the secret. *A, I*
- **P7 Default app.** The watch ships with an app that tells the time and toggles the flashlight when one button is double-pressed. *A*

## Power

- **E1 Battery.** A rechargeable lithium pack with its own protection against overcharge, overdischarge, overcurrent and short circuit. It charges only within its rated temperature range. *D, I*
- **E2 Charging.** Any standard USB-C charger or port charges the watch through a C-to-C or A-to-C cable across the USB VBUS range of up to 5.5 V. A charge from empty to 90% takes no more than 4 h between 10 and 40 °C. Up to 20 V on VBUS does not damage the watch. Charging may stop. *D, A, M*
- **E3 Simultaneous operation.** Apps never need to stagger loads. Any combination of functions can start, run, toggle and stop in any order, at any rate and at any time, with or without USB power, throughout the usable battery range. This includes IO1 to IO15 with 20 mA drawn from IO15, the display, maximum radio transmit power and a fully loaded processor. Every component stays within its datasheet operating limits. No reset, brownout, display fault or data loss occurs. *A, M*
- **E4 Power events.** Power-up, power-down, brownout, USB hot-plug and battery disconnection keep every component within its ratings, including the display's power-off sequence. None of these events can damage the loader or credentials. *A, M*
- **E5 Dead battery.** A fully depleted watch boots and can be recovered on USB power without help from the installed app, even when the pack protection has tripped. *A, M*
- **E6 Any app state.** No pin or peripheral state an app can set, held indefinitely, takes any part outside its ratings. *A*

## Building

- **B1 Without an enclosure.** With the display and pack attached, the board performs every requirement above except W1 to W5 on a bench. No electrical connection depends on case pressure, a band, a jig or soldering by the owner. *I, M*
- **B2 Turnkey board.** The release files are enough to order the assembled board from one online PCB assembly service by uploading them and paying. The package includes fabrication outputs, a BOM with a manufacturer part number for every placed part and placement data with the assembler's rotations. No parts are consigned and no hand soldering is needed. Parts not placed by the assembler come from ordinary online distributors. *I*
- **B3 Sourcing.** Every part is active, not end-of-life or obsolete, and the supplier stocks at least 10 times the batch quantity at the time of ordering. *D*
- **B4 Final assembly.** Fitting the display and pack and closing the case takes no more than 30 minutes with a small screwdriver and a spring-bar tool. It uses connectors or adhesive and no soldering. If the first loader must be programmed, a commodity SWD probe does it without soldering. *I, M*
- **B5 Printable case.** The case prints on a consumer FDM printer with a 0.4 mm nozzle in PLA or PETG from the release files. Every non-printed part is an ordinary item from an online store. With ±0.2 mm print error the case closes without loading the board or display. *A, I*
- **B6 Cost (open).** A 5-unit batch costs no more than US$150 per watch for the assembled board, display, pack and case hardware, excluding shipping, tax and filament. *I*
- **B7 Margins.** A worst-case analysis covers every part at its datasheet minimum and maximum across the temperature range. Capacitors carry no more than 80% of their rated voltage. Their effective capacitance after bias, temperature and ageing is at least what the circuit needs. Currents and dissipation stay within 80% of absolute maximum ratings. Every pin stays within its recommended operating range. *A, I*
- **B8 Checked files.** The board passes the assembler's DFM check and its own ERC and DRC. Every footprint, pin 1 and rotation is checked against the manufacturer's drawing and the assembler's preview. *I*
- **B9 Test access.** SWD, reset and every power rail are on pads that can be reached with the display and pack fitted. *I*

## Left free

The following D2 properties are choices, not requirements. A re-layout can change any of them if the design still meets the requirements above.

- The nRF52840, the Raytac module and its antenna position at 6 o'clock
- The Sharp LS013B7DH03 itself, its LCD connector and glass bonding. More pixels or a reflective color panel are allowed.
- The solar strip and harvester. Solar is not required; see open item 4
- The pack's capacity, size, connector and thermistor wiring, plus the charger, regulator, load switches and 3 V rail voltage
- The board size, layer count, one- or two-sided assembly and board shape
- The positions of all parts: the reset on the left, keys on the right, optics at 12 o'clock and sensors on the face
- The recovery and enrollment gestures and timings, the 400 ms double press, two-slot flash layout and update protocol
- USB data lines, which are not used
- A digital or analog microphone, the I²C bus split, individual sensor and sounder parts and the NFC coil
- The enclosure construction, fasteners, lens and the earlier rule relating body size to display and solar size. W1 replaces that rule.
- Whether the assembler or a one-time SWD step installs the first loader (B4)
- Fit Lab, the virtual watch, the four-color model and the generator structure

## Open items

Each item uses its default until it is decided.

1. **W1 size.** The default ceiling is 50 × 35 × 13.5 mm, about D2's cased size. A smaller ceiling is possible.
2. **T3 battery life.** The default is at least 60 days per charge on the watch face.
3. **W3 water.** The default is sweat and splash resistance equivalent to IPX4. Swimming is excluded.
4. **Solar.** The default is not required. It takes face area and adds a second charging path for little indoor energy.
5. **B6 cost.** The default is US$150 per watch for a 5-unit batch.
