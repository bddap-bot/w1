# W1 Rev C compact 44 × 42 mm two-layer experiment

Use the generated files in `W1C-Hardware.zip` from [GitHub Releases](https://github.com/bddap-bot/w1/releases), or run `make boards` from the repository root before opening the project.

**Engineering study only. Hold for electrical review.** Open pcb/W1.kicad_pro in KiCad 10.0.8. The 0.8 mm thickness, one-sided assembly, components and pin assignments match the 48 × 45 mm Rev C baseline. The new 44 × 42 mm board changes placement, outline and copper. The Rev C enclosure does not fit. No fabrication or order files are included.

## What changed

The router builds a ground tree in addition to ground pours on both sides, weights the route search toward its target, and preserves successful routing while retrying conflicting nets. The original internal ground layer is omitted. Trace width remains 0.15 mm, minimum clearance 0.125 mm and through vias 0.50/0.25 mm. The router reserves the microphone port on both layers. The pressure sensor and RGB LED moved to the left, the microphone moved closer to its I²S pins and the expansion strip became a 2 × 4 pad block. The board bounding-box area drops by 14.4%. Check the new display alignment, flex fold, contact access, lid supports, strap clearance, side switches, LED, vent and sensor openings in a new enclosure. Verify physical clearance to the cell and holder, the mated antenna plug and the display latch.

ERC, DRC and schematic parity checks passed with zero unconnected pads and 152 vias. The baseline used 161 vias. The same project rules and ignored categories apply. The two-layer alternative gives the board shop a simpler stackup to evaluate. No prices were obtained. Actual assembly, programming, setup, availability and enclosure costs still apply.

## Risks

Ground return paths require additional work. checks/compare.txt projects each listed signal's centerline onto filled ground zones in the opposite layer, compared with the original In1 ground zone. For example, the LCD clock overlaps ground fill along 41% of its length versus 94% in the original. The microphone bit clock falls to 47% from 91%. This geometric screen excludes ground traces and pads. It does not measure RF or signal quality. Reroute critical signals over continuous reference copper and add short return paths and stitching where needed. Check decoupling loops, oscillator coupling, edge rates and EMI before fabrication.

The antenna footprint keepout is clear under the KiCad rules. Its minimum modeled copper gap beyond that boundary is only 0.025 mm. Independently verify module manufacturer guidance, enclosure interactions and field performance. A geometric screen finds no via lands intersecting modeled pad bounds. It uses rectangular pad bounds plus a conservative disk for the microphone ring. Check manufacturing tolerances, tenting and assembly with the vendor. All other Rev C hold points still apply.

## Reproduce

- Run `bash src/check.sh` to repeat KiCad checks on the included project.
- Run `bash src/reroute.sh` to compile the experimental router with g++ and compare a fresh route to the supplied file in a temporary folder. Settings are two layers and seed 7. The C++ standard library shuffle and floating-point results can differ between environments.
- To regenerate the KiCad files from the bundled route, work in a copy and run `bash src/rebuild.sh`. This overwrites edits. It uses the KiCad 10 libraries and /usr/bin/python3 with pcbnew.
- Run `python3 src/compare.py ../../W1C` with Shapely 2 for the geometry comparison against the four-layer Rev C set. This reads filled board files and router files. Regenerate them together. It does not analyze arbitrary hand-edited boards.
