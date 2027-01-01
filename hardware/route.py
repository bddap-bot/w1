"""Route the placed board: python3 hardware/route.py [seeds]

Runs route.cpp once per seed and keeps the cheapest complete result as
routes.csv. Needs g++.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from math import cos, pi, sin
from pathlib import Path

from board import ANTENNA, CORNER, HEIGHT, POWER_TRACK, RULES, WIDTH, pad_outlines, placement

HERE = Path(__file__).resolve().parent
MIC_SEAL = 1.5
BARE_BELLY = {'U8', 'U9', 'U10'}  # ST: no copper tracks or vias below its LGA sensors


def pads(out):
    def write(name, net, layers, kind, centre, points):
        print(name, net, layers, kind, *[round(v, 4) for v in centre], len(points),
              *[round(v, 4) for p in points for v in p], file=out)

    for name, net, side, centre, points in pad_outlines():
        write(name, net, side or 'FMB', 'S' if side else 'N', centre, points)
        if name == 'MK1.x':
            write('MK1.seal', '-', '-', 'V', centre,
                  [(centre[0]+MIC_SEAL*cos(i*pi/24), centre[1]+MIC_SEAL*sin(i*pi/24)) for i in range(48)])
    for ref, (side, x, y, _) in placement().items():
        if ref in BARE_BELLY:
            write(ref+'.belly', '-', side, 'S', (x, y),
                  [(x+a, y+b) for a, b in [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)]])


def main(seeds):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with (tmp/'pads').open('w') as f:
            pads(f)
        shared = {'WIDTH': WIDTH, 'HEIGHT': HEIGHT, 'CORNER': CORNER, 'ANTENNA': ANTENNA, 'CLEAR': RULES['clearance'],
                  'EDGE': RULES['edge'], 'VIA': RULES['via']/2, 'TRACKS': f"{RULES['track']/2},{POWER_TRACK/2}"}
        subprocess.run(['g++', '-O3', '-std=c++20', *[f'-D{k}={v}' for k, v in shared.items()], '-o', tmp/'route', HERE/'route.cpp'], check=True)

        def run(seed):
            r = subprocess.run([tmp/'route', tmp/'pads', tmp/f'{seed}.csv', str(seed), '60', '3'],
                               capture_output=True, text=True)
            last = r.stderr.splitlines()[-1]
            print(f'seed {seed}: {last}', flush=True)
            return (float(last.split()[-1]) if r.returncode == 0 else float('inf')), seed
        with ThreadPoolExecutor(min(seeds, os.cpu_count() or 1)) as pool:
            cost, seed = min(pool.map(run, range(1, seeds+1)))
        if cost == float('inf'):
            sys.exit('no seed routed completely')
        (HERE/'routes.csv').write_text((tmp/f'{seed}.csv').read_text())
        print(f'kept seed {seed}')


if __name__ == '__main__':
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2)
