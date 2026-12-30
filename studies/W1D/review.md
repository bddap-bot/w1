# W1D review against Rev C

The table records findings from the Rev C review and subsequent source fixes. W1D includes a [draft schematic](electrical/README.md), CAD and power study. There is no routed D2 PCB. Hardware issues still need verification.

| Issue | Rev C finding | Evidence needed for W1D |
| --- | --- | --- |
| [#1](https://github.com/bddap-bot/w1/issues/1) open | DISP capacitor missing | Check lot-specific [LCD values](display.md) and scope DISP edges. |
| [#2](https://github.com/bddap-bot/w1/issues/2) open | Unmarked pads | Label revision, pads and polarity. Key the SWD fixture. |
| [#3](https://github.com/bddap-bot/w1/issues/3) closed | Renode log parsing fixed | Keep boot and link regressions for interleaved output. |
| [#4](https://github.com/bddap-bot/w1/issues/4) open | Coin cell sags under concurrent loads | Measure [rail limits](rail.py) at every device under simultaneous load, inrush and release across the battery range. |
| [#5](https://github.com/bddap-bot/w1/issues/5) open | NFC antenna plug mismatch | D2 replaces the harness with a [chip coil](assembly.md). Verify tuning and phone taps bare and cased. |
| [#6](https://github.com/bddap-bot/w1/issues/6) open | LIS3DH address strap drains power | Check SA0 high, address 0x19 and reset current. |
| [#7](https://github.com/bddap-bot/w1/issues/7) open | Coin cell exposed to backfeed | Trace reverse current through [charging and debug paths](power.md), including NFC exposure and USB transitions. |
| [#8](https://github.com/bddap-bot/w1/issues/8) open | Rib obstructs microphone | D2 has a [stepped front path](assembly.md#microphone) through a removable gasket. Check alignment, sealing and acoustic response. |
| [#9](https://github.com/bddap-bot/w1/issues/9) open | Copper beside BLE antenna | Check the rear PCB’s 3.8 mm antenna band on every layer, nearby metal and on-wrist range. |
| [#10](https://github.com/bddap-bot/w1/issues/10) open | Buttons too recessed | Measure side plunger travel and finger force. Keep reset accessible and guarded. |
| [#11](https://github.com/bddap-bot/w1/issues/11) open | Supply uncertain | Confirm stock and lifecycle for LCD, switches, pressure sensor and piezo before freezing footprints. |
| [#12](https://github.com/bddap-bot/w1/issues/12) open | Assembly files incomplete | Specify rated parts, separate bare contacts, add fiducials and verify placement origins, rotation and polarity. |
| [#13](https://github.com/bddap-bot/w1/issues/13) open | RGB headroom uncertain | Check pin order and brightness at minimum rail voltage for each color. |
| [#14](https://github.com/bddap-bot/w1/issues/14) open | Emulator harness only | [Rust drivers and simulated A/B boot](../../firmware/) are in development. Test LCD inversion during hangs, physical reset, fresh enrollment and interrupted updates. |
| [#15](https://github.com/bddap-bot/w1/issues/15) open | Wrist blocks sensors and outputs | D2 has front optics and side pressure and sound paths. Check glare, light leakage, IR range, flashlight beam, pressure and audibility bare and worn. |
| [#16](https://github.com/bddap-bot/w1/issues/16) open | Sweat and ESD exposure | Shield the board and rotated flex. Test ingress and ESD at controls and USB-C. |
| [#17](https://github.com/bddap-bot/w1/issues/17) resolved in source | Duplicated generators | The build now generates one Rev C board. Its viewer reads the case generator’s flex path. [Historical results and sources](../README.md#rev-c-kicad-studies) remain available. |
| [#18](https://github.com/bddap-bot/w1/issues/18) closed | Published lab differences reviewed | Check that the next release serves the tagged labs and matching checksums. |
| [#19](https://github.com/bddap-bot/w1/issues/19) resolved in source | Unused preview renderer | The [studio renderer](../../tools/studio.py) produces the assembly picture used by the site and release. |
| [#20](https://github.com/bddap-bot/w1/issues/20) open | Back posts risk PCB preload | Check cover travel, board restraint, internal 20 mm strap hardware and pouch clearance at tolerance extremes. |
| [#21](https://github.com/bddap-bot/w1/issues/21) open | Glass seat tolerance inadequate | Measure printed stops, spacer and rotated glass. Test compliant retention and tail bending. |

**Release hold.** Keep the [physical release gates](../../W1C/README.md#release-gates) and [preview restrictions](../../RELEASING.md#release-files). Do not order boards, send files to a factory or flash the emulator harness. Require independent electrical and mechanical review, assembly review, protected recovery and hardware test results. Keep wear trials on hold pending cell protection, swelling clearance and charging temperature checks.
