#!/bin/bash
# Optional, in a temporary directory, compare to bundled route. Never replaces any design.
set -euo pipefail
cd "$(dirname "$0")/.."
here="$PWD"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
g++ -std=c++17 -O3 -march=native src/route.cpp -o "$d/route"
cd "$d"
./route 2 7 <"$here/pcb/route.in"
cmp route.out "$here/pcb/route.out"
echo 'Matched bundled routing.'
