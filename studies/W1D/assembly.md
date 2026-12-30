# D2 Direct · Bench assembly

**Fully functional without an enclosure.** With the display and protected pack attached, the watch must boot, display a QR code, update over BLE, recover from bad firmware, charge from either input and expose all supported I/O. The enclosure protects the watch and carries the strap. No electrical connection may depend on pressure from it. Use the bare version for dry bench tests only.

This is a CAD feasibility study. The D2 solids represent space claims. The [electrical study](electrical/README.md) includes a draft schematic. PCB routing, a solder stencil, a validated BOM and a tested pack remain open. All dimensions below are in mm.

## Separate factory work from final assembly

1. Have the factory populate the board, including the coil, switches, flex socket and keyed battery socket. Fit the solar cell last under the process below. Test power, radio and recovery before fitting the pack.
2. With power disconnected, insert and latch the [LCD tail](display.md) through the board slot. Seat the glass on two adhesive edge pads. Verify pin 1, the bend, the latch and the display on fixture power before covering the socket.
3. Bond an insulating sheet on five nonconductive supports clear of the parts. Two adhesive strips retain the protected pouch. Plug in the keyed three-wire lead. Keep strain off the pouch, leave room for expansion and verify the lead can come out without prying against the cell. Have the factory supply pre-cut, indexed adhesive parts or complete the stack.
4. Verify bare operation. Buttons have exposed switch stems. The underside test pads remain accessible with the battery installed. The optional shell adds button caps and a cover. No owner soldering or wound wire is required by the design.

The model checks contact on each face of the pads and supports, a 0.75 pack growth allowance, access to each switch stem and both rows of test pads. Sheet stiffness, adhesive aging, board flex, tolerance accumulation, cable sweep, connector insertion and latch tool access need physical parts. A fixture is for production test only.

## Solar assembly

[ANYSOLAR KXOB25-05X3F, Dec 2024, pp. 1 and 3](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) supports automated placement. The supplier recommends low-temperature alloy such as Sn42/Bi58 and gives an example peaking at 220 °C with about 50 s above 175 °C. This example does not establish a universal maximum or qualify a generic oven recipe. The supplier also allows manual soldering below 260 °C for 2 s. That short local limit cannot be applied to whole-board reflow.

**Prototype preference.** Complete the normal two-sided electronics process with the panel omitted. Ask the assembler to fixture the cell and solder its two ends locally before the display, adhesive and battery go on. Verify the pad drawing, polarity, flux, paste or wire alloy, tip access, heating dwell and wetting under each end. Inspect the joints on a sacrificial sample. Factory approval is outstanding.

D2 reserves two 7.4 × 2.6 contact areas based on 2 × 7.4 end pads, including a proposed 0.60 exposed extension at each end. The model checks a vertical 0.58 access strip at each toe. A tool tilted toward the body still needs a fixture trial. The panel is 0.92 from the flex slot and 1.40 from the PCB edge. With a 0.10 solder allowance the lens gap falls from 0.50 to 0.20 at maximum panel height, before cover deflection and placement errors. Resolve those margins before fabrication.

- Protect the moisture-sensitive panel (MSL 3) during storage and handling. Follow its supplier's dry handling instructions. Keep IPA and other unapproved solvents off the film.
- [JLCPCB's standard service](https://jlcpcb.com/help/article/medium-low-temperature-solder-paste-service) specifies one paste per order. Neither a mixed-paste run nor a separate local attachment service has been confirmed. The [ambient sensor guide](https://www.mouser.com/datasheet/2/678/APDS_9253_001_DS102-3498415.pdf) describes a 260 °C peak for its own process. Do not choose a common paste from peak temperature alone. Check the profile against every package, finish, reflow count and mechanical load, especially USB-C.
- If local fitting is unavailable, request a separately qualified panel-only low-temperature process. Have the assembler instrument both panel ends and the adjacent board during a trial. Reject blistering, delamination, poor wetting, polarity errors and changes in output under repeatable light and load. Check USB-C and radio operation again. A USB-only build could be quoted separately after reviewing the unused harvester input. It would omit a requested function.

## Front and side openings

| Item | D2 approach | Verification still needed |
| --- | --- | --- |
| Ambient light | [Broadcom APDS-9253-001](https://www.broadcom.com/products/optical-sensors/ambient-light-photo-sensors/apds-9253-001) on switched 3 V I²C with a 1 µF bypass. Includes RGB and IR channels. | Check land pattern, supply transients, offset, glare, daylight saturation and readings with each LED channel on. |
| RGB | [Kingbright APHF1608LSEEQBDZGKC](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf), 19.05 from the light sensor. Reserve series resistors for each color. | Measure at the lowest rail voltage. Blue and green may be dim. Keep critical status readable on the LCD. |
| Microphone | [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf) PDM candidate. Rear microphone with a [front sound path](#microphone). | Confirm production availability. Check the acoustic seal around the front passage, alignment, dust protection and sounder feedback. |
| Pressure and sound | Pressure vent at the lower edge, sound outlet below the right buttons. | Select an actual vented sensor and 6 × 5.45 × 2.35 or smaller side outlet sounder. The Rev C 9 × 9 piezo will not fit. Check pressure response, volume, coupling and electrical load. |
| Motion and compass | Remain on the rear. Neither needs a view of the outside. | Calibrate with pack and strap attached. Check errors during charging, speaker drive and NFC. |

A central 0.40 diameter beam widening by 20° on each side clears the nominal surrounding parts up to the window for the RGB LED and ambient sensor. This geometry test says nothing about lens transmission or detector response. Validate bare and cased under the same light. The normal operation test includes simultaneous light measurement and LED drive.

## Microphone

Keep the inlet on the front. The bottom port of the rear microphone faces a 0.60 diameter hole through the 0.80 board. With the optional shell on, sound travels through a 1.20 hole in the 0.60 clear cover and a 0.90 bore in a soft gasket that spans the 2.40 gap. Bond the gasket to the cover so it comes off with the shell. Leave the PCB port open on a bare assembly.

The [ICS-43434](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/ds-000069-ics-43434-v1.2.pdf#page=13) needs 64 serial clocks per stereo frame. The [nRF52840 I²S master](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/i2s.html) generates two sample widths per frame and tops out at 24 bits per sample. D2 instead uses the native PDM peripheral with a [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf#page=9). This keeps the 3.50 × 2.65 nominal package, 0.71 port offset and 1.10 height allowance. The electrical pads change. Check the ±0.10 body tolerances, reflow height and the clock and data edges at the microphone.

The package port is Ø0.325 ±0.05. CAD uses the maximum Ø0.375, leaving 0.1125 radial clearance inside the proposed board bore. The example annular ground pad has Ø1.625 outside and Ø1.025 inside. The bore leaves 0.2125 radial clearance to copper before manufacturing tolerances. Verify the drill and segmented stencil against the latest SiSonic design guide. Keep solder paste, adhesive, support posts and debris out of the acoustic path.

The 2.10 gasket has 0.35 nominal clearance to each of the glass and solar panel and 1.365 to the folded tail. Keep the display pads under the glass. Offset between the board and gasket or between gasket and cover may be at most 0.15 before one opening starts masking the next. Check adhesive squeeze-out, drill and placement errors together. The gasket isolates the small port from the rest of the cover cavity. Its 2.40 installed height is a reservation. Determine free height and compression using real parts. Compare a swept tone, speech and sounder pickup bare, cased and worn. Test an acoustic membrane before considering sweat exposure.

## Flashlight and two-way infrared

View the watch from the front. At 12 o’clock, from left to right, the white LED, IR detector and IR emitter point out through separate windows. All three mount on the back of the PCB and have a direct light path with the shell removed. No wiring, mirror or light pipe is needed.

| Part | Purpose | Test |
| --- | --- | --- |
| [OSRAM CUW Y3SH.B2](https://look.ams-osram.com/m/5575751c89d9a86b/original/CUW-Y3SH-B2.pdf) | Dimmable 5 mA white light. The bare LED curve suggests about 2.6 lm at room temperature. | Check light at 30 and 50 cm with and without the shell. The board shades the upper part of the beam. |
| [Vishay VEMD2023SLX01](https://www.vishay.com/docs/83493/vemd2023slx01.pdf) and [VSOP38338](https://www.vishay.com/docs/82748/vsop383.pdf) | Receive 38 kHz burst timing for compatible remotes and short watch messages. Switch the receiver off between sessions. | Keep the photodiode connection short and shielded. The 0.23 mm² detector is smaller than Vishay’s 2 mm² recommendation for conventional remote reception. Test in sunlight, near other LEDs and after transmitting. |
| [Vishay VSMY14940](https://www.vishay.com/docs/84209/vsmy14940.pdf) | 940 nm transmission for TVs and watch replies. Target 20 mA and programmable carrier timing. | Test across a room and check wrist aiming with the strap on. Use alternating sends with a receive recovery interval and retries. |

The CAD checks separate land envelopes and central cones of 3°, 15° and 9° half-angle respectively. These rays start near the lens centers. Beam transmission, receiver sensitivity and range remain unknown. Keep all pads and routing outside [Raytac’s 3.8 mm strip](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=13). Only the emitter’s plastic lens may project into the strip from this cluster. Check all layers and measure BLE performance in the final assembly.

Reserve separate hardware current limits and default-off controls for both emitters. Include both drivers, receiver bypass, switching, and GPIO allocation in the schematic and placement review. See [simultaneous load estimates](power.md#d2-flashlight-and-infrared). Flag light readings that overlap local illumination. Test whether an opaque divider is needed between windows. Optical interference must never require applications to stagger loads for electrical stability.

## NFC experiment

Use the [Abracon AANI-CH-0029](https://abracon.com/parametric/antennas/AANI-CH-0029), a 3.2 × 2.5 × 2.0 surface-mount coil, beside reset and outside the pack footprint. Check its [drawing](https://www.mouser.com/datasheet/2/3/AANI_CH_0029-3377393.pdf) against the actual reel. The 4.5 × 3.25 × 2.5 placement check includes the two 1.5 × 2.0 pads and body tolerance. Reserve two matched tuning capacitors. There is no antenna plug or separate loop in D2.

Connect across NFC1 and NFC2 following [Nordic's antenna guidance](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nfc.html). At 7 µH and 13.56 MHz, the first-order total differential capacitance is about 19.7 pF. Two equal shunts would each be 39.4 pF before subtracting the effects of the pins, traces and coil. Measure the mounted impedance before choosing values. The Rev C 100 pF pair cannot be carried over. Check copper clearance, matching, reader field exposure and BLE range.

Test tag read and wake with several phones, bare and cased, over the corner in both orientations. Include the final battery, active display and wrist, and check the compass for bias. Keep BLE and physical recovery independent of NFC. If useful taps prove unreliable, leave the chip and tuning parts unpopulated and omit NFC.
