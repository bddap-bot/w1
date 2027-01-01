# Working on W1

[REQUIREMENTS.md](REQUIREMENTS.md) is the only statement of what the watch must do. Cite its IDs and keep requirement text out of other files.

Change the sources, never their output. For the board those are `circuit.py`, `pins.csv`, `placement.csv`, `routes.csv` and the land patterns in [hardware/](hardware/README.md). `make hardware` writes the KiCad files and the upload package, and both are committed so the order can be placed from a commit. Other build output stays out of Git. The firmware reads `hardware/pins.csv`, so a pin has one definition.

Use [test-map.json](test-map.json) from the repository root. Keep simulation and measurement apart in every report, and update [VALIDATION.md](VALIDATION.md) with what either shows.

Nobody has built the watch. Never place an order, upload files to a factory or program hardware.
