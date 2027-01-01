"""Check the board and package against the W1 column of MANUFACTURING.md.

python3 hardware/check.py    needs kicad-cli and KiCad's pcbnew module
"""
import csv
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from math import hypot
from pathlib import Path

from board import HERE, RULES, library, place, placement, route_rows
from circuit import ITEMS, PARTS
from fab import OUT
from route import pads
from sexp import one, text

SMD_PAD_GAP, WEB, PAD_HOLES, VIA_OFF_PAD = .15, .10, .45, .10
# JLCPCB minimum spacing: 0402-0402 .15, 0402-0603 .18, 0402-SOT .20, any-QFN 1.00. Families it does not list use .20.
CHIP = {'R_0402': '0402', 'C_0402': '0402', 'DPY0002A': '0402', 'C_0603': '0603'}
NO_LEAD = {'DLH0010A', 'TDFN-8_2x2', 'LGA-12_2x2', 'HLGA-10_2x2', 'BMD-340', 'LGA-5_3.5x2.65_Mic'}
failures = []


def report(name, worst, limit, where=''):
    good = worst >= limit-1e-6
    if not good:
        failures.append(name)
    print(f'{"pass" if good else "FAIL"}  {name}: {worst:.3f}, needs {limit:.3f} {where}')


def count(name, found):
    if found:
        failures.append(name)
    print(f'{"FAIL" if found else "pass"}  {name}: {len(found)}', *found[:8])


def gap(a, b):
    """Distance between two polygons, 0 if they touch."""
    def inside(p, q):
        odd = False
        for (x1, y1), (x2, y2) in zip(q, q[-1:]+q[:-1]):
            if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2-x1)*(p[1]-y1)/(y2-y1)+x1:
                odd = not odd
        return odd

    def point(p, q):
        best = 1e9
        for (x1, y1), (x2, y2) in zip(q, q[-1:]+q[:-1]):
            dx, dy = x2-x1, y2-y1
            d = dx*dx+dy*dy
            t = max(0, min(1, ((p[0]-x1)*dx+(p[1]-y1)*dy)/d)) if d else 0
            best = min(best, hypot(p[0]-x1-t*dx, p[1]-y1-t*dy))
        return best
    if inside(a[0], b) or inside(b[0], a):
        return 0
    return min(min(point(p, b) for p in a), min(point(p, a) for p in b))


def near(a, b, reach=1.2):
    return all(min(p[i] for p in a)-reach < max(p[i] for p in b) and min(p[i] for p in b)-reach < max(p[i] for p in a)
               for i in (0, 1))


def kicad():
    with tempfile.TemporaryDirectory() as tmp:
        for name, args, source in [
                ('DRC', ['pcb', 'drc', '--refill-zones', '--schematic-parity'], 'W1.kicad_pcb'),
                ('ERC', ['sch', 'erc'], 'W1.kicad_sch')]:
            out = Path(tmp)/name
            subprocess.run(['kicad-cli', *args, '--severity-all', '--format', 'json', '-o', out, HERE/source],
                           check=True, stdout=subprocess.DEVNULL)
            d = json.loads(out.read_text())
            if name == 'DRC':
                count('KiCad design rules', [v['description'] for v in d['violations']])
                count('unconnected items', [v['description'] for v in d['unconnected_items']])
                count('board differs from schematic', [v['description'] for v in d['schematic_parity']])
            else:
                count('KiCad electrical rules', [v['description'] for s in d['sheets'] for v in s['violations']])


def copper():
    out = io.StringIO()
    pads(out)
    lands, holes = [], []
    for line in out.getvalue().splitlines():
        name, net, layers, kind, x, y, n, *rest = line.split()
        v = [float(r) for r in rest]
        if kind in 'SH' and not name.endswith('.belly'):
            lands.append((name, net, layers, list(zip(v[::2], v[1::2]))))
        elif kind == 'N':
            holes.append((name, list(zip(v[::2], v[1::2]))))
    pairs = [(gap(a[3], b[3]), a, b) for i, a in enumerate(lands) for b in lands[:i]
             if set(a[2]) & set(b[2]) and near(a[3], b[3])]
    worst = min((p for p in pairs if p[1][1] != p[2][1] or p[1][1] == '-'), key=lambda p: p[0])
    report('gap between pads of different nets', worst[0], SMD_PAD_GAP, f'{worst[1][0]} {worst[2][0]}')
    # Two halves of one ring share a pad number and are meant to merge.
    worst = min((p for p in pairs if p[1][0] != p[2][0]), key=lambda p: p[0])
    report('mask web between openings', worst[0], WEB, f'{worst[1][0]} {worst[2][0]}')
    rows = route_rows()
    vias = [(float(r['x1']), float(r['y1']), r['net']) for r in rows if r['kind'] == 'via']
    worst = min((hypot(a[0]-b[0], a[1]-b[1])-RULES['drill'], a, b) for i, a in enumerate(vias) for b in vias[:i])
    report('via hole to via hole', worst[0], RULES['hole_hole'], f'{worst[1]} {worst[2]}')
    worst = min((gap([(x, y)], p[3])-RULES['via']/2, (x, y), p[0]) for x, y, _ in vias for p in lands if near([(x, y)], p[3]))
    report('via land to pad', worst[0], VIA_OFF_PAD, f'{worst[1]} {worst[2]}')
    worst = min((gap([(x, y)], h[1])-RULES['drill']/2, (x, y), h[0]) for x, y, _ in vias for h in holes)
    report('via hole to component hole', worst[0], PAD_HOLES, f'{worst[1]} {worst[2]}')
    tracks = [([(float(r['x1']), float(r['y1'])), (float(r['x2']), float(r['y2']))], float(r['width'])/2)
              for r in rows if r['kind'] != 'via']
    report('component hole to tracks', min(gap(t, h[1])-w for t, w in tracks for h in holes), RULES['hole_copper'])
    report('narrowest track', 2*min(w for _, w in tracks), RULES['track'])


def parts():
    where, extent = placement(), {}
    for ref, part in PARTS.items():
        points = []
        for node in library(part.item.footprint)[2:]:
            if not isinstance(node, list):
                continue
            if node[0] == 'pad':
                x, y = [float(v) for v in one(node, 'at')[1:3]]
                w, h = [float(v) for v in one(node, 'size')[1:]]
                points += [(x-w/2, y-h/2), (x+w/2, y+h/2)]
            elif node[0] in ('fp_line', 'fp_rect') and text(one(node, 'layer')[1]) == 'F.Fab':
                points += [tuple(float(v) for v in one(node, end)[1:3]) for end in ('start', 'end')]
        at = [place(where[ref], *p) for p in points]
        x0, y0, x1, y1 = min(p[0] for p in at), min(p[1] for p in at), max(p[0] for p in at), max(p[1] for p in at)
        extent[ref] = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    worst = {}
    for i, a in enumerate(PARTS):
        for b in list(PARTS)[:i]:
            if where[a][0] != where[b][0]:
                continue
            fa, fb = PARTS[a].item.footprint, PARTS[b].item.footprint
            kinds = sorted([CHIP.get(fa, 'other'), CHIP.get(fb, 'other')])
            if {fa, fb} & NO_LEAD and ({fa, fb} <= NO_LEAD or kinds[0] != 'other'):
                rule, limit = 'no-lead part to chip or no-lead part', 1.0
            elif kinds == ['0402', '0402']:
                rule, limit = '0402 to 0402', .15
            elif kinds[1] != 'other':
                rule, limit = '0402 or 0603 to 0603', .18
            else:
                rule, limit = 'other parts', .20
            worst[rule] = min(worst.get(rule, (1e9,)), (gap(extent[a], extent[b]), limit, a, b))
    for rule, (d, limit, a, b) in sorted(worst.items()):
        report('spacing, '+rule, d, limit, f'{a} {b}')


def package():
    with (OUT/'W1-BOM.csv').open() as f:
        bom = list(csv.DictReader(f))
    with (OUT/'W1-CPL.csv').open() as f:
        cpl = list(csv.DictReader(f))
    listed = [ref for row in bom for ref in row['Designator'].split(',')]
    count('BOM and placement references differ', sorted(set(listed) ^ {r['Designator'] for r in cpl}))
    count('references listed twice', sorted({r for r in listed if listed.count(r) > 1}))
    count('BOM rows without a maker, part number or order code',
          [r['Designator'] for r in bom if not (r['Manufacturer'] and r['Manufacturer Part Number'] and r['JLCPCB Part #'])])
    count('order codes missing from the BOM', sorted({i.lcsc for i in ITEMS.values()} ^ {r['JLCPCB Part #'] for r in bom}))
    with zipfile.ZipFile(OUT/'W1-fab.zip') as z:
        want = {'W1.'+s for s in 'GTL G1 G2 GBL GTS GBS GTO GBO GTP GBP GM1'.split()} | {'W1-PTH.drl', 'W1-NPTH.drl'}
        count('fabrication files missing or extra', sorted(set(z.namelist()) ^ want))
        holes = z.read('W1-PTH.drl').decode().count('\nX')
        vias = sum(r['kind'] == 'via' for r in route_rows())
        count('plated holes drilled differ from the vias routed', [] if holes == vias else [holes, vias])
        count('bare holes other than the microphone port', [] if z.read('W1-NPTH.drl').decode().count('\nX') == 1 else ['W1-NPTH.drl'])


def main():
    for step in (kicad, copper, parts, package):
        step()
    print('FAILED: '+', '.join(failures) if failures else 'all checks pass')
    sys.exit(bool(failures))


if __name__ == '__main__':
    main()
