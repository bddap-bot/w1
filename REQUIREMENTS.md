# W1 requirements

W1 is a compact everyday watch that its owner can reprogram on a whim. It can be ordered by uploading files and works the first time, with no hardware revision.

This file is the only statement of what the watch must be and do. Other documents cite it by ID. If another document disagrees, this file wins. Anything not stated here is the designer's choice, and [Left free](#left-free) lists the D2 properties deliberately not held.

## How to use it

**Checks.** Each requirement names its evidence: **A** analysis or simulation, **D** datasheet, **I** inspection of the design, files or a supplier quote, **M** measurement on a built watch.

**Ready to order.** Order the board when every requirement passes its A, D and I checks, with the evidence in the repository. Those checks cannot wait for a sample or prototype. Firmware and the printed case may be finished after ordering. Before ordering, show that the hardware supports every requirement they serve and that a modeled case fits the assembled board, display, pack and openings. M checks confirm the result on the first watches.

**Choosing between designs.** When several designs pass, prefer in this order: the surest to work first time, the soonest to arrive, the smallest, the longest running, the cheapest.

**Conditions.** Requirements hold from 0 to 45 °C ambient unless stated otherwise. The **usable battery range** runs from full charge to a low-battery cutoff that the design chooses. It contains at least 80% of the pack's rated capacity at 25 °C and its maker's standard discharge rate. In the cold the watch may reach cutoff sooner. Charging may slow or pause near the pack's temperature limits.

**Open** marks a default that is in force and may still change. See [Open items](#open-items).

## Wearing

- **W1 Size.** Cased, with controls and without a band, the watch fits a box with no side over 50 mm, at most 13.5 mm thick and at most 23 cm³ in volume. *I*
- **W2 Band.** It takes an off-the-shelf watch band, which can be changed without glue. *I*
- **W3 Weather.** The cased watch tolerates sweat, rain and hand washing. Every opening in the case has a seal or membrane, or exposes only a part rated for it. After 20 seconds under a running tap, with nothing plugged in, it works and is dry inside. Swimming is excluded. *D, I, M*
- **W4 Static.** Everyday static discharge to the cased watch or its USB port does no lasting damage. At worst the watch restarts by itself. Every conductor that a finger, or a spark through an opening, can reach is grounded or has a clamp rated for IEC 61000-4-2 at 8 kV air and 4 kV contact, placed at the entry point as its maker directs. *D, I*
- **W5 Safe on skin.** In 30 °C air with any load or while charging, no surface that touches skin exceeds 43 °C. Light emitters are in the exempt or low-risk group of IEC 62471. *A, D, M*

## Display and time

- **T1 Display.** A reflective display shows the time continuously without a backlight and holds its image while the processor sleeps. Monochrome is enough. It has at least 128 × 128 pixels and 500 mm² of active area. Apps can redraw all of it 10 times per second. *D, I*
- **T2 Timekeeping.** The clock drifts at most 2 s per day at 25 °C after any calibration. It keeps time through app updates, crashes and rollbacks. A phone or laptop can set it. *A, D, M*
- **T3 Battery life.** With the default app showing the time to the minute and no radio link, a full charge lasts at least 60 days at 25 °C. *A, M*

## Inputs and outputs

Apps can use every function below. IO1 to IO14 work with the watch cased and worn.

| ID | Function | Minimum | Check |
| --- | --- | --- | --- |
| **IO1** | Buttons | Three, each with a tactile click and pressed through the case with a bare fingertip | D, I, M |
| **IO2** | Recovery control | Reachable with the case closed. Wearing the watch or pressing one button by accident does not trigger it. It may be a separate control or a long press or chord handled by hardware | I, M |
| **IO3** | Bluetooth LE | Holds a link to a phone 5 m away in the same room. The layout follows the radio maker's antenna rules, with margin for fabrication and placement tolerance | D, I, M |
| **IO4** | NFC tag | Current Android phones and iPhones read it within 10 mm of a marked spot on the case, and no unit needs tuning after assembly. This is the only function that may be left out, and only if it cannot be shown to work before ordering. Record the reason | A, I, M |
| **IO5** | Motion | Three-axis accelerometer that can wake the processor | D |
| **IO6** | Compass | Three-axis magnetometer, placed by its maker's rules for magnets, steel and currents. Heading within 15° after calibration, with other functions idle | D, I, M |
| **IO7** | Pressure | Barometer vented to outside air | D, I |
| **IO8** | Ambient light | Light sensor that sees out through the case | D, I |
| **IO9** | Microphone | Speech from 30 cm away is intelligible in a 16 kHz recording made on the cased watch | D, I, M |
| **IO10** | Sound | At least 55 dB(A) at 10 cm from the cased watch | A, D, M |
| **IO11** | Flashlight | White light of at least 5 lux on axis at 50 cm, steady for 10 minutes | A, D, M |
| **IO12** | Status light | RGB light visible from the front | D, I |
| **IO13** | Infrared | Sends 38 kHz remote-control codes to an ordinary receiver 3 m away and receives them from an ordinary remote 1 m away, both on axis | A, D, M |
| **IO14** | Battery state | Battery voltage within 50 mV, and whether it is charging | A, D |
| **IO15** | Expansion | With the case off, at least four spare GPIOs, logic supply and ground on labelled pads | I |

## Programming and recovery

- **P1 Upload.** A new or reset watch shows a QR code. Scanning it enrolls an owner, who can then upload apps over Bluetooth LE from an Android phone or a laptop, using software in the release. No cable, programmer, account or network is needed. Only the enrolled owner can upload. A 256 KiB app takes at most 60 s. *A, M*
- **P2 Room for apps.** Apps are native code with at least 256 KiB of flash and 128 KiB of RAM. They can use the display and every function in the table. The bootloader may keep its own storage and the safety controls to itself. *D, I*
- **P3 Safe update.** If an update is interrupted, crashes, hangs or fails its health check, the watch returns to the last confirmed app by itself. *A, M*
- **P4 Recovery.** IO2 reaches recovery whatever the installed app has done, including hanging, reconfiguring every pin and draining the battery. There the owner can upload an app or start a factory reset. No app can alter the bootloader, recovery or the owner's credentials. *A, M*
- **P5 Factory reset.** After a deliberate physical confirmation the watch erases its apps, revokes every earlier credential, generates a new secret on the watch and shows its QR code. *A, M*
- **P6 Private first boot.** The first secret is generated on the watch too, after the bootloader is installed. No secret exists in the release files or at the factory. *A, I*
- **P7 Default app.** The release includes an app that shows the time and toggles the flashlight when one button is double-pressed. *A, M*

## Power

- **E1 Battery.** A rechargeable lithium pack with its own protection against overcharge, overdischarge and short circuit. The watch charges it only within its maker's voltage, current and temperature limits. *A, D, I*
- **E2 Charging.** Any compliant USB-C charger or port charges it, with a C-to-C or A-to-C cable. Empty to 90% takes at most 4 hours at 25 °C. *A, D, M*
- **E3 Everything at once.** Apps never stagger loads to keep the watch stable. Any combination of functions can start, run and stop in any order, with the processor busy and the radio at the highest power the firmware allows, on battery anywhere in the usable range or on USB. Nothing resets, misdisplays or loses data, and every part stays within its recommended operating conditions. External loads on IO15 are excluded. *A, M*
- **E4 Losing and gaining power.** Plugging and unplugging USB, disconnecting the pack and draining it flat keep every part within its absolute maximum ratings and cannot corrupt the bootloader or the owner's credentials. When the watch shuts itself down it follows the display maker's power-off sequence. *A, M*
- **E5 Flat battery.** On USB power a fully drained watch starts and reaches recovery, even if the pack's protection has tripped. *A, M*
- **E6 Any app.** No app can damage the watch. Any light, sounder or other load left fully on, and any processor pin held high or low, does no lasting damage and stays within W5. No app can make the charger exceed the pack's limits. *A*

## Building

- **B1 Works without a case.** With only the display and pack attached, the board starts, charges, can be programmed and recovered, and runs every function at once. No electrical connection relies on the case, a band or a jig. Limits stated for the cased watch are judged cased. *I, M*
- **B2 Upload and pay.** One mainstream online service fabricates and assembles the board from the release files within its standard published capabilities. The files are its fabrication, BOM and placement formats, with a manufacturer part number for every placed part. Nothing is consigned. *I*
- **B3 Parts on hand.** On the day of ordering, the service can supply every part it places for three times an order of five boards. Everything else is in stock at ordinary online stores. No part is discontinued unless a drop-in replacement is named. The quoted time, including sourcing parts, is at most 15 working days before shipping. *I*
- **B4 Final assembly (open).** The board arrives assembled. Its owner plugs in the display and pack and closes the case in at most 30 minutes with ordinary hand tools and the release instructions, without soldering. *I, M*
- **B5 Printed case.** The case prints on a home FDM printer with a 0.4 mm nozzle in PLA or PETG. Anything else it needs comes from an ordinary online store. At ±0.2 mm print error it still closes, nothing rigid presses on the pack, and only soft material touches the display glass except where its maker allows support. *A, I, M*
- **B6 Cost.** Five complete watches cost at most US$200 each, before shipping and tax. *I*
- **B7 Margins.** Supply, logic-level, timing, charging and heat calculations pass at datasheet limits across the temperature range. Where a maker publishes no limit, use the typical value with a stated allowance. Battery life, sound, light and radio range may use typical values with 25% to spare. Capacitors see at most 80% of rated voltage and still have the capacitance the circuit needs after bias, tolerance and ageing. *A*
- **B8 Checked files.** ERC, DRC and the assembly service's published rules pass. Someone or something other than the author or generator checks each part's footprint, pin numbers, pin functions and connections against its datasheet. Every position and rotation is right in the service's own preview of the uploaded files. *I*
- **B9 Bootloader and bring-up.** The board need not arrive programmed. Its owner can install the bootloader, and reinstall it if it is ever damaged, in 10 minutes without soldering. One documented procedure covers both and needs at most one tool that costs under US$50. Any route that does this passes, such as USB or a debug probe on a connector, clip or keyed pads. The assembler may also program it first. The release includes a test image that exercises every function and reports each result. Power rails and reset have labelled test points. *I, M*

## Left free

The following are properties of D2 that a new layout may change, as long as the requirements above still pass.

- The processor, radio module and antenna position
- The display model, its connector, its mounting and the cable path through the board
- Solar power and its harvester (open)
- Pack capacity, shape, connector and thermistor wiring
- The charger, converter, supervisor, load switches, rail voltages and USB input protection. Surviving a faulty charger that puts more than 5.5 V on the port is not required
- Board size, outline, thickness, layer count and one- or two-sided assembly. W1 limits only the cased watch, in any proportions
- Where everything goes: optics at 12 o'clock, radio at 6, reset on the left, keys on the right, sensors on the face
- The separate recessed reset button, the recovery and wipe gestures, and the 400 ms double press
- The two-slot flash layout, update protocol, signing scheme and host software
- The six spare GPIOs. IO15 asks for four
- USB data lines, which D2 leaves unconnected
- Individual sensors, sounder, microphone type, NFC coil, light sources and bus arrangement
- Keeping the clock running after the low-battery cutoff
- The case construction, fasteners, window and colors, and the earlier rule that tied body size to the display plus solar panel
- The assembly service. [MANUFACTURING.md](MANUFACTURING.md) records the current choice and its rules, which B2 and B8 are checked against. Its stackup and sidedness are suggestions
- The generators, Fit Lab, virtual watch and printed model

## Open items

Each default is in force until it is decided otherwise.

1. **Solar.** Default: leave it out. It takes face area and adds a second charging path, and it is not needed to meet T3.
2. **Final assembly (B4).** Default: the owner attaches the display and pack and closes the case. Having the assembly service do it would add time, cost and lithium shipping limits.
