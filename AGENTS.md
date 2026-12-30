# For agents

The hardware is unbuilt. Never order boards, send files to a factory or flash the test firmware.

Edit by subtraction: fix a problem at its source and delete what the fix replaces. Delete code comments; keep only a
why the code cannot show.

## Sources and outputs

Edit the generators in `src/`, `W1.kicad_pro` and `pcb/route.out`. Everything else under `pcb/`, `checks/`, `mechanical/`,
`fab/` and `dist/` is generated and ignored; never commit it. `route.out` holds hand corrections: do not overwrite it with
the output of `route.cpp`.

Build the one routed board from `W1C/src/`. The other Rev C layouts are historical comparisons in
[studies/README.md](studies/README.md). D2 hardware lives in `studies/W1D/` and the Rust workspace is in `firmware/`. Edit the shared pin allocation in `studies/W1D/electrical/pins.csv`.

Say whether a result was measured or simulated.

## Checks

Run inside `nix-shell`, which pins every tool. `test-map.json` maps touched paths to the commands they owe:

- `make preview` builds the D2 schematic, CAD, print and browser labs. Run `python3 studies/W1D/electrical/check.py --kicad` for schematic checks, `python3 studies/W1D/electrical/board.py --kicad` for the unrouted board template and `make simulate` for D2 Renode and QR tests.
- `make check`: D2 host tests, Rust verifier test and power-cut model. CI runs this on every push to `main` and on pull requests.
- `make tests`: `check`, the supply model, and the Renode boot and radio tests.
- `make viewers`: the Rev C board with ERC, DRC and parity, the case fit, the QR, both labs and the print models.

[RELEASING.md](RELEASING.md) covers releases.
