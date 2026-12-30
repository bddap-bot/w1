# For agents

The hardware is unbuilt. Never order boards, send files to a factory or flash the test firmware.

Edit by subtraction: fix a problem at its source and delete what the fix replaces. Delete code comments; keep only a
why the code cannot show.

## Sources and outputs

Edit the generators in `src/`, `W1.kicad_pro` and `pcb/route.out`. Everything else under `pcb/`, `checks/`, `mechanical/`,
`fab/` and `dist/` is generated and ignored; never commit it. `route.out` holds hand corrections: do not overwrite it with
the output of `route.cpp`.

Build the one routed board from `W1C/src/`. The other Rev C layouts are historical comparisons in
[studies/README.md](studies/README.md). Rev D is a separate fit and power study in `studies/W1D/`.

Say whether a result was measured or simulated.

## Checks

Run inside `nix-shell`, which pins every tool. `test-map.json` maps touched paths to the commands they owe:

- `make check`: Rust verifier test and power-cut model. CI runs this on every push to `main` and on pull requests.
- `make tests`: `check`, the supply model, and the Renode boot and radio tests.
- `make viewers`: the Rev C board with ERC, DRC and parity, the case fit, the QR, both labs and the print models.

[RELEASING.md](RELEASING.md) covers releases.
