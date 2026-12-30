# D2 Direct · Bench assembly

**Fully functional without an enclosure.** With the display and protected pack attached, the watch must boot, display a QR code, update over BLE, recover from bad firmware, charge from either input and expose all supported I/O. The enclosure protects the watch and carries the strap. No electrical connection may depend on pressure from it. Use the bare version for dry bench tests only.

This is a CAD feasibility study. The D2 solids represent space claims. There is no Rev D schematic, PCB routing, solder stencil, validated BOM or tested pack. All dimensions below are in mm.

## Separate factory work from final assembly

1. Have the factory populate the board, including the coil, switches, flex socket and keyed battery socket. Fit the solar cell last under the process below. Test power, radio and recovery before fitting the pack.
2. With power disconnected, insert and latch the [LCD tail](display.md) through the board slot. Seat the glass on two adhesive edge pads. Verify pin 1, the bend, the latch and the display on fixture power before covering the socket.
3. Bond an insulating sheet on five nonconductive supports clear of the parts. Two adhesive strips retain the protected pouch. Plug in the keyed three-wire lead. Keep strain off the pouch, leave room for expansion and verify the lead can come out without prying against the cell. Have the factory supply pre-cut, indexed adhesive parts or complete the stack.
4. Verify bare operation. Buttons have exposed switch stems. The underside test pads remain accessible with the battery installed. The optional shell adds button caps and a cover. No owner soldering or wound wire is required by the design.

The model checks contact on each face of the pads and supports, a 0.75 pack growth allowance, access to each switch stem and both rows of test pads. Sheet stiffness, adhesive aging, board flex, tolerance accumulation, cable sweep, connector insertion and latch tool access need physical parts. A fixture is for production test only.

## Solar assembly

[ANYSOLAR KXOB25-05X3F, Dec 2024, pp. 1 and 3](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) supports automated placement. The supplier recommends low-temperature alloy such as Sn42/Bi58 and gives an example peaking at 220 °C with about 50 s above 175 °C. This example does not establish a universal maximum or qualify a generic oven recipe. The supplier also allows manual soldering below 260 °C for 2 s. That short local limit cannot be applied to whole-board reflow.

**Prototype preference.** Complete the normal two-sided electronics process with the panel omitted. Ask the assembler to fixture the cell and solder its two ends locally before the display, adhesive and battery go on. Verify the pad drawing, polarity, flux, paste or wire alloy, tip access, heating dwell and wetting under each end. Inspect the joints on a sacrificial sample. Factory approval is outstanding.

D2 reserves two 7.4 × 2.6 contact areas based on 2 × 7.4 end pads, including a proposed 0.60 exposed extension at each end. The model checks a vertical 0.58 access strip at each toe. A tool tilted toward the body still needs a fixture trial. The panel is 0.15 from the flex slot and 0.27 from the PCB edge. With a 0.10 solder allowance the lens gap falls from 0.50 to 0.20 at maximum panel height, before cover deflection and placement errors. Resolve those margins before fabrication.

- Protect the moisture-sensitive panel (MSL 3) during storage and handling. Follow its supplier's dry handling instructions. Keep IPA and other unapproved solvents off the film.
- [JLCPCB's standard service](https://jlcpcb.com/help/article/medium-low-temperature-solder-paste-service) specifies one paste per order. Neither a mixed-paste run nor a separate local attachment service has been confirmed. The [ambient sensor guide](https://www.mouser.com/datasheet/2/678/APDS_9253_001_DS102-3498415.pdf) describes a 260 °C peak for its own process. Do not choose a common paste from peak temperature alone. Check the profile against every package, finish, reflow count and mechanical load, especially USB-C.
- If local fitting is unavailable, request a separately qualified panel-only low-temperature process. Have the assembler instrument both panel ends and the adjacent board during a trial. Reject blistering, delamination, poor wetting, polarity errors and changes in output under repeatable light and load. Check USB-C and radio operation again. A USB-only build could be quoted separately after reviewing the unused harvester input. It would omit a requested function.

## Front and side openings

| Item | D2 approach | Verification still needed |
| --- | --- | --- |
| Ambient light | [Broadcom APDS-9253-001](https://www.broadcom.com/products/optical-sensors/ambient-light-photo-sensors/apds-9253-001) on switched 3 V I²C with a 1 µF bypass. Includes RGB and IR channels. | Check land pattern, supply transients, offset, glare, daylight saturation and readings with each LED channel on. |
| RGB | [Kingbright APHF1608LSEEQBDZGKC](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf), 19.05 from the light sensor. Reserve series resistors for each color. | Measure at the lowest rail voltage. Blue and green may be dim. Keep critical status readable on the LCD. |
| Microphone | [ICS-43434](https://invensense.tdk.com/wp-content/uploads/2016/02/DS-000069-ICS-43434-v1.2.pdf) package study. Rear microphone faces a 0.50 bore through the board and 0.90 cover aperture. | Confirm stock or select a replacement. Check the acoustic seal around the front passage, alignment, dust protection and sounder feedback. |
| Pressure and sound | Pressure vent at the lower edge, sound outlet below the right buttons. | Select an actual vented sensor and 6 × 5.45 × 2.35 or smaller side outlet sounder. The Rev C 9 × 9 piezo will not fit. Check pressure response, volume, coupling and electrical load. |
| Motion and compass | Remain on the rear. Neither needs a view of the outside. | Calibrate with pack and strap attached. Check errors during charging, speaker drive and NFC. |

A central 0.40 diameter beam widening by 20° on each side clears the nominal surrounding parts up to the window for both optical devices. This geometry test says nothing about lens transmission or detector response. Validate bare and cased under the same light. The normal operation test includes simultaneous light measurement and LED drive.

## NFC experiment

Use the [Abracon AANI-CH-0029](https://abracon.com/parametric/antennas/AANI-CH-0029), a 3.2 × 2.5 × 2.0 surface-mount coil, beside reset and outside the pack footprint. Check its [drawing](https://www.mouser.com/datasheet/2/3/AANI_CH_0029-3377393.pdf) against the actual reel. The 4.5 × 3.25 × 2.5 placement check includes the two 1.5 × 2.0 pads and body tolerance. Reserve two matched tuning capacitors. There is no antenna plug or separate loop in D2.

Connect across NFC1 and NFC2 following [Nordic's antenna guidance](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nfc.html). At 7 µH and 13.56 MHz, the first-order total differential capacitance is about 19.7 pF. Two equal shunts would each be 39.4 pF before subtracting the effects of the pins, traces and coil. Measure the mounted impedance before choosing values. The Rev C 100 pF pair cannot be carried over. Check copper clearance, matching, reader field exposure and BLE range.

Test tag read and wake with several phones, bare and cased, over the corner in both orientations. Include the final battery, active display and wrist, and check the compass for bias. Keep BLE and physical recovery independent of NFC. If useful taps prove unreliable, leave the chip and tuning parts unpopulated and omit NFC.
