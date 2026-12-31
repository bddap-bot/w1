# D2 first article and board acceptance

**HOLD.** This is a future engineering plan for an unbuilt watch. The [release blockers](../review.md#release-blockers) remain open. No order, hardware flashing, live cell or powered wear trial is authorized. Use a battery simulator only. The [printed fixture](fixture.md) is for plastic blanks only.

## Before a batch

1. **Freeze one build.** Before fabrication require pack and charge-profile approval, independent schematic and [layout](board.md) review, and agreed lands, stencil, two-sided process and [solar attachment](../assembly.md#solar-assembly). Resolve the [BOM](bom.md), substitutions and rotations. Specify the C5/C6 tuning plan and qualify final values before a batch. The review CSVs are unsuitable for ordering.
2. **Hold the remaining assembly.** Inspect one unit made with the intended process. Retain the bare-board electrical test against the approved netlist, both-face photos, paste inspection, reflow profiles and X-rays of hidden joints. Trace reel labels to placements, especially unmarked passives. Requalify after relevant changes.
3. **Qualify the bench.** Prove probe mapping, seating interlock and rejection of reversed seating on a coupon. Require ESD controls and no force on glass, panel or keys. Approve measurement uncertainty, current and thermal trips, source limits and shutdown procedure before powered tests.

## Staged checks

Advance only on documented PASS. Missing evidence or an undefined limit means HOLD. On a failure, isolate all energy sources, quarantine the unit and contain the affected lot. Resolve the cause and repeat the affected checks after controlled rework. Never increase a current limit to force a start.

| Stage | Evidence required to advance |
| --- | --- |
| 1 · Assembly | With PV1 dark and cables absent, verify zero power. Compare both faces with the placement drawing. Check IC pin 1, U1 antenna end, Q1 P-channel versus Q2–6 N-channel, U3 breaker, U17 **TPS2553DRVR-1** latch variant and C13 positive to VIN5 toward twelve. Verify eight M1 stencil openings (four arcs on the ground ring plus four individual pads) and keep the acoustic port free of paste. Reject missing parts, bridges, lifted ends, cracks, open joints or unverified exposed-pad joints at U4, U6 and U17. |
| 2 · Orientation | Verify straight-terminal switches without bosses. SW1 must close RESET to ground, SW2–4 must independently actuate KEY1–3 and release freely. PV1 positive faces twelve. D1 receiver, D2 transmitter and D3 flashlight face the twelve-o’clock edge. D4 and U12 face front. Require open mic, pressure and piezo ports. |
| 3 · Continuity | Verify [J3](../assembly.md#j3-and-the-pack-lead) and simulator harness separately. Verify J3 triangle at 1 and power marks at 2 (+) and 4 (−). Verify the isolated thermistor pair 1 and 3 on the unplugged harness. Reject a pack-side tie between 1 and 4. Both connect to ground on the PCB. Exercise all [16 contact states](../power.md#battery-contact-sequencing) on the approved simulator before pack qualification. Check J2 anchors, separate CC paths and unintended shorts or opens on VBUS, VSAFE, VLIM, VIN5, STO, V3 and ground. U1.32 must connect to ground, never J2 VBUS. |
| 4 · Supply only | After separate approval use a protected, current-limited source/sink simulator with NTC emulation at J3. Keep USB, debugger and LCD disconnected and PV1 dark. Trace missing power from STO to U5 RUN, U6 V3 and U1 pins 28 and 30. Require stable startup within limits, switched rails off and no backfeed or abnormal heating. |
| 5 · Provisioning | Require separate authorization and qualified diagnostic firmware with no enrollment path. Keep it in place through stages 6–8. Current [test images](../../../firmware/nrf/README.md) are simulation only. Verify target power before debugger connection. [TP1–4](README.md#physical-handoff) are SWDCLK, SWDIO, GND, RESET. TP5 and TP14 sense V3 through 1 kΩ each. Never power via pads. Verify image identity, both P0.18 reset selections, physical reset, clocks and safe idle signals. |
| 6 · Display | Fit the [LCD](../display.md) only when de-energized. Measure the [tail exit](../display.md#cable-length-tolerance) relative to the PCB before bonding. Check J1 pin 1, full insertion, bend, slot radius, burrs, both neck edges and latch before restart. Reject glass bond loads or rubbing. Confirm inversion through sleep and recovery, DISP timing, all-white, all-black and both one-pixel checkerboards across the full panel. Compare adjacent rows and columns under magnification for stuck pixels, line faults and streaking. The [bench clock](../../../firmware/nrf/README.md#watch-controls) exercises that sequence in simulation. |
| 7 · Functions | Test known stimuli for motion and wake, compass, pressure, light, mic, sounder, RGB, shielded flashlight and two-way IR. On the white LCD page release all keys, tap upper and verify [D4](../../../firmware/nrf/README.md#rgb-check) red, green and blue (250 ms each nominal), then dark. Check cancellation, current, low-rail visibility and light sensor interference. Check switched-rail shutdown, AUX [pin mapping](pins.csv), NFC and BLE with real peers. Require bare operation without case pressure. Repeat affected checks cased with an inert pack surrogate. |
| 8 · Charging and load | Require separate [power test](../power.md#tests-still-required) approval. Compare dark, solar, both USB orientations and source changes. Capture VBUS, VSAFE, VLIM and VIN5 through settling, [R17 current and cold-start timing](../power.md#cold-start-charge-budget), charge direction, temperature and latch recovery. Review [both cutoff modes and delayed VIN5 peaks](../power.md#review-a-usb-cutoff-capture) separately. Check return to harvesting after unplug with no active wired charging. Verify the [sensor curve and NTC fault matrix](../power.md#pack-temperature-screening), including USB attach in sleep. Test all supported loads together across the approved simulator range without app sequencing. Reject unintended resets, lost functions or limit violations. |
| 9 · Recovery | Require a real [BLE update](../../../firmware/ble/README.md) with disposable credentials, confirmation and reboot. Verify interrupted transfer preserves the prior app, failed trials roll back and [physical recovery](../../../firmware/recovery/README.md) allows bypass without erasure. Verify deliberate wipe, fresh local QR and rejection of the old credential. Exclude QR images and secrets from records. Apply the [shipping hold](#private-first-boot) after testing. |

**Unqualified limits.** The [startup and cutoff simulations](../power.md#input-transients) cannot set production limits. In particular, check delayed startup with high C13 and the voltage tail after U3 opens. [U4.15 at 5.50 V](https://e-peas.com/documents/AEM13920/DS-AEM13920.pdf#page=13) is an absolute maximum. Require operating margin including measurement error. Qualify fault tests on dedicated engineering samples only.

## Private first boot

**Hold after a successful wipe.** The [loader](../../../firmware/device/src/bin/loader.rs) saves an owner before driving the write-only LCD. Even a blank screen can mean an enrolled watch. A normal wipe immediately creates another key. Neither condition establishes a private first boot.

Require a separately qualified manufacturing process after the disposable tests. Keep the processor halted. Require evidence of the approved loader in place of any diagnostics, erased app slots, journals, wipe intent and user storage, both reset selections and the approved protection configuration. Verify independently against the approved build. Retain a pass record without retaining raw memory. The [simulation](../../../firmware/device/handoff.py) compares a snapshot with a clean image and checks reset selections. It cannot qualify programming, readback, protections or power isolation.

Clear the screen and volatile state before packing. Prevent boot from USB, the pack **and the solar strip** after verification until the owner deliberately activates the watch. Qualify this with light and handling tests on separate samples. Any intervening boot or loss of custody invalidates acceptance. A private activation method and production provisioning process remain open. Never add a remote unclaim command.

## One record per board

Hold the batch until an independent reviewer accepts the first article and freezes the production limits. Screen **every board** through the approved non-destructive checks above, including charging and recovery before owner enrollment. Keep fault injection, environmental extremes and destructive tests out of routine screening.

| Record | Enter measured values with units and evidence references |
| --- | --- |
| Identity | Board serial, lot, panel position, revision, commit, BOM and assembly revisions, deviations |
| Setup | Date, operator, fixture, instrument IDs and calibration, conditions, test revision, firmware digest |
| Per stage | Stage, limit and source, reading or observed response, trace or photo ID, PASS / HOLD / FAIL |
| Disposition | Defect, affected lot, corrective action, retest record, owner state, reviewer and date |
