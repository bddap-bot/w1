#!/usr/bin/env bash
# Canonical inputs are the board and schematic generators, project rules and
# reviewed routing. This overwrites any edits to the generated KiCad files.
set -euo pipefail
cd "$(dirname "$0")/.."
for input in pcb/W1.kicad_pro pcb/route.out; do
  [[ -s "$input" ]] || { echo "Missing input $input" >&2; exit 1; }
done
mkdir -p checks
"${PCBNEW_PYTHON:-/usr/bin/python3}" src/board.py
python3 src/schematic.py
kicad-cli pcb drc --refill-zones --save-board --exit-code-violations -o checks/drc.txt pcb/W1.kicad_pcb
bash src/check.sh
kicad-cli pcb export pos --format csv --units mm --smd-only -o pcb/Placement.csv pcb/W1.kicad_pcb
