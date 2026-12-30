# W1 Rev C • Engineering prototype • HOLD

Print fit samples and review the design. Do not order from these files yet. Never load the emulator images on a watch. Nothing has been submitted to a factory. No price or stock is guaranteed.

## Design decisions

This revision favors the complete I/O list and one-sided assembly. It grows from the Rev B 40 × 38.5 mm two-layer board to 48 × 45 mm and four layers. The shell body is 54 × 51.5 × 12.6 mm, about 62.7 mm lug to lug, for nominal 20 mm spring bars. It's large for a watch. A later [two-layer study](../studies/W1C-2L/) uses this same footprint and needs further ground-return review. The previous cost target needs a new quote. The display faces the exposed solder mask side. All 54 soldered parts face the wrist behind a screw back. Holes admit dust, sweat and static. Treat it as a dry bench prototype. No haptic motor.

Download the [release archives](https://github.com/bddap-bot/w1/releases) or follow the [build guide](../RELEASING.md). The paths here are relative to W1C after generation. Open mechanical/W1C.step for the assembly, checks/W1C-Schematic.pdf (also a standalone release file) for the schematic and pcb/W1.kicad_pro in KiCad 10 for editing. Parts use labels for connectivity. checks/PartsSide.png shows the bare assembly face. The preview uses approximate materials. The QR is a public test fixture. Rev B parts and firmware pin maps are incompatible.

## First physical check without buying electronics

1. Print Shell, Back, FitDummy and GlassDummy STLs in mm at 100%, with 0.12–0.16 mm layers. Orient the flat dummy board face on the bed. Support bezel, lip and lugs as needed. Use the dummy with no battery. A lens outline is supplied for a clear 0.8 mm sheet.
2. Insert the glass dummy from the back, with its wider border toward six o'clock. Model assumes a 0.6 mm insulating spacer behind the glass, a 0.21 mm compliant edge seat in front, and a 0.15 mm lens adhesive ledge. These spacers and adhesive are not modeled. Test a paper flex 9.47 × 13.63 mm with a 5.5 mm tongue. Seat the dummy board with the radio at upper left as seen from the open back. Check the back closes without force and the four controls align. Allow for your printer's hole shrinkage. Try M1.6 × 6 mm plastic tapping screws on scrap before assembly. Validate retention before using a real cell. Keep coin cells inaccessible to children.
3. In face view the lower left is reset, upper left DOWN, lower right KEY, upper right UP. These holes take a nonconductive stylus. Comfortable finger plungers still need development. The LED and ambient sensor have side openings and may need light guides. Check the mic hole, pressure vent and sound path. Do not cover the mic with adhesive. Test spring-bar fit and pull strength off wrist.
4. Check an actual Sharp LS013B7DH03 panel, bottom contact orientation, connector latch access, flex bend and insulation before ordering multiples. Estimated bend spans 2.25–5.41 mm from glass edge. Radius 0.58 mm on center line, estimated inner radius 0.525 mm. Model assumes tail position 14.582 mm and target 14.55. Verify tolerance and assembly path. Do not fold repeatedly.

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
| NFC tag and wake | NFC1/2 to J2, JST BM02B-SRSS-TB. Start with two 100 pF C0G tuning parts. Rear tap off wrist. No reader or payment function. |
| Pogo pads on rear | TP1–5 clock, data, ground, reset, raw CELL. Remove battery before fixture power. Supply current-limited 3.0 V and check target reference voltage. X1 ground, X2–7 P0.26/05/07/11/12/02, X8 BAT via 1k for sensing only. Observe module low-frequency pin limits. No external power injection. |

The proposed NFC antenna is Molex 1462362151, a 15 mm square ferrite-backed coil over the battery with ferrite toward the cell. Confirm a factory-terminated mating 2-pin SH harness, mated height, lead slack and routing before release. The stock termination has not been established as compatible. Only the coil envelope is modeled. Do not rely on hand rework. checks/tuning.csv sweeps ideal LC resonance with assumed parasitics. Measure and retune in the assembled case. U2 LM66100 CE is tied to its output, which protects against a reversed cell but blocks reverse current only above roughly 0.5 A (1 A maximum). Smaller currents pushed into BAT reach the cell, and a CR2032 allows about 1 µA. Verify transient and steady reverse current under strong reader fields with a cell emulator before installing a primary cell. TPS22919 switches the sensor group with QOD tied to its output. Never charge a CR2032.

## Test evidence and limits

- KiCad 10.0.8 ERC, DRC, and schematic parity are clean using project rules. See reports for ignored categories. Custom symbols and PCB share mapping data. Most non-power pins use permissive types. An incorrect shared assignment can pass all three. audit.txt checks placement translation, selected nets, drills and approximate via gaps. It does not validate vendor rotations or all package pinouts.
- Nominal CAD solids and 1,889 pair checks including bounding box rejection passed. Holder/cell and connector/flex are intentional overlaps excluded. Simplified envelopes omit solder fillets, the mated antenna lead, adhesive, hardware and tolerances. No insertion, stress or waterproofing analysis.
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

1. Independent review of every pin, package, antenna keepout, clock, decoupling, load path, display timing, FPC contacts and manufacturing tolerances. Inspect the sensors' assembly and cleaning requirements. Resolve LED headroom, case access and harness fit. Confirm protection against cell damage before any wear trial.
2. Obtain a vendor DFM review and itemized one/two-unit quote. Generated fabrication files are unpanelized. Specify 0.8 mm four-layer FR4, 0.15 mm trace, 0.125 mm minimum clearance, 0.50/0.25 mm tented vias, ENIG, ground on In1, signals on In2. Confirm mixed drill plating, stackup, paste, stencil, tooling rails and panel fiducials. BOM.csv includes 13 bare contacts, Placement.csv has 54 soldered placements. BOM uses local coordinates, placement is KiCad absolute with inverted Y. Confirm availability, ratings, DC bias, substitutions, polarity, rotation, first programming and visual inspection. Procure LCD, battery, antenna harness, lens, spacers, screws, spring bars and strap separately.
3. Build real boot firmware and clients. Use a device-generated one-time onboarding secret, authenticated enrollment of the owner's public key, signed updates, fresh enrollment after physical reset, and protected boot, metadata and credentials. Current test harness uses a public test key, injected RAM flags and privileged application jump. It cannot contain faulty or hostile code. Prove reset access, watchdog, isolation, credential invalidation, persistent rollback and power-loss recovery on hardware before granting apps low-level access. Retain pogo recovery for development.
4. Validate peripherals, antenna matching, enclosure and power on one assembled sample. Repeat real transfers with phone and desktop clients, disconnects and power cuts. Measure sleep current, loaded voltage, temperature effects, LCD inversion during crashes, acoustic and optical performance, ESD and retention. No reliable runtime or RF range estimate yet.
5. Demonstrate [simultaneous peripheral operation](#simultaneous-peripheral-operation) across the supported battery range and attach the test results.

## Reproduction

Run from W1C. Use KiCad 10 libraries and pcbnew, CadQuery, Shapely, NumPy, qrcode, Pillow, OpenCV, ngspice 44, Blender 4.3, Rust with thumbv7em-none-eabihf, Arm GNU tools, Python cryptography and Renode on PATH. The scripts generate local files. Run in a working copy.

    bash src/rebuild.sh
    python3 src/audit.py
    python3 src/case.py
    python3 src/qr.py
    python3 src/cuts.py
    python3 src/power.py
    blender -b -P src/render.py
    cd firmware
    cargo test --locked --lib --release
    bash build.sh
    python3 emulate.py
    python3 linktest.py

src/rebuild.sh overwrites board and schematic using pcb/route.out, including the manually corrected U2 connection. The experimental route.cpp is for layout exploration only. Do not regenerate routing over this file. Re-export renders and PDF after edits.

## Design references

- https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf
- https://www.mouser.com/datasheet/2/365/LS013B7DH03%20SPEC_SMA-224806.pdf
- https://www.ti.com/lit/ds/symlink/lm66100.pdf
- https://www.ti.com/lit/ds/symlink/tps22919.pdf
- https://www.st.com/resource/en/datasheet/lis3dh.pdf
- https://www.st.com/resource/en/datasheet/lis2mdl.pdf
- https://www.st.com/resource/en/datasheet/lps22hb.pdf
