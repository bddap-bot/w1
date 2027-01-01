# Working on W1

[REQUIREMENTS.md](REQUIREMENTS.md) is the only statement of what the watch must do. Cite its IDs and keep requirement text out of other files.

D2 is the active watch. Keep changes in the generators under `studies/W1D/`, the Rust workspace under `firmware/` and the lab and release sources. Use Git history for retired designs. Avoid parallel copies of the same implementation.

Edit `studies/W1D/electrical/pins.csv` for assignments shared by the schematic and BSP. Never commit generated CAD, KiCad exports, binaries or pages. Regeneration overwrites local output.

Use [test-map.json](test-map.json) from the repository root. See [RELEASING.md](RELEASING.md) for tool setup and the preview pipeline. Report simulation and measurements separately.

The hardware is unbuilt. Never order boards, send files to a factory or flash test firmware.
