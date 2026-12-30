#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
# A fresh checkout contains only the generators and reviewed inputs.
# Never overwrite either design file when checking an edited project.
if [[ ! -e pcb/W1.kicad_pcb && ! -e pcb/W1.kicad_sch ]]; then
  exec bash src/rebuild.sh
fi
mkdir -p checks
kicad-cli sch erc --exit-code-violations -o checks/erc.txt pcb/W1.kicad_sch
kicad-cli pcb drc --refill-zones --exit-code-violations -o checks/drc.txt pcb/W1.kicad_pcb
kicad-cli pcb drc --refill-zones --schematic-parity --exit-code-violations -o checks/parity.txt pcb/W1.kicad_pcb
