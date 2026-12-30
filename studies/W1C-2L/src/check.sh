#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
kicad-cli sch erc --exit-code-violations -o checks/erc.txt pcb/W1.kicad_sch
kicad-cli pcb drc --refill-zones --exit-code-violations -o checks/drc.txt pcb/W1.kicad_pcb
kicad-cli pcb drc --refill-zones --schematic-parity --exit-code-violations -o checks/parity.txt pcb/W1.kicad_pcb
