# W1 compact four-layer study

Use the generated files in `W1C-Hardware.zip` from [GitHub Releases](https://github.com/bddap-bot/w1/releases), or run `make boards` from the repository root before opening the project.

This board retains all 54 placements by part count, the 13 service/expansion pads, power architecture, and GPIO assignment. Component locations changed. Use pcb/W1.kicad_pro with KiCad 10. See the parent README for fit risks. A Rev C shell will not fit this board.

Run bash src/check.sh to repeat ERC, DRC and parity. Run python3 src/compare.py ../../W1C with Shapely 2 for the geometric screening report. The KiCad board and stored routing agree. Comparisons use the stored router files and KiCad pours. The route.cpp source is experimental. To regenerate using the stored pcb/route.out file and KiCad 10 with pcbnew, run bash src/rebuild.sh in a disposable copy. This overwrites edits. No production release.
