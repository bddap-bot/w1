# W1 manufacturing

**JLCPCB Standard PCBA** builds the board. It assembles two faces, prices and previews the upload before payment, keeps a searchable parts library and accepts two boards. Its Economic line is one-sided, so it cannot build W1. [PCBWay](https://www.pcbway.com/assembly-capabilities.html) is the second choice if JLCPCB runs out of a part. [ORDER.md](ORDER.md) is the order itself.

## Layout rules

In mm. `python3 hardware/check.py` enforces the W1 column, and [checks.txt](hardware/fab/checks.txt) records its last run.

| Property | House limit | W1 |
| --- | --- | --- |
| [Board](https://jlcpcb.com/capabilities/pcb-capabilities) | 4 layers, 0.8 thick ±0.10 | Green, ENIG, 1 oz outside, 0.5 oz inside. Signal / GND / 3 V / signal |
| [Track and clearance](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.09 and 0.09 | 0.15 and 0.125 |
| [Pads of different nets](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.15 | 0.15 |
| [Tracks of one net](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.25 apart | Filled wherever two run closer, except where the ground pour fills them |
| [Vias](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.15 hole, 0.25 land. Small ones cost extra. [Plugged](https://jlcpcb.com/help/article/pcb-via-covering) ones stay 0.35 from any mask opening | 0.20 hole, 0.45 land, which leaves a ring of 0.125. Plugged, each hole 0.35 or more from every opening on both faces |
| [Via to via, hole to hole](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.20 | 0.20. 0.45 to a component hole |
| [Hole to copper of another net](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.20 | 0.20 |
| [Copper to the edge](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.20 | 0.30 |
| [Solder mask](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.10 web | No expansion, 0.10 web |
| [Legend](https://jlcpcb.com/capabilities/pcb-capabilities) | 1.0 high, 0.15 stroke, 0.15 from pads | The same. A dot at pin 1, a bar at a cathode, each nearer its own pin than any other. J1 to J4 have none, because their tabs and shells fit one way, and neither do SW1 to SW4, whose plungers show the way |
| [Part spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components) | Recommended: 0402 to 0402 0.15, 0603 to either 0.18, either to SOT 0.20, SOT to SOT 0.40, QFN to any of them 1.00 | The same. Where the house is silent, 0.50 from QFN and 0.20 between others. Counts body or pads, whichever reaches further |
| [Standard assembly size](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | 70 × 70 at least | The 39.6 × 34 board hangs by five tabs in a 72 × 72 frame |
| [Tabs](https://jlcpcb.com/capabilities/pcb-capabilities) | 5 wide, holes 0.5 to 0.8 with 0.2 to 0.3 between them, slots 2 wide | 5 wide, 0.60 holes with 0.25 between them, slots 2 wide |
| [Frame](https://jlcpcb.com/help/article/how-to-add-edge-rails-fiducials-for-pcb-assembly-order) | Rails 5 wide, three fiducials on each face, tooling holes | Three 1.0 fiducials on each face, four 2.0 tooling holes |
| [Lot](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | 5 bare boards, 2 assembled | 2 or more assembled |

The module's maker asks for no copper within 4.40 mm of the board edge at the antenna. W1's pours, tracks and vias start at 4.70. Only the module's own pad 1 reaches 4.40, where its maker's land pattern puts it.

The stencil needs 0.12 mm foil or thinner for J3, whose maker draws its openings for 0.12. U2 has its maker's paste drawing and U5 its maker's land pattern, with four paste openings 0.10 apart.

## Package

`python3 hardware/fab.py` writes the KiCad files and then these to [hardware/fab](hardware/fab). The same board always gives the same bytes.

| File | Contents |
| --- | --- |
| [W1-fab.zip](hardware/fab/W1-fab.zip) | [Gerber X2](https://jlcpcb.com/help/article/how-to-generate-gerber-and-drill-files-in-kicad-9) for four copper, two mask, two legend, two paste layers and the outline, with plated and bare Excellon drills |
| [W1-BOM.csv](hardware/fab/W1-BOM.csv) | [One row per order code](https://jlcpcb.com/help/article/how-to-generate-the-bom-and-centroid-file-from-kicad), with the maker and its full part number |
| [W1-CPL.csv](hardware/fab/W1-CPL.csv) | [Centre, angle and face of every part](https://jlcpcb.com/help/article/pick-place-file-for-pcb-assembly), from the frame's lower left corner. The centre is that of the part's pads. Angles run counterclockwise as seen from the part's own face |
| [W1-assembly.pdf](hardware/fab/W1-assembly.pdf) | Both faces with references and pin 1 marks, for the preview check and for the house's engineers |
| [stock.csv](hardware/fab/stock.csv) | Stock and price of every order code, written by `python3 hardware/stock.py`. It fails below fifteen boards' worth of any part |

The house's own [part library](https://jlcpcb.com/help/article/pcb-assembly-faqs-part-2) decides what 0° means for each package. `TURN` in [fab.py](hardware/fab.py) holds the published differences. Those cover packages in general and cannot be proved for these parts without an upload. The house [places by the board's marks](https://jlcpcb.com/help/article/pcb-assembly-faqs-part-2) where the two disagree, the order includes placement confirmation, and ORDER.md lists what to compare.

Loading the bootloader is in ORDER.md too. JLCPCB can [program boards](https://jlcpcb.com/help/article/pcba-programming-service) for a fee, but a US$12 probe does it in minutes and also repairs a damaged watch.
