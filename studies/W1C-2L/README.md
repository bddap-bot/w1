# W1 Rev C two-layer routing experiment

Use the generated files in `W1C-Hardware.zip` from [GitHub Releases](https://github.com/bddap-bot/w1/releases), or run `make boards` from the repository root before opening the project.

**Engineering study only. Hold for electrical review.** Open pcb/W1.kicad_pro in KiCad 10.0.8. The outline, thickness, assembly side, components, placement and pin assignments match the 48 × 45 × 0.8 mm Rev C baseline. This two-layer layout has different exposed copper patterns. Case and orbit previews of the original four-layer W1C will show different traces. No fabrication or order files are included.

## What changed

The router builds a ground tree in addition to ground pours on both sides, weights the route search toward its target, and preserves successful routing while retrying conflicting nets. The original internal ground layer is omitted. Trace width remains 0.15 mm, minimum clearance 0.125 mm and through vias 0.50/0.25 mm. One ground connection was explicitly moved to the outer edge of the microphone ground ring to clear its acoustic hole. The source and repeatable correction are in src.

ERC, DRC and schematic parity checks passed with zero unconnected pads and 168 vias. The baseline used 161 vias. The same project rules and ignored categories apply. The two-layer alternative gives the board shop a simpler stackup to evaluate. No prices were obtained. Actual assembly, programming, setup, availability and enclosure costs still apply.

## Risks

Ground return paths require additional work. checks/compare.txt projects each listed signal's centerline onto filled ground zones in the opposite layer, compared with the original In1 ground zone. For example, the LCD clock overlaps ground fill along 53% of its length versus 94% in the original. The microphone bit clock falls to 31% from 91%. This geometric screen excludes ground traces and pads. It does not measure RF or signal quality. Reroute critical signals over continuous reference copper and add short return paths and stitching where needed. Check decoupling loops, oscillator coupling, edge rates and EMI before fabrication.

The antenna footprint keepout is clear under the KiCad rules. Its minimum modeled copper gap beyond that boundary is only 0.025 mm. Independently verify module manufacturer guidance, enclosure interactions and field performance. A geometric screen finds no via lands intersecting modeled pad bounds. It uses rectangular pad bounds plus a conservative disk for the microphone ring. Check manufacturing tolerances, tenting and assembly with the vendor. All other Rev C hold points still apply.

## Reproduce

- Run `bash src/check.sh` to repeat KiCad checks on the included project.
- Run `bash src/reroute.sh` to compile the experimental router with g++ and compare a fresh route to the supplied file in a temporary folder. Settings are two layers and seed 9. The last geometry correction is explicit in the script. The C++ standard library shuffle and floating-point results can differ between environments.
- To regenerate the KiCad files from the bundled route, work in a copy and run `bash src/rebuild.sh`. This overwrites edits. It uses the KiCad 10 libraries and /usr/bin/python3 with pcbnew.
- Run `python3 src/compare.py ../../W1C` with Shapely 2 for the geometry comparison against the four-layer Rev C set. This reads filled board files and router files. Regenerate them together. It does not analyze arbitrary hand-edited boards.
