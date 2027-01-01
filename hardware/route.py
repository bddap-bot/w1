"""Route the placed board: python3 hardware/route.py [seeds]

Exports the pads with KiCad's own Python, runs route.cpp once per seed and keeps
the cheapest complete result as routes.csv. Needs g++ and KiCad's pcbnew module.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from math import cos, pi, sin
from pathlib import Path

HERE = Path(__file__).resolve().parent
MIC_SEAL = 1.5
BARE_BELLY = {'U8', 'U9', 'U10'}  # ST: no copper tracks or vias below its LGA sensors


def pads(out):
    import pcbnew

    from board import ORIGIN
    board, mm = pcbnew.LoadBoard(str(HERE/'W1.kicad_pcb')), pcbnew.ToMM

    def xy(p):
        return mm(p.x)-ORIGIN[0], ORIGIN[1]-mm(p.y)

    def write(name, net, layers, kind, centre, points):
        print(name, net, layers, kind, *[round(v, 4) for v in centre], len(points),
              *[round(v, 4) for p in points for v in p], file=out)

    for part in board.GetFootprints():
        if part.GetReference() in BARE_BELLY:
            x, y = xy(part.GetPosition())
            write(part.GetReference()+'.belly', '-', 'F' if part.GetLayer() == pcbnew.F_Cu else 'B', 'S', (x, y),
                  [(x+a, y+b) for a, b in [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)]])
    for pad in board.GetPads():
        ref, net = pad.GetParentFootprint().GetReference(), pad.GetNetname() or '-'
        bare, hole = pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH, pad.GetDrillSizeX() > 0
        layers = 'FMB' if hole else ''.join(n for n, layer in zip('FMB', (pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu))
                                            if pad.IsOnLayer(layer))
        if not layers:
            continue
        poly, fine = pcbnew.SHAPE_POLY_SET(), pcbnew.FromMM(.005)
        if bare:
            pad.TransformHoleToPolygon(poly, 0, fine, pcbnew.ERROR_OUTSIDE)
        else:
            pad.TransformShapeToPolygon(poly, pcbnew.F_Cu if 'F' in layers else pcbnew.B_Cu, 0, fine, pcbnew.ERROR_OUTSIDE)
        poly.Fracture()
        for i in range(poly.OutlineCount()):
            line = poly.Outline(i)
            write(f'{ref}.{pad.GetNumber() or "x"}', '-' if net.startswith('unconnected-') else net, layers,
                  'N' if bare else 'H' if hole else 'S', xy(pad.GetPosition()),
                  [xy(line.CPoint(k)) for k in range(line.PointCount())])
        if ref == 'MK1' and bare:
            x, y = xy(pad.GetPosition())
            write('MK1.seal', '-', '-', 'V', (x, y),
                  [(x+MIC_SEAL*cos(i*pi/24), y+MIC_SEAL*sin(i*pi/24)) for i in range(48)])


def main(seeds):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        with (tmp/'pads').open('w') as f:
            pads(f)
        subprocess.run(['g++', '-O3', '-std=c++20', '-o', tmp/'route', HERE/'route.cpp'], check=True)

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
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8)
