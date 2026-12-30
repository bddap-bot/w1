#!/bin/bash
set -eu
cd "$(dirname "$0")"/..
mkdir -p fab checks
p=pcb/W1.kicad_pcb
kicad-cli sch erc --exit-code-violations -o checks/erc.txt pcb/W1.kicad_sch
kicad-cli pcb drc --refill-zones --exit-code-violations --schematic-parity -o checks/parity.txt "$p"
kicad-cli sch export svg -o checks/ pcb/W1.kicad_sch
kicad-cli pcb export gerbers -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Mask,B.Mask,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,Edge.Cuts --no-protel-ext -o fab/ "$p"
kicad-cli pcb export drill -o fab/ "$p"
kicad-cli pcb export pos --format csv --units mm --smd-only -o pcb/Placement.csv "$p"
