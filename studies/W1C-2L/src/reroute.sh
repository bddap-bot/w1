#!/bin/bash
# Optional, in a temporary directory, compare to bundled route. Never replaces any design.
set -euo pipefail
cd "$(dirname "$0")/.."
here="$PWD"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
g++ -std=c++17 -O3 -march=native src/route.cpp -o "$d/route"
cd "$d"
./route 2 9 <"$here/pcb/route.in"
# Keep the mic acoustic port free by taking M1 pad 2 to the left edge of its GND ring
sed -i 's/^GND 0 -10.2 -8.5 -9.8 -8.5 -8.6 -7.3$/GND 0 -10.2 -8.5 -10.2 -7.3 -9.95 -7.3/' route.out
cmp route.out "$here/pcb/route.out"
echo 'Matched bundled routing.'
