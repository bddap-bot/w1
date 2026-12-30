# D2 engineering review

D2 is the active watch. The [original review](https://github.com/bddap-bot/w1/issues?q=is%3Aissue) describes problems found in an earlier board. This checklist separates the specific design corrections from the evidence still needed on real units. Source changes cannot certify hardware.

## Changes with automated checks

| Finding | Evidence in D2 | Physical follow-up |
| --- | --- | --- |
| [#1](https://github.com/bddap-bot/w1/issues/1) LCD capacitors | [C7–C9](display.md#electrical-checks) at J1 use Sharp's 2023 recommendation. The schematic audit checks all three and rejects wiring errors. | Confirm the delivery specification and scope DISP edges. |
| [#2](https://github.com/bddap-bot/w1/issues/2) Unidentified pads | [Silkscreen](electrical/markings.py) identifies the board, revision, two fixture rows and SWD orientation. Test pad names follow the same map as the schematic. | Inspect a print. Mechanically key the fixture before applying power. |
| [#5](https://github.com/bddap-bot/w1/issues/5) Incompatible NFC harness | [L1](assembly.md#nfc-experiment) is an SMT coil directly on NFC1 and NFC2. No external antenna connector. | Tune with the pack, enclosure and wrist present. Verify phone coupling. |
| [#6](https://github.com/bddap-bot/w1/issues/6) Sensor strap | U7 SA0 and CS connect to V3. The [driver](../../firmware/bsp/src/motion.rs) checks the accelerometer at 0x19. Shorting SA0 to ground fails the schematic test. | Measure current before firmware starts and after power-down. |
| [#8](https://github.com/bddap-bot/w1/issues/8) Obstructed microphone | [Front sound path](assembly.md#microphone) has a through-board hole, gasket and cover opening. The CAD checks the complete stepped bore. | Check gasket squeeze and loss with the actual microphone. |
| [#13](https://github.com/bddap-bot/w1/issues/13) RGB headroom | D4 is optional feedback. [Checked cathode paths](electrical/README.md) match the Kingbright drawing. Enrollment and clock diagnostics use LCD pixels independently of all three colors. | Measure brightness across voltage and temperature. Check continuous LED heating and optical safety. |
| [#15](https://github.com/bddap-bot/w1/issues/15) Wrist blocks I/O | Front light and RGB cones and edge pressure and sound outlets have [clearance tests](fit.py). | Check optical crosstalk, pressure response and audibility bare and cased. |
| [#21](https://github.com/bddap-bot/w1/issues/21) Glass clamped by the shell | [Board-mounted glass](enclosure.md) needs no pressure from the lens. The adverse example leaves 0.585 mm. | Measure parts, adhesive and cover deflection. Qualify retention with shock and temperature cycling. |

## Release blockers

- [#4](https://github.com/bddap-bot/w1/issues/4) and [#7](https://github.com/bddap-bot/w1/issues/7). Prove the [simultaneous supply envelope](power.md) including worst-case inrush. Approve the pack, temperature limits and charge profile. Check reverse current through charging, SWD and NFC. The [routed input and converter](electrical/board.md) need [U17 latch and R17 pulse tests](power.md#charge-branch-protection). Test hot-plug peaks at U4.15, auto-retry heating, cold start, thermistor failures and load release with a battery simulator. The DC screen and KiCad results cannot qualify these behaviors.
- [#9](https://github.com/bddap-bot/w1/issues/9). The [PCB check](electrical/board.py) rereads the full-width 3.8 mm antenna exclusion across all six layers after refill. Confirm the module placement and nearby metal in an independent RF review. Measure range in the closed case on a wrist.
- [#10](https://github.com/bddap-bot/w1/issues/10) and [#20](https://github.com/bddap-bot/w1/issues/20). The [inert kit](enclosure.md) replaces rear posts with a perimeter seat and provides captive keys in two lengths. Measure button seating, centring, travel and case closure with print tolerances. Add positive retention and validate the strap. The solar clearance can go negative without a shim.
- [#11](https://github.com/bddap-bot/w1/issues/11) and [#12](https://github.com/bddap-bot/w1/issues/12). Resolve lifecycle, sourcing, land patterns, orientation, stencil, solar attachment and the [assembly audit](electrical/bom.md). All 152 references now have [trial footprints](electrical/board.md). KiCad checked all 457 connected terminals and reported zero opens and zero DRC findings after zone refill. Review all footprints and routings independently before generating order files.
- [#14](https://github.com/bddap-bot/w1/issues/14). The [clock](../../firmware/nrf/) runs in both signed slots in the [Cortex-M4 simulation](../../firmware/device/). Enrollment and transport still use test fixtures. Verify reset provisioning, pin continuity, oscillator, inversion, fault recovery and BLE on silicon. Protect recovery from applications and commission fresh credentials locally.
- [#16](https://github.com/bddap-bot/w1/issues/16). Protect exposed pads and controls, seal the case and test sweat and ESD. The bench kit has no ingress or wear rating.

Keep live cells, powered wear trials, fabrication orders and hardware flashing on hold. Record instrument traces, production lot details and independent signoff before lifting those holds.
