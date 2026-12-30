#!/bin/bash
# Optional, in a temporary directory, compare to bundled route. Never replaces any design.
set -euo pipefail
cd "$(dirname "$0")/.."
here="$PWD"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
# Recreate the pad list in isolation, including on a source-only checkout.
mkdir -p "$d/src" "$d/pcb"
cp src/board.py "$d/src/"
"${PCBNEW_PYTHON:-/usr/bin/python3}" "$d/src/board.py"
g++ -std=c++17 -O3 -march=native src/route.cpp -o "$d/route"
cd "$d"
./route 2 7 <pcb/route.in
cmp route.out "$here/pcb/route.out"
echo 'Matched bundled routing.'
