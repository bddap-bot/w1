#!/bin/bash
set -eu
cd "$(dirname "$0")"/..
/usr/bin/python3 src/board.py
kicad-cli pcb drc --exit-code-violations --refill-zones --save-board -o checks/drc.txt pcb/W1.kicad_pcb
python3 src/schematic.py
bash src/release.sh
