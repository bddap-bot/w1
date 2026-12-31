# D2 Direct · Bench assembly

**Fully functional without an enclosure.** With the display and protected pack attached, the watch must boot, display a QR code, update over BLE, recover from bad firmware, charge from either input and expose all supported I/O. The enclosure protects the watch and carries the strap. No electrical connection may depend on pressure from it. Use the bare version for dry bench tests only.

**Fabrication hold.** The [LCD cable path](display.md#rear-cable-clearance) has a clearance check in the board build. Confirm the complete insertion stroke, actuator travel and final seating on an inert sample. The D2 solids represent space claims. The [electrical study](electrical/README.md) includes a draft schematic and a [routed trial board](electrical/board.md). The layout, stencil, BOM and pack still need qualification.

All dimensions below are in mm. Look through the display with twelve up. X increases toward three and Y toward twelve. The Fit Lab origin is the board reference for both glass and slot. The PCB and case are centered at (+1, +1). The board spans X −21.95 to +23.95 and Y −14.70 to +16.70, with 0.80 corner radii. Its front is at Z = 0 and rear at Z = −0.80.

## Separate factory work from final assembly

1. Have the factory populate the board, including the coil, switches, flex socket and keyed battery socket. Fit the solar cell last under the process below. Test power, radio and recovery before fitting the pack.
2. With power disconnected, thread and seat the [LCD tail](display.md#last-130-mm-of-insertion) before bonding the glass. Verify the complete insertion path on an inert coupon first. Register the two adhesive edge pads to the PCB at X = −5.40 and Y = ±12.50. Seat the glass with its tail edge at X = +9.40 and centreline at Y = 0. Check the actual flex exit relative to the slot before bonding. Verify pin 1, the bend, the latch and the display on fixture power before covering the socket.
3. Bond an insulating sheet on five nonconductive supports clear of the parts. Two adhesive strips retain the protected pouch. Plug in the keyed four-wire lead. Keep strain off the pouch, leave room for expansion and verify the lead can come out without prying against the cell. Have the factory supply pre-cut, indexed adhesive parts or complete the stack.
4. Verify bare operation. Buttons have exposed switch stems. The underside test pads remain accessible with the battery installed. The optional shell adds button caps and a cover. No owner soldering or wound wire is required by the design.

The model checks contact on both faces of the pads and supports, clearance for 0.75 of pack growth, each exposed switch stem and both rows of test pads. Use the [inert fixture study](electrical/fixture.md) to check registration before the pack and insulating sheet go on. Sheet stiffness, adhesive aging, board flex and latch access need physical parts.

### Insulating sheet supports

Use the front-view PCB datum even when working on the rear. The five insulating feet are 2.55 mm tall, 1.55 mm along Y, with 0.15 mm corner radii. Center the narrower 1.20 mm foot between C2 and C4 at (−9.50, 2.05). The four 1.55 mm square feet are centered at (−2.23, −8.50), (−0.08, 9.12), (8.15, 9.30) and (11.15, −7.55). Use an indexed carrier. Keep the adhesive within the approved bond area.

[The layout check](electrical/board.py) projects the five actual CAD feet, squares off the corners and adds 0.15 mm in each direction to each footprint. This is a trial total allowance for registration, size and adhesive spread at each edge. Compare with the nominal sheet outline, all fixed rear lands and the [moving package envelopes](electrical/board.md#assembly-spacing). See `assembly_spacing.supports` in `layout.json` for the remaining gaps. The check cannot establish bond strength. On an inert sample measure the feet, squeeze-out and registration including sheet rotation. Verify full contact on both ends, and inspect around the crystal and radio under magnification. Test the reduced area at the narrow foot, pack retention and deflection under load before approving the stack.

### J3 and the pack lead

**Pack connection on hold.** Use only the four-contact harness below. The sensor needs two dedicated conductors all the way to the board. Verify [isolation and partial contact behavior](power.md#battery-contact-sequencing) before mating. A pack-side return shared with protection negative defeats this design.

Use the top-entry [JST SUH header and crimp system, pp. 1–2](https://www.jst-mfg.com/product/pdf/eng/eSUH.pdf). The trial assembly specifies [BM04B-SURS-TF(LF)(SN)](https://www.lcsc.com/product-detail/C495551.html) fitted on the board and a protected pack supplied with a plain [SUHR-04V-S housing](https://www.digikey.com/en/products/detail/jst-sales-america-inc/SUHR-04V-S/7897587) and four [SSUH-003T-P0.15 contacts](https://www.digikey.com/en/products/detail/jst-sales-america-inc/SSUH-003T-P0-15/7423918) already crimped. Specify AWG 28 stranded wire, insulation OD 0.50–0.60. JST rates this pairing at 1 A with AWG 28, 30 V AC/DC. Those connector ratings do not determine the pack's charge or discharge limits. The protruding SUHR-04V-S-B and the horizontal SM04B header need different clearance checks.

W1 specifies this harness. **Matching housings can be wired in reverse.** Keep twelve up, with the header on the rear, contact tails toward the display slot and board anchors toward the buttons. The [JST SUR drawing of the common top-entry header, p. 2](https://www.jst-mfg.com/product/pdf/eng/eSUR.pdf#page=2) identifies circuit 1 on the left when facing the solder tails. The [C495551 CAD pad order](https://easyeda.com/api/products/C495551/components?version=6.5.22) agrees. Before applying insulation, check the rear silk triangle beside the circuit 1 solder tail and the power marks beside 2 (+) and 4 (−). Use the triangle on the crimp housing to identify circuit 1. Verify the actual first article against the keyed pair and signed pack drawing.

| Contact | Through-display Y | Connection |
| --- | --- | --- |
| 1, toward six | −5.05 | Thermistor return, grounded on PCB only |
| 2 | −4.25 | STO to protected positive |
| 3 | −3.45 | TH_MON to bonded 10 kΩ NTC, [3950 K curve](power.md#pack-temperature-screening) |
| 4, toward twelve | −2.65 | Ground to protected negative |

Require a supplier fixture check on the **unplugged harness** against approved limits. Require the supplier’s 10 and 25 °C sensor checks and traceability before accepting the harness. Confirm positive single-cell voltage from 2 to 4 and the thermistor response between 1 and 3. Verify isolation of both sensor wires from both pack terminals. Pins 1 and 4 are common on the PCB, so testing with the plug installed cannot detect a pack-side tie. Reject a missing, reversed, bypassed or unidentified protection path.

Review the contact states, short-circuit protection and bounce on a current-limited simulator before a cell trial. At 160 mA, the two 50 mΩ power contacts after environmental testing alone would cost 16 mV round trip. The isolated pair keeps that pack return drop out of the sensor wiring. Check PCB ground differences and temperature trips under load and charge.

JST gives 4.15 mated height above the rear PCB face, leaving 3.75 to the caseback. [JST handling precautions, pp. 1–2](https://www.jst-mfg.com/precaution/eP-Handling.pdf#page=2) call for slack to keep mechanical loads off the contacts. The trial cable leaves the plug straight for 0.40 and turns toward three o’clock on a 1.85 center radius. Four concentric returns below the buttons bring it back to the pack. The modeled free lengths for pins 1–4 are 21.45, 18.93, 16.42 and 13.91. At the pack edge the sensor return is nearest twelve. The leads arrive at Y = +3.45, +2.65, +1.85 and +1.05 in pin order. Confirm this order and the protection board layout on the pack drawing. These are nominal paths, not wire cut lengths.

Reserve a 2.0 × 3.6 × 1.2 insulated strain relief anchored on the protected pack end. Both pack retention and cable support must work without the shell. The leads have 2.25 clearance to the wall and 1.20 to the back. The relief has 0.90 to the back. For example, allowing 0.20 wall error, 0.40 board float and 0.25 lead error leaves 1.40 at the wall. The supplier must confirm the housing exit offset, preforming capability, minimum bend, slack, anchorage and tolerance stack. Reject any design that loads the pouch seal or requires the back to hold the wires in place.

CAD checks a straight housing sweep with the back removed. Test dynamic wire motion, tool access, housing extraction and resistance to snagging on an unpowered dummy first. Repeat with the pack growth allowance and exercise the buttons. Inspect for rubbing, crimp loads, pinching and seal stress. Never lift the plug by its wires or pry against the pouch.

## Split shell and tolerance tests

The [inert enclosure kit](enclosure.md) tests assembly order with printed substitutes. The general Fit Lab model shows the outer wall as a single envelope. `D2-inert.step` in the enclosure kit shows the actual split at Z = −1.90, cap ears and support ledges. With screen up, the USB nose prevents lowering the board straight through an intact front rim. The strap pockets obstruct rear loading. Open the bezel, drop the board into the tray, insert the buttons and install the bezel last. Tray and bezel sweeps include the button ears and USB nose. The back bears on the rim. There are no rear posts loading the PCB.

The pads retain the LCD from below, with 1.575 nominal air above it. The [fit calculation](enclosure.py) leaves 0.965 after a 0.20 depth error, 0.10 thick-board error, 0.10 window deflection, 0.10 pad allowance and 0.11 of extra glass. The last value uses the older [display tolerance](display.md#glass-flex-and-seat) as a screening assumption. Verify actual edges and stops. Adhesion and glass loads during drops remain open.

The pack and insulation are centered at (+0.10, 0). The pouch has a nominal 0.975 gap to the six o’clock strap pocket wall, leaving 0.225 in the example budget. The fixture remains accessible above the insulation's upper edge.

The [Hirose FH34SRJ drawing](https://www.hirose.com/en/product/p/CL0580-1251-5-50) EDC-159714-50-08, sheet 1 detail Q, places the nominal 0.30 tongue 0.35 above the board and 1.30 into the connector. The folded tail centre is at Z = −1.30 and J1 centre at X ≈ −0.145 in Fit Lab coordinates. See the [cable length checks](display.md#cable-length-tolerance). The clearances to adjacent power parts and latch sweep need review before layout signoff.

The example budgets add adverse dimensional errors without statistical cancellation. They do not predict yield. The loose test assembly requires temporary board centring. A 0.40 shift can exceed both cap clearances and the microphone alignment budget. Positive registration, permanent retention, non-rattling actuation and tests on physical samples are still needed.

## Solar assembly

[ANYSOLAR KXOB25-05X3F, Dec 2024, pp. 1 and 3](https://waf-e.dubudisk.com/anysolar.dubuplus.com/techsupport%40anysolar.biz/O18Ae07/DubuDisk/www/Gen3/KXOB25-05X3F%20DATA%20SHEET%20202007.pdf) supports automated placement. The supplier recommends low-temperature alloy such as Sn42/Bi58 and gives an example peaking at 220 °C with about 50 s above 175 °C. This example does not establish a universal maximum or qualify a generic oven recipe. The supplier also allows manual soldering below 260 °C for 2 s. That short local limit cannot be applied to whole-board reflow.

**Prototype preference.** Complete the normal two-sided electronics process with the panel omitted. Ask the assembler to fixture the cell and solder its two ends locally before the display, adhesive and battery go on. Verify the pad drawing, polarity, flux, paste or wire alloy, tip access, heating dwell and wetting under each end. Inspect the joints on a sacrificial sample. Factory approval is outstanding.

The [ANYSOLAR back view, p. 3](https://www.ariat-tech.nl/datasheet/d0/KXOB25-05X3F-TB.pdf#page=3) shows the marked positive and negative ends with 2 × 7.4 contacts. Orient the positive end toward twelve o’clock and check open-circuit polarity under light before fitting. D2 adds a proposed 0.60 exposed extension at each end, giving two 7.4 × 2.6 copper lands. Keep both off the ordinary stencil. Check mask coverage and via tenting beneath the middle of the panel. The model checks a vertical 0.58 access strip at each toe. A tool tilted toward the body still needs a fixture trial. The panel is 0.58 from the flex slot and 3.40 from both the top and right PCB edges. At 0.10 solder thickness, the nominal 0.90 lens gap falls to 0.60 with a maximum-height panel. The [combined allowances](enclosure.md) leave 0.15 after including another 0.05 solder, 0.10 PCB thickness, 0.20 print depth and 0.10 cover deflection. Measure clearance before closing.

- Protect the moisture-sensitive panel (MSL 3) during storage and handling. Follow its supplier's dry handling instructions. Keep IPA and other unapproved solvents off the film.
- [JLCPCB's standard service](https://jlcpcb.com/help/article/medium-low-temperature-solder-paste-service) specifies one paste per order. Neither a mixed-paste run nor a separate local attachment service has been confirmed. Do not choose a common paste from peak temperature alone. Check the profile against every package, finish, reflow count and mechanical load, especially USB-C.
- If local fitting is unavailable, request a separately qualified panel-only low-temperature process. Have the assembler instrument both panel ends and the adjacent board during a trial. Reject blistering, delamination, poor wetting, polarity errors and changes in output under repeatable light and load. Check USB-C and radio operation again. A USB-only build could be quoted separately after reviewing the unused harvester input. It would omit a requested function.

## Front and side openings

| Item | D2 approach | Verification still needed |
| --- | --- | --- |
| Ambient light | [Vishay VEML3328](https://www.vishay.com/docs/84968/veml3328.pdf) on switched 3 V I²C with a 100 nF bypass. Includes clear, RGB and IR channels. | Check land pattern, supply transients, offset, glare, daylight saturation and readings with each LED channel on. |
| RGB | [Kingbright APHF1608LSEEQBDZGKC](https://www.kingbrightusa.com/images/catalog/SPEC/APHF1608LSEEQBDZGKC.pdf), 19.35 from the light sensor. Each color has a 2.2 kΩ series resistor (R42–R44). | Measure at the lowest rail voltage. Blue and green may be dim. Keep critical status readable on the LCD. |
| Microphone | [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf) PDM candidate. Rear microphone with a [front sound path](#microphone). | Confirm production availability. Check the acoustic seal around the front passage, alignment, dust protection and sounder feedback. |
| Pressure and sound | LPS22HBTR pressure sensor at the top vent. The [piezo](#piezo-sounder) vents above the right buttons. | Check pressure response, volume, coupling and electrical load. |
| Motion and compass | Remain on the rear. Neither needs a view of the outside. | Calibrate with pack and strap attached. Check errors during charging, speaker drive and NFC. |

A central 0.40 diameter beam widening by 20° on each side clears the nominal surrounding parts up to the window for the RGB LED and ambient sensor. This geometry test says nothing about lens transmission or detector response. Validate bare and cased under the same light. The normal operation test includes simultaneous light measurement and LED drive.

## Piezo sounder

Mount BZ1 on the rear at (18.87, 11.15). Viewed from the rear with twelve up, rotate the [PUI SMTB-0940-T-3V-R top view, p. 3](https://api.puiaudio.com/filename/SMTB-0940-T-3V-R.pdf#page=3) 90° counterclockwise. The Ø0.5 sound hole then faces the back near the upper right corner **in through-display coordinates**. Its location at (21.87, 14.15) is an estimate. The drawing does not locate its center. Keep the air path to the right wall opening clear. Check output at 4 kHz with the case off, then with the case on against a wrist surrogate.

The 4.40 × 2.10 lands are centered at X = 18.87 and Y = 7.20 (PIEZO) and 15.10 (GND). The upper land stops 0.55 short of the board edge. Centered on a land, each nominal 3.40 wide contact leaves 0.50 of copper on either side. The nominal 6.40 contact gap against a 5.80 land gap leaves 0.30 at each heel. Verify solder coverage and registration with the assembler.

The maximum 9.30 square body, 2.30 tall plus 0.10 for solder, clears the PCB edge by 0.430. The 0.80 corner radius keeps material under the sounder without moving its lands. The fit check expands that square for ±0.10 per placement axis and ±0.25° yaw, checks containment and measures distance to every routed edge. Allowing 0.20 inward contour error leaves 0.109. The design check requires at least 0.10 after these allowances. Treat those limits as assumptions until the fabricator and assembler confirm them. Reject larger errors or panel breakaway features in this area pending a fresh check.

Check the joints separately. The maximum body comes within 0.20 of the IR anode land. The drawing's general ±0.50 tolerance applied to the contact gap would reduce the centered heel margin to 0.05 before placement. Inspect heel wetting, rotation and contact registration on both ends.

## Microphone

Keep the inlet on the front. The bottom port of the rear microphone faces a 0.60 diameter hole through the 0.80 board. With the optional shell on, sound travels through a 1.20 hole in the 0.60 clear cover and a 0.90 bore in a soft gasket that spans the 2.80 gap. Bond the gasket to the cover so it comes off with the shell. Leave the PCB port open on a bare assembly.

The [ICS-43434](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/ds-000069-ics-43434-v1.2.pdf#page=13) needs 64 serial clocks per stereo frame. The [nRF52840 I²S master](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/i2s.html) generates two sample widths per frame and tops out at 24 bits per sample. D2 instead uses the native PDM peripheral with a [SPH0641LU4H-1](https://www.mouser.com/catalog/specsheets/know-s-a0010889928-1.pdf#page=9). This keeps the 3.50 × 2.65 nominal package, 0.71 port offset and 1.10 height allowance. The electrical pads change. Check the ±0.10 body tolerances, reflow height and the clock and data edges at the microphone.

The package port is Ø0.325 ±0.05. CAD uses the maximum Ø0.375, leaving 0.1125 radial clearance inside the proposed board bore. Treat this as the total allowable offset for the whole opening to remain visible at nominal drill size. A small drill reduces the allowance by half its diameter error. The drawing's general ±0.15 tolerance alone cannot establish full registration. Check the assembled port and drill centres independently of the gasket. Require measured centre separation plus half the measured port diameter to be less than half the finished bore diameter, including measurement uncertainty.

The example annular ground pad has Ø1.625 outside and Ø1.025 inside. The bore leaves 0.2125 radial clearance to copper before manufacturing tolerances. Verify the drill and segmented stencil against the latest SiSonic design guide. Keep solder paste, adhesive, support posts and debris out of the acoustic path.

The 2.10 gasket has 0.70 nominal clearance to the glass, 0.35 to the solar panel and 1.365 to the folded tail. Keep the display pads under the glass. Offset between the board and gasket or between gasket and cover may be at most 0.15 before one opening starts masking the next. Check adhesive squeeze-out, drill and placement errors together. The gasket isolates the small port from the rest of the cover cavity. Its 2.80 installed height is a reservation. Determine free height and compression using real parts. For example, an accumulated 0.05 radial size loss and 0.08 radial registration error leave just 0.02 opening margin at each gasket interface. Register to the drilled hole using a fixture and verify again after compression. Compare a swept tone, speech and sounder pickup bare, cased and worn. Test an acoustic membrane before considering sweat exposure.

## Flashlight and two-way infrared

View the watch from the front. At 12 o’clock, from left to right, the IR detector, white LED and IR emitter point out through separate windows. All three mount on the back of the PCB and have a direct light path with the shell removed. No wiring, mirror or light pipe is needed.

| Part | Purpose | Test |
| --- | --- | --- |
| [OSRAM CUW Y3SH.B2](https://look.ams-osram.com/m/5575751c89d9a86b/original/CUW-Y3SH-B2.pdf) | Dimmable white light. A 680 Ω resistor sets a 5 mA fault ceiling. Actual output may be much dimmer. | Check light at 30 and 50 cm with and without the shell. Check the beam on the display side where the PCB can still shade it. |
| [Vishay VEMD2023SLX01](https://www.vishay.com/docs/83493/vemd2023slx01.pdf) and [VSOP38338](https://www.vishay.com/docs/82748/vsop383.pdf) | Receive 38 kHz burst timing for compatible remotes and short watch messages. Switch the receiver off between sessions. | Keep the photodiode connection short and shielded. The 0.23 mm² detector is smaller than Vishay’s 2 mm² recommendation for conventional remote reception. Test in sunlight, near other LEDs and after transmitting. |
| [Vishay VSMY14940](https://www.vishay.com/docs/84209/vsmy14940.pdf) | 940 nm transmission for TVs and watch replies. Programmable carrier timing with a 20 mA fault ceiling. | Test across a room and check wrist aiming with the strap on. Use alternating sends with a receive recovery interval and retries. |

Vishay [demonstrates the same receiver](https://www.vishay.com/docs/47159/ss44107364_vsop38338_vemd10940.pdf) with a [different 0.23 mm² photodiode](https://www.vishay.com/docs/84171/vemd10940f.pdf). That example justifies testing the small D1. Its narrower ±35° half-sensitivity angle and the W1 window can still limit aiming. With a known remote and then a second watch, record valid frames out of 100 at 0.3, 1 and 3 m, on axis and at ±15° and ±35° in both planes. Repeat bare and cased in room light and sunlight. Check false frames with no sender and with the flashlight, RGB and radio active. Log the minimum quiet interval after local transmission that restores reception. These are test points, not demonstrated ranges.

[Inspect the three optical paths](https://bddap-bot.github.io/w1/fit/#optics). The antenna occupies the opposite edge. The board outline is straight between the rounded corners. The following dimensions come from the package reservations in [fit.py](fit.py). A positive setback means the face is inside the PCB edge.

| Device | Fit Lab X | Optical face setback | Land envelope to edge | Clear central half-angle |
| --- | ---: | ---: | ---: | ---: |
| IR receiver | −11.15 | 0.525 | 0.525 | 35° |
| White LED | −5.30 | 0.750 | 0.550 | 18° |
| IR transmitter | +12.22 | −0.140 | 1.120 | 9° |

The IR checks target the manufacturer's half-sensitivity and half-intensity angles. The cone starts at the centre of each optical face. For the white LED a separate rectangular test expands from the entire 2.10 × 0.44 face at 4° on each side. Check the short remaining distance to the board at the top of this opening. The model also tests all four combinations of ±0.40 lateral and ±0.20 vertical offsets of each central cone relative to its opening. The narrowest wall between adjacent openings is 0.90. The transmitter window tracks the lens. The pressure vent sits 0.35 toward the lamp from the sensor center. Verify the pressure response with the frame installed. These offsets exclude tilt, longitudinal movement and package tolerance. The 0.14 transmitter lens overhang requires protection in handling, panelization and case assembly.

These are geometric checks of nominal parts. Confirm the actual die positions, polarity, the OSRAM stepped stencil and both Vishay footprints before fabrication. Test divergence, light output, IR sensitivity, reflections, self-interference and range bare, cased and worn. Keep all pads and routing outside [Raytac’s 3.8 mm strip](https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=13). Check all layers and measure BLE performance in the final assembly.

Verify separate hardware current limits and default-off controls for both emitters. Include both drivers, receiver bypass, switching, and GPIO allocation in the schematic and placement review. See [simultaneous load estimates](power.md#d2-flashlight-and-infrared). Flag light readings that overlap local illumination. Test whether an opaque divider is needed between windows. Optical interference must never require applications to stagger loads for electrical stability.

## NFC experiment

Use the [Abracon AANI-CH-0029](https://abracon.com/parametric/antennas/AANI-CH-0029), a 3.2 × 2.5 × 2.0 surface-mount coil, beside reset and outside the pack footprint. Check its [drawing](https://www.mouser.com/datasheet/2/3/AANI_CH_0029-3377393.pdf) against the actual reel. The 4.5 × 3.25 × 2.5 placement check includes the two 1.5 × 2.0 pads and body tolerance. Match the two tuning capacitors. There is no antenna plug or separate loop in D2.

Connect across NFC1 and NFC2 following [Nordic's antenna guidance](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nfc.html). At 7 µH and 13.56 MHz, the first-order total differential capacitance is about 19.7 pF. Two equal shunts would each be 39.4 pF before subtracting the effects of the pins, traces and coil. Measure the mounted impedance before choosing values. Check copper clearance, matching, reader field exposure and BLE range.

Test tag read and wake with several phones, bare and cased, over the corner in both orientations. Include the final battery, active display and wrist, and check the compass for bias. Keep BLE and physical recovery independent of NFC. If useful taps prove unreliable, leave the chip and tuning parts unpopulated and omit NFC.
