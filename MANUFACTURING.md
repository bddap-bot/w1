# W1 manufacturing guide

Design for **JLCPCB Standard PCBA**, turnkey, two faces, one repeated design. Keep [PCBWay turnkey](https://www.pcbway.com/assembly-capabilities.html) as second choice if distributor procurement dominates. JLC has a searchable assembly library, a published fee model and a placement preview. Its Economic line is single-sided. **Fabrication remains blocked** by the [engineering review](studies/W1D/review.md). These are process rules and suggested targets. The [requirements](REQUIREMENTS.md#left-free) leave layer count, thickness and one- or two-sided assembly free. Nothing here approves the D2 files.

## Layout rules

All dimensions in mm unless marked. Use the **W1** column for the next layout. The linked process limits are capability boundaries. Ordinary engineering review still applies.

| Property | Published process | W1 target |
| --- | --- | --- |
| [Six-layer FR-4](https://jlcpcb.com/6-layer-pcb/) and [finish](https://jlcpcb.com/capabilities/pcb-capabilities) | 0.8 / 1 / 1.2 / 1.6 / 2 thick, ±0.10 below 1, ±10% otherwise. No HASL at six layers | 0.80, ENIG, green, 1 oz outside and 0.5 oz inside. F signal / GND / signal / power / GND / B signal. Budget 0.70–0.90 for fit |
| [Impedance](https://jlcpcb.com/capabilities/pcb-capabilities) | Controlled on even counts from 4 to 32, ±10% | Keep the integral chip antenna and [module keepout](studies/W1D/electrical/board.md#antenna-clearance). No host RF feed. For a separate 50 Ω feed, lock the actual 0.8 stack and dielectric heights in the [stack calculator](https://jlcpcb.com/pcb-impedance-calculator), solve against an unbroken ground plane and specify 45–55 Ω before routing |
| [Covered copper](https://jlcpcb.com/capabilities/pcb-capabilities) | Multilayer 1 oz line/space 0.09/0.09, width ±20%. Pad to trace 0.10, different-net SMD pads 0.15, minimum land 0.25 × 0.25, same-net track gap 0.25 | 0.15 lines, 0.125 clearance, 0.15 pad to pad. Check isolated same-net gaps separately. Widen power paths against loss and load |
| [Through vias](https://jlcpcb.com/capabilities/pcb-capabilities) | Ordinary drill range 0.15–6.30. Via hole/diameter down to 0.15/0.25 (0.05 radial ring). Extra cost at 0.10 or 0.15 drill and at 0.20 or 0.25 with land under 0.45 | 0.25/0.50 (0.125 ring), tent both faces away from exposed lands. No HDI. Move vias off paste or explicitly agree filled and capped treatment |
| [Holes and slots](https://jlcpcb.com/capabilities/pcb-capabilities) | PTH ring 0.15 minimum, 0.20 preferred. PTH size +0.13/−0.08, position ±0.075. NPTH ≥0.50. Plated slot ≥0.35 and length ≥2× width. Routed NPTH slot ≥1 wide, size ±0.20 | PTH drill ≥0.50, ring ≥0.20. Round slot ends, allow routing error in cable sweep and acoustic bore registration |
| [Drill edge clearances](https://jlcpcb.com/capabilities/pcb-capabilities) | Via to via 0.20, pad hole to pad hole 0.45. Via bore to foreign track or inner copper 0.20. PTH to track 0.28 (prefer 0.35), inner copper 0.30. NPTH to track 0.20 | Use 0.45 between holes involving component pads, 0.20 for via pairs, 0.35 PTH to unrelated copper throughout |
| [Profile](https://jlcpcb.com/capabilities/pcb-capabilities) | Copper back 0.20 from routed edge or slot, 0.40 at score. CNC ±0.20, score ±0.40. Precision ±0.10 needs ≥50 × 50 and three ≥1.5 tooling holes | Route, keep 0.40 from all edges. Design the case for ordinary precision |
| [Edge options](https://jlcpcb.com/capabilities/pcb-capabilities) | Both ≥10 × 10 and ≥0.60 thick. Half-holes ≥0.50 diameter, ≥0.50 gap and ≥1 end margin. Edge plating needs ENIG and ≥3 tab breaks | Neither. A purchased castellated module needs surface lands only on W1 |
| [Mask and legend](https://jlcpcb.com/capabilities/pcb-capabilities) | 1:1 openings allowed, 0.09 to nearby trace, green bridge 0.10 at 1 oz (black/white 0.13). Silk stroke ≥0.15, height ≥1, pad gap ≥0.15 | Start at zero expansion, preserve ≥0.10 actual web, target 0.125. Add any local expansion to the 0.09 trace gap. Silk 1.2 high, 0.2 stroke, 0.2 away from exposed metal |
| [Standard placement](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) | 2–80,000 units, both faces, 01005 chip, 0.35 IC pitch, 0.30 BGA pitch, 240 ±5 °C reflow | Prefer 0402 imperial or larger and ≥0.50 pitch. Check two thermal passes, gravity, moisture sensitivity and step stencil need on both faces |
| [Assembly spacing](https://jlcpcb.com/help/article/minimum-spacing-for-smd-components) | 0402 to 0402 / 0603 / SOT / QFN respectively 0.15 / 0.18 / 0.20 / 1.00. QFN to QFN 1.00 | Measure nearest extent of body **or** terminals and lands. Apply the full matrix, then tolerances. Resolve [D2 flags](studies/W1D/electrical/board.md#assembly-spacing) including C15–U4 at 0.12 and review unmapped families individually |

### Panel and setup

- [Bare minimum](https://jlcpcb.com/capabilities/pcb-capabilities) is 3 × 3 at ≥0.60 thickness. Thinner requires manual review. [Standard assembly](https://jlcpcb.com/capabilities/pcb-assembly-capabilities) needs 70 × 70 through 460 × 500 for singles or 70 × 70 through 250 × 250 for panels, including rails. D2 alone is 45.90 × 31.40.
- Prefer house panelization from **one** board. For example, a 2 × 2 array with [2 gaps and 5 rails](https://jlcpcb.com/capabilities/pcb-capabilities) all around is 103.8 × 74.8. Use routed tabs ≥5 wide for mouse bites (Ø0.5–0.8, gap 0.2–0.3). Keep tabs off ports, controls, RF and seating datums. Specify removal and check residual nibs. Agree the array and number of populated units before relying on lot price. Four-up alone cannot yield exactly five or ten without spare sites.
- Use [rails ≥5, three or four fiducials](https://jlcpcb.com/help/article/how-to-add-edge-rails-fiducials-for-pcb-assembly-order) per face, Ø1 solid copper, Ø2 mask, no paste, and Ø2 tooling holes. Preserve ≥3.35 to edge even from fiducial keepout on the unit. Have CAM resolve rail marks (the fabrication table gives 3.85 to centre, less conservative). Check panel drawing before release.
- [Standard fees](https://jlcpcb.com/help/article/pcb-assembly-price) include separate two-face setup and stencils. Budget feeder loading for **both** basic and extended codes. The extended-only changeover fee applies to Economic. Expect additional engineering decisions for nonstandard panels, manual work, missing parts, paste exceptions, hidden joints and programming. Never rely on automatic acceptance.

### KiCad Board Setup

Use these W1 minima in the generator for the next revision. Preserve stricter [footprint-specific rules](studies/W1D/electrical/board.py). They do not change the archived study.

| Constraints | mm |
| --- | --- |
| Clearance / track width / copper to edge | 0.125 / 0.15 / 0.40 |
| Through drill / via diameter / annular width | 0.25 / 0.50 / 0.125 |
| Copper to hole / hole to hole | 0.20 / 0.20 |
| Mask expansion / minimum web / silk clearance | 0 / 0.10 / 0.20 |

Set per-item rules or export checks for the stricter pad, PTH, stencil and mask distances above. Inspect the actual mask plot for merged openings even if DRC passes. Keep the [D2 process checks](studies/W1D/electrical/board.md#fabrication-checks) and rerun the [independent plot reconstruction](studies/W1D/electrical/board.md#copper-and-stencil-reconstruction).
