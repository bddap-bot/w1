#!/bin/bash
# Rewrites the project from the bundled board generator and route. Work on a copy.
set -euo pipefail
cd "$(dirname "$0")/.."
/usr/bin/python3 src/board.py
python3 src/schematic.py
kicad-cli pcb drc --refill-zones --save-board --exit-code-violations -o checks/drc.txt pcb/W1.kicad_pcb
bash src/check.sh
