# W1 Rev C • Engineering prototype • HOLD

Print fit samples and review the design. Do not order from these files yet. Never load the emulator images on a watch. Nothing has been submitted to a factory. No price or stock is guaranteed.

## Design decisions

This revision favors the complete I/O list and one-sided assembly. It grows from the Rev B two-layer board to four layers. The previous cost target needs a new quote. The display faces the exposed solder mask side. All 55 soldered parts face the wrist behind a screw back. Holes admit dust, sweat and static. Treat it as a dry bench prototype. No haptic motor.

Download the [release archives](https://github.com/bddap-bot/w1/releases) or follow the [build guide](../RELEASING.md). The paths here are relative to W1C after generation. Open mechanical/W1C.step for the assembly, checks/W1C-Schematic.pdf (also a standalone release file) for the schematic and pcb/W1.kicad_pro in KiCad 10 for editing. Parts use labels for connectivity. checks/PartsSide.png shows the bare assembly face. The preview uses approximate materials. The QR is a public test fixture. Rev B parts and firmware pin maps are incompatible.

## Size

The body is 41.7 × 40.7 × 9.5 mm. The layout before it, called Before here and found in commit 0174aba, was 54.0 × 51.5 × 12.6 mm. That is 54% less volume with the same circuit, radio module, display and cell.

![Before and now at one scale: face, wrist side of the board, section through the cell](before-after.png)

| Dimension, mm | Before | Now | Saved | Limit |
|---|---|---|---|---|
| Body | 54.0 × 51.5 × 12.6 | 41.7 × 40.7 × 9.5 | 12.3 × 10.8 × 3.1 | board, gap and wall below |
| Lug to lug | 62.7 | 51.9 | 10.8 | body plus 11.2 for 20 mm spring bars |
| Board | 48 × 45 | 38.6 × 37.6 | 9.4 × 7.4 | parts area. An automatic placement search (not in this repository) failed at 38.2 × 37.2, which is not proof of a minimum |
| Board to case, each side | 1.1 sides, 1.4 ends | 0.35 | 0.75, 1.05 | print fit |
| Wall | 1.9 sides, 1.85 ends | 1.2 | 0.7, 0.65 | three 0.4 mm print lines |
| **Stack, front to back** | **12.60** | **9.50** | **3.10** | |
| Lens recess, lens, bond | 0.05, 0.80, 0.15 | 0.05, 0.50, 0.15 | 0.30 | sheet stock |
| Bezel lip | 0.75 | 0.60 | 0.15 | three to four print layers |
| Foam in front of the glass | 0.21 | 0.50 | −0.29 | glass tolerance of ±0.11 plus print error |
| Glass | 0.74 | 0.75 | −0.01 | the display |
| Spacer behind the glass | 0.60 | 0.30 | 0.30 | insulation |
| Board | 0.80 | 0.80 | 0 | stiffness |
| Cell holder | 5.51 | 4.10 | 1.41 | 3.2 mm cell plus spring |
| Holder to antenna | 0.72 | 0.25 | 0.47 | tolerance |
| NFC antenna | 0.27 | 0.30 | −0.03 | the part and its glue |
| Back | 2.00 | 1.20 | 0.80 | stiffness, 2.0 at the screw heads |

### What the savings cost

| Change | Saves | Cost |
|---|---|---|
| Keystone 3034 clip replaces the 1060 holder | 1.41 mm thickness and board area | With the back off, the cell slides out sideways through a slot in the wall. The clip is metal and 0.25 mm from the NFC antenna |
| Cable-free NFC antenna, Molex 1462360151, on two Harwin S7051 spring contacts | the cable and its plug | 2.10 µH instead of 2.40, so tuning capacitors C17 and C18 go from 100 to 120 pF, calculated. They need measuring and trimming in the case. The contacts are 3.2 mm apart and the antenna's pads 2.5, so each contact overlaps its pad by about 1.65 of 2.0 mm |
| Hirose FH34SRJ display connector replaces the FH12 | board area, and the flex folds 1.0 mm past the glass instead of 2.25 | Finer latch. Sharp's minimums are 0.8 mm from the glass and 0.45 mm inner radius. Here they are 1.0 and 0.525 |
| Panasonic EVQ-P7A buttons | board edge | RESET moves to the six o'clock edge and DOWN takes its place at lower left. The button tips are 0.2 mm wider than the case opening, so the board goes in tilted |
| Hook at twelve o'clock and two screws at six, instead of four screws | corners of the board | Less clamping, and 0.3 mm of play at the hooks for the pads on the back to take up |
| Thinner lens, back and walls, tighter fit | 0.3 mm, 0.8 mm and 2.9 × 3.4 mm of outline | A weaker case and tighter print tolerances |

Cell, loads and supply capacitors are unchanged, so the power study carries over and was not rerun. Its [supply problem](https://github.com/bddap-bot/w1/issues/4) carries over too: BAT falls below the display's 2.7 V when everything runs at once. The board has no spare area, so a regulator to fix that would probably make it grow.

Not checked: print tolerances, radio range, NFC tuning beside the metal clip, clip retention in a drop, sound, and whether 2.1 mm of flex in the display connector is enough. No minimum was found in Hirose's catalogue.

Placement and outline live in `src/layout.json`. The routing came from Freerouting 2.6.0 with vias banned inside solder pads, then loose ends were removed and ground vias added.

### Further options, not taken

| Option | Would save | Cost |
|---|---|---|
| CR2016 cell in a Keystone 3026 | 1.9 mm thickness, from holder heights of 4.1 and 2.2 | 100 mAh instead of 235, so 43% of the life, and a weaker supply. Needs shorter NFC contacts |
| CR1632 cell | roughly 1.5 mm on each board side, estimated from holder area | 130 mAh instead of 235, so 55% of the life |
| Smaller display | nothing, the board sets the outline | The glass is already 12 × 7.3 mm smaller than the board |
| Insight SiP ISP1807 radio module | roughly 2 to 2.5 mm on each board side, estimated | Same nRF52840, but a new footprint, pin map and antenna layout, and filled vias in its pads |
| 0.6 mm board | 0.2 mm thickness | A much more flexible board |

## First physical check without buying electronics

1. Print Shell, Back, FitDummy and GlassDummy STLs in mm at 100%, with 0.12–0.16 mm layers. Orient the flat dummy board face on the bed. Support bezel, lip and lugs as needed. Use the dummy with no battery. A lens outline is supplied for a clear 0.5 mm sheet.
2. Insert the glass dummy from the back, with its wider border toward six o'clock. Model assumes a 0.3 mm insulating spacer behind the glass, 0.5 mm of soft foam in front and a 0.15 mm lens adhesive ledge. These spacers and adhesive are not modeled. Test a paper flex 9.47 × 13.63 mm with a 5.5 mm tongue. Seat the dummy board with the radio at upper left as seen from the open back. Tilt the board in, since the button tips are 0.2 mm wider than the opening. Hook the back in at twelve o'clock, swing it shut and put soft pads on its posts. Check it closes without force and the four controls align. Allow for your printer's hole shrinkage. Try M1.6 × 6 mm plastic tapping screws on scrap before assembly. Validate retention before using a real cell. Keep coin cells inaccessible to children.
3. In face view DOWN is lower left, KEY lower right, UP middle right, and reset is on the six o'clock edge. These holes take a nonconductive stylus. Comfortable finger plungers still need development. The LED and ambient sensor have side openings and may need light guides. The display flex shows through a slot 0.5 mm high at six o'clock. Check the mic hole, pressure vent and sound path. Do not cover the mic with adhesive. Test spring-bar fit and pull strength off wrist.
4. Check an actual Sharp LS013B7DH03 panel, contact orientation, connector latch access, flex bend and insulation before ordering multiples. The model bends the flex 1.0 mm from the glass edge at 0.525 mm inner radius. Verify tolerance and assembly path. Do not fold repeatedly.

## Electrical interfaces

| Function | Assignment and intent |
|---|---|
| Raytac MDBT50Q-1MV2 | nRF52840, 32.768 kHz external Y1. Verify crystal loading and antenna clearance in the final case. |
| Sharp 128 × 128 | SCLK P0.04, SI P0.06, SCS P0.08, EXTCOMIN P1.09, DISP P0.30. Schedule polarity inversion independently of app health and sleep. No operating display driver here. |
| Active low buttons | RESET P0.18 requires reset configuration. KEY P1.11, UP P1.10, DOWN P1.13 need pulls. Proposed KEY held during reset enters recovery. Require separate sustained confirmation to wipe. |
| LIS3DH | Always on BAT. SCL P0.15, SDA P0.13, INT1 P0.03. SA0 is grounded against an internal pull-up that draws about 0.12 mA at 3 V, so firmware must write 0x90 to CTRL_REG0 (0x1E) first. Configure low-power wake. |
| LIS2MDL, LPS22HB, LTR-303ALS | Switched SENS, ENABLE P0.24. SCL2 P0.14 and SDA2 P0.16, start at 100 kHz, check rise times with 10k pull-ups. Calibrate compass with battery and strap installed. |
| ICS-43434 | SENS, I2S WS P0.17, BCLK P0.20, SD P0.22. Set bus and mic pins high impedance before powering down this group to avoid backfeed. |
| RGB and piezo | Sink red P1.15, green P0.29, blue P0.31. Light output especially green/blue may be poor at coin-cell voltage. Use slow static indicators. P0.27 drives passive piezo through 1k. Verify volume. |
| NFC tag and wake | NFC1/2 to spring contacts J2 and J3. Start with two 120 pF C0G tuning parts. Rear tap off wrist. No reader or payment function. |
| Pogo pads on rear | TP1–5 clock, data, ground, reset, raw CELL. Remove battery before fixture power. Supply current-limited 3.0 V and check target reference voltage. X1 ground, X2–7 P0.26/05/07/11/12/02, X8 BAT via 1k for sensing only. Observe module low-frequency pin limits. No external power injection. |

The proposed NFC antenna is Molex 1462360151, a 15 mm square ferrite-backed coil with no cable, glued to the back over the battery with ferrite toward the cell. Its two pads press on Harwin S7051-42R contacts. checks/tuning.csv sweeps ideal LC resonance with assumed parasitics. Measure and retune in the assembled case. U2 LM66100 CE is tied to its output, which protects against a reversed cell but blocks reverse current only above roughly 0.5 A (1 A maximum). Smaller currents pushed into BAT reach the cell, and a CR2032 allows about 1 µA. Verify transient and steady reverse current under strong reader fields with a cell emulator before installing a primary cell. TPS22919 switches the sensor group with QOD tied to its output. Never charge a CR2032.

## Test evidence and limits

- KiCad 10.0.8 ERC, DRC, and schematic parity are clean using project rules. See reports for ignored categories. Custom symbols and PCB share mapping data. Most non-power pins use permissive types. An incorrect shared assignment can pass all three. audit.txt checks placement translation, selected nets, drills and approximate via gaps. It does not validate vendor rotations or all package pinouts.
- Nominal CAD solids do not overlap in 1,952 pairs. Tightest gaps in mm: back to NFC contacts 0.20, buttons to wall 0.24, flex to case 0.25, clip to antenna 0.25, piezo to back 0.29, cell to back 0.30, glass edge to case 0.30, back posts to board 0.40 for a soft pad. The back unhooks by tilting 10° and sliding 1.4 mm, the cell then slides out, and the microphone hole reaches open air. Simplified envelopes omit solder fillets, adhesive, hardware and tolerances. No stress or waterproofing analysis.
- The top 3.8 mm of the board has no copper on any layer, as the module maker asks. The cell is 10.7 mm from the module's antenna and its metal clip about 10. The only vias in a pad are 13 in the unsoldered battery contact. Display and microphone lines run 86 to 92% over the ground plane. The light sensor's bypass capacitor is 6.7 mm away, all others within 4.1.
- Eight ideal image decodes at two scales and four orientations passed. No real optics. The QR has public test data only.
- Renode 1.17.1 ran compiled bare-metal Rust on a Cortex-M4 and dispatched a 28-byte Thumb program which wrote a RAM marker. See renode.txt. Thirteen checks cover boot, manifest, signature, version, vectors and simulated control flags. Host test mutates each of 1,248 bits on one signed fixture, truncates at all 156 shorter lengths and tries 31 nonzero flag combinations, wrong key and higher version floor.
- Two virtual nRF52840s exchanged eight shuffled 20-byte chunks via radio registers. link.txt shows validation, rejection and incomplete receive. This is a 160-byte RAM test with repeated raw packets. It bypasses BLE connections, GATT, authentication and persistent installation. Renode warns that whitening configuration is unhandled and reset macros are absent. Re-running the tests produces local logs. No timing, over-air interoperability or energy conclusion follows.
- cuts.py explores 164,193 single-cut boundaries across three abstract traces. Two 320 KiB slots and alternating metadata pages with validity written last. Wipe intent must persist before erasure. Uncommitted intent can leave the old owner active. Assumes atomic operations, successful verification, ideal key generation and no corruption. No flash controller code. Slot B would still need relocation or a safe copy strategy because current test app is linked to A.
- ngspice ran 180 supply transients. See checks/summary.txt and checks/supply.csv. The script also generates supply.cir. Open voltage 2.85/3.0/3.15 V, ESR 10/25/50/80 ohms, effective 15/35/60 µF, 20 µA assumed idle, 0.2 ohm path and a polarization RC. The scenarios are hypotheses, not measured loads or battery lifetime estimates. A 3 V, 25 ohm, 35 µF example reaches 2.719 V with 10 mA for 6 ms every 12 ms, 2.571 V at 15 mA for 7 ms every 12 ms, and 2.879 V at 7 mA for 1 ms every 30 ms. The 2.7 V line is the LCD floor. Real erase pulses may be longer than the paced envelope. Measure full erase, programming and radio events at cold and with aged cells. Disable optional loads during updates and gate writes on demonstrated voltage margin.

## Simultaneous peripheral operation

**Open hardware requirement.** Any combination of supported peripherals must be able to operate simultaneously without electrical instability throughout the supported battery range. Application code must be free to start and use them together without managing a peak-current budget.

1. Document the supported cells, charge range, temperature range and internal resistance limits, plus the maximum operating modes and external loads each interface supports.
2. On assembled hardware, measure the rails at the loads across those limits. Test simultaneous startup, overlapping current peaks and sustained use. Include sensor power-up during radio transmission with the display, CPU, microphone, LED and piezo active. Exercise other combinations where timing or load changes could produce a worse transient.
3. Record the waveforms and operating conditions. Each device must meet its specified supply and startup limits, with no power-induced resets, display faults, data corruption or peripheral failures. The existing simulations identify risks. Passing requires bench evidence.

## Release gates

1. Independent review of every pin, package, antenna keepout, clock, decoupling, load path, display timing, FPC contacts and manufacturing tolerances. Inspect the sensors' assembly and cleaning requirements. Resolve LED headroom and case access. Confirm protection against cell damage before any wear trial.
2. Obtain a vendor DFM review and itemized one/two-unit quote. Generated fabrication files are unpanelized. Specify 0.8 mm four-layer FR4, 0.15 mm trace, 0.125 mm minimum clearance, 0.50/0.25 mm tented vias, ENIG, ground on In1, signals on In2. Confirm mixed drill plating, stackup, paste, stencil, tooling rails and panel fiducials. BOM.csv includes 13 bare contacts, Placement.csv has 55 soldered placements. BOM uses local coordinates, placement is KiCad absolute with inverted Y. Confirm availability, ratings, DC bias, substitutions, polarity, rotation, first programming and visual inspection. Procure LCD, battery, NFC antenna, lens, spacers, screws, spring bars and strap separately.
3. Build real boot firmware and clients. Use a device-generated one-time onboarding secret, authenticated enrollment of the owner's public key, signed updates, fresh enrollment after physical reset, and protected boot, metadata and credentials. Current test harness uses a public test key, injected RAM flags and privileged application jump. It cannot contain faulty or hostile code. Prove reset access, watchdog, isolation, credential invalidation, persistent rollback and power-loss recovery on hardware before granting apps low-level access. Retain pogo recovery for development.
4. Validate peripherals, antenna matching, enclosure and power on one assembled sample. Repeat real transfers with phone and desktop clients, disconnects and power cuts. Measure sleep current, loaded voltage, temperature effects, LCD inversion during crashes, acoustic and optical performance, ESD and retention. No reliable runtime or RF range estimate yet.
5. Demonstrate [simultaneous peripheral operation](#simultaneous-peripheral-operation) across the supported battery range and attach the test results.

## Reproduction

Follow the [build guide](../RELEASING.md). Run `make studio` from the repository root to render the assembly and printable model in `tools/dist/assembly.jpg`.

src/rebuild.sh overwrites board and schematic using pcb/route.out, the reviewed routing. Re-export renders and PDF after edits.

## Design references

- https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf
- https://www.mouser.com/datasheet/2/365/LS013B7DH03%20SPEC_SMA-224806.pdf
- https://www.ti.com/lit/ds/symlink/lm66100.pdf
- https://www.ti.com/lit/ds/symlink/tps22919.pdf
- https://www.st.com/resource/en/datasheet/lis3dh.pdf
- https://www.st.com/resource/en/datasheet/lis2mdl.pdf
- https://www.st.com/resource/en/datasheet/lps22hb.pdf
- https://data.energizer.com/pdfs/cr2032.pdf, [CR2016](https://data.energizer.com/pdfs/cr2016.pdf) and [CR1632](https://data.energizer.com/pdfs/cr1632.pdf)
- Hirose FH34SRJ drawing CL0580-1251-5-50, Keystone 3034 and 3026 catalogue pages, Harwin S7051-42R drawing and Molex 146236 series drawing
