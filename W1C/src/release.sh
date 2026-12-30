#!/bin/bash
set -eu
cd "$(dirname "$0")"/..
# A fresh checkout contains only the generators and reviewed inputs.
# Never overwrite either design file when checking an edited project.
if [[ ! -e pcb/W1.kicad_pcb && ! -e pcb/W1.kicad_sch ]]; then
  exec bash src/rebuild.sh
fi
mkdir -p fab checks
p=pcb/W1.kicad_pcb
kicad-cli sch erc --exit-code-violations -o checks/erc.txt pcb/W1.kicad_sch
kicad-cli pcb drc --refill-zones --exit-code-violations --schematic-parity -o checks/parity.txt "$p"
kicad-cli sch export pdf -o checks/W1C-Schematic.pdf pcb/W1.kicad_sch
kicad-cli sch export svg -o checks/ pcb/W1.kicad_sch
kicad-cli pcb export gerbers -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --no-protel-ext -o fab/ "$p"
kicad-cli pcb export drill -o fab/ "$p"
kicad-cli pcb export pos --format csv --units mm --smd-only -o pcb/Placement.csv "$p"
kicad-cli pcb render --width 1100 --height 1100 --side bottom -o checks/Board.png "$p"
kicad-cli pcb render --width 1100 --height 1100 --side top -o checks/PartsSide.png "$p"
