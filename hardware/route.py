"""Route the placed board: python3 hardware/route.py [seed ...]

Runs route.cpp once per seed and keeps the cheapest complete result as
routes.csv. Needs g++.
"""
import csv
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from math import cos, pi, sin
from pathlib import Path

from board import ANTENNA, CATHODE_BAR, CORNER, HEIGHT, HERE, POURS, POWER, POWER_TRACK, RULES, SENSOR, TAIL_SLOT, WIDTH, mark_spots, pad_outlines, placement
from check import BARE_BELLY, MIC_SEAL, PLUG, slits


def pads(out):
    def write(name, net, layers, kind, centre, points):
        print(name, net, layers, kind, *[round(v, 4) for v in centre], len(points),
              *[round(v, 4) for p in points for v in p], file=out)

    for name, net, side, centre, points in pad_outlines():
        write(name, net, side or 'FMB', 'S' if side else 'N', centre, points)
        if name == 'MK1.x':
            write('MK1.seal', '-', '-', 'V', centre,
                  [(centre[0]+MIC_SEAL*cos(i*pi/24), centre[1]+MIC_SEAL*sin(i*pi/24)) for i in range(48)])
    # The slot is a board edge, which copper clears by more than a hole.
    x0, y0, x1, y1 = TAIL_SLOT
    e = RULES['edge']-RULES['hole_copper']-.05  # the router adds this to a hole's clearance
    write('slot', '-', 'FMB', 'N', ((x0+x1)/2, (y0+y1)/2), [(x0-e, y0-e), (x1+e, y0-e), (x1+e, y1+e), (x0-e, y1+e)])
    x0, y0, x1, y1 = SENSOR
    write('sensor', '-', 'FM', 'S', ((x0+x1)/2, (y0+y1)/2), [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    where = placement()
    for x, y, _, ref, tilt, size in mark_spots(where, []):
        a, b = (size/2+(CATHODE_BAR/2 if tilt == way else 0) for way in 'xy')
        write(ref+'.mark', '-', '-', 'V', (x, y), [(x-a, y-b), (x+a, y-b), (x+a, y+b), (x-a, y+b)])
    for ref in BARE_BELLY:
        side, x, y, _ = where[ref]
        write(ref+'.belly', '-', side, 'S', (x, y), [(x+a, y+b) for a, b in [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)]])


def fill(routes):
    """Close the slits between parallel tracks of one net, which etching may lift or leave ragged."""
    lands = [(name, net, side, points) for name, net, side, _, points in pad_outlines() if side]
    for _ in range(4):
        with routes.open() as f:
            rows = list(csv.DictReader(f))
        found = list(slits(rows, lands))
        if not found:
            return
        with routes.open('a') as f:
            for net, layer, (x0, y0), (x1, y1), width in found:
                print(net, layer, *(f'{v:.3f}' for v in (x0, y0, x1, y1, max(RULES['track'], width+.02))), sep=',', file=f)


def main(seeds):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with (tmp/'pads').open('w') as f:
            pads(f)
        def names(nets):
            return ','.join(f'"{net}"' for net in sorted(nets))

        shared = {'WIDTH': WIDTH, 'HEIGHT': HEIGHT, 'CORNER': CORNER, 'ANTENNA': ANTENNA, 'CLEAR': RULES['clearance'],
                  'EDGE': RULES['edge'], 'VIA': RULES['via']/2, 'TRACKS': f"{RULES['track']/2},{POWER_TRACK/2}",
                  'HOLE_COPPER': RULES['hole_copper'], 'HOLE_PITCH': RULES['drill']+RULES['hole_hole'],
                  'PART_HOLE': RULES['part_hole'], 'VIA_PAD': round(PLUG+RULES['mask']+(RULES['drill']-RULES['via'])/2, 6),
                  'POWER': names(POWER), 'PLANES': names(set(POURS.values()))}
        subprocess.run(['g++', '-O3', '-std=c++20', *[f'-D{k}={v}' for k, v in shared.items()], '-o', tmp/'route', HERE/'route.cpp'], check=True)

        def run(seed):
            r = subprocess.run([tmp/'route', tmp/'pads', tmp/f'{seed}.csv', str(seed), '400', '3'],
                               capture_output=True, text=True)
            last = r.stderr.splitlines()[-1]
            print(f'seed {seed}: {last}', flush=True)
            return (float(last.split()[-1]) if r.returncode == 0 else float('inf')), seed
        with ThreadPoolExecutor(min(len(seeds), os.cpu_count() or 1)) as pool:
            cost, seed = min(pool.map(run, seeds))
        if cost == float('inf'):
            sys.exit('no seed routed completely')
        (HERE/'routes.csv').write_text((tmp/f'{seed}.csv').read_text())
        fill(HERE/'routes.csv')
        print(f'kept seed {seed}')


if __name__ == '__main__':
    main([int(seed) for seed in sys.argv[1:]] or [8])
