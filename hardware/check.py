"""Check the board and package against the W1 column of MANUFACTURING.md.

python3 hardware/check.py    needs kicad-cli
"""
import csv
import json
import subprocess
import sys
import tempfile
import zipfile
from math import hypot
from pathlib import Path

import fab
from board import HERE, RULES, SENSOR, SENSOR_COPPER, extents, gap, pad_outlines, placement, route_rows, tab_holes
from circuit import ITEMS, PARTS
from fab import OUT, TURN

SMD_PAD, SMD_PAD_GAP, WEB, SLIT, PLUG = .25, .15, .10, .25, .35
# https://jlcpcb.com/help/article/minimum-spacing-for-smd-components names these families.
# W1 holds QFN's 1.00 to each of them. Where the page is silent, 0.50 from QFN and 0.20 between others.
FAMILY = {'R_0402': '0402', 'C_0402': '0402', 'DPY0002A': '0402', 'C_0603': '0603', 'R_0603': '0603', 'DLH0010A': 'QFN',
          'TDFN-8_2x2': 'QFN', 'VSOP38338': 'QFN', 'SOT-23': 'SOT', 'SOT-553': 'SOT', 'TSOT-23-5': 'SOT', 'SOT-523': 'SOT', 'SOT-563': 'SOT',
          'SC-70-5': 'SOT', 'SC-70-6': 'SOT'}
SPACING = {('0402', '0402'): .15, ('0402', '0603'): .18, ('0603', '0603'): .18, ('SOT', 'SOT'): .40}
MIC_SEAL = 1.5
BARE_BELLY = 'U8', 'U9', 'U10'  # ST: no copper tracks or vias below its LGA sensors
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
    outlines = list(pad_outlines())
    lands = [(name, net, side, points) for name, net, side, _, points in outlines if side]
    holes = [(name, points) for name, _, side, _, points in outlines if not side]
    worst = min((min(max(v)-min(v) for v in zip(*p[3])), p[0]) for p in lands)
    report('narrowest pad', worst[0], SMD_PAD, worst[1])
    pairs = [(gap(a[3], b[3]), a, b) for i, a in enumerate(lands) for b in lands[:i]
             if a[2] == b[2] and near(a[3], b[3])]
    worst = min((p for p in pairs if p[1][1] != p[2][1] or p[1][1] == '-'), key=lambda p: p[0])
    report('gap between pads of different nets', worst[0], SMD_PAD_GAP, f'{worst[1][0]} {worst[2][0]}')
    # Two halves of one ring share a pad number and are meant to merge.
    worst = min((p for p in pairs if p[1][0] != p[2][0]), key=lambda p: p[0])
    report('mask web between openings', worst[0]-2*RULES['mask'], WEB, f'{worst[1][0]} {worst[2][0]}')
    rows = route_rows()
    vias = [(float(r['x1']), float(r['y1']), r['net']) for r in rows if r['kind'] == 'via']
    worst = min((hypot(a[0]-b[0], a[1]-b[1])-RULES['drill'], a, b) for i, a in enumerate(vias) for b in vias[:i])
    report('via hole to via hole', worst[0], RULES['hole_hole'], f'{worst[1]} {worst[2]}')
    worst = min((gap([(x, y)], p[3])-RULES['drill']/2, (x, y), p[0]) for x, y, _ in vias for p in lands if near([(x, y)], p[3]))
    report('plugged via hole to mask opening', worst[0]-RULES['mask'], PLUG, f'{worst[1]} {worst[2]}')
    worst = min((gap([(x, y)], h[1])-RULES['drill']/2, (x, y), h[0]) for x, y, _ in vias for h in holes)
    report('via hole to component hole', worst[0], RULES['part_hole'], f'{worst[1]} {worst[2]}')
    tracks = [([(float(r['x1']), float(r['y1'])), (float(r['x2']), float(r['y2']))], float(r['width'])/2, r['kind'])
              for r in rows if r['kind'] != 'via']
    report('component hole to tracks', min(gap(t, h[1])-w for t, w, _ in tracks for h in holes), RULES['hole_copper'])
    report('narrowest track', 2*min(w for _, w, _ in tracks), RULES['track'])
    where = placement()
    seal = [(name, points) for name, points in holes if name == 'MK1.x'][0][1]
    centre = [tuple(sum(v)/len(seal) for v in zip(*seal))]
    report('via to microphone seal', min(gap([(x, y)], centre) for x, y, _ in vias)-RULES['via']/2, MIC_SEAL)
    for ref in BARE_BELLY:
        side, x, y, _ = where[ref]
        belly = [(x+a, y+b) for a, b in [(-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)]]
        report(f'copper tracks to the belly of {ref}', min([gap(t, belly)-w for t, w, layer in tracks if layer == side+'.Cu']
                                                         + [gap([(x, y)], belly)-RULES['via']/2 for x, y, _ in vias]), 0)
    x0, y0, x1, y1 = SENSOR
    area = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    report('other copper and vias to the pack sensor', min([gap(t, area)-w for t, w, layer in tracks if layer != 'B.Cu']
                                                           + [gap([(x, y)], area)-RULES['via']/2 for x, y, _ in vias]), 0)
    spots = [(x0+.05*i, y0+.05*j) for i in range(int((x1-x0)/.05)+1) for j in range(int((y1-y0)/.05)+1)]
    covered = sum(any(gap([at], t) <= w for t, w, layer in tracks if layer == 'B.Cu' and near([at], t)) for at in spots)
    report('share of the pack sensor free of tracks', 1-covered/len(spots), 1-SENSOR_COPPER)
    count('slits in one net between its own tracks',
          sorted(f'{net} {layer} {x:.2f} {y:.2f}' for net, layer, (x, y), _, _ in slits(rows, lands)))


def slits(rows, lands):
    """Yield net, layer, ends and width of bare board left between parallel tracks of one net closer than SLIT."""
    tracks = [(r['net'], r['kind'], [(float(r['x1']), float(r['y1'])), (float(r['x2']), float(r['y2']))], float(r['width'])/2)
              for r in rows if r['kind'] != 'via']
    for i, (net, layer, a, wa) in enumerate(tracks):
        (x0, y0), (x1, y1) = a
        length = hypot(x1-x0, y1-y0)
        ux, uy = (x1-x0)/length, (y1-y0)/length
        for other, face, b, wb in tracks[:i]:
            if (other, face) != (net, layer) or not near(a, b):
                continue
            (s0, d0), (s1, d1) = (((x-x0)*ux+(y-y0)*uy, (y-y0)*ux-(x-x0)*uy) for x, y in b)
            lo, hi, open_ = max(0, min(s0, s1)), min(length, max(s0, s1)), abs(d0)-wa-wb
            if abs(d0-d1) > .01 or hi-lo < .02 or not .001 < open_ < SLIT:
                continue
            for k in range(21):
                s = lo+(hi-lo)*(1+k//3)/8
                across = (wa+open_*(1+k % 3)/4)*(1 if d0 > 0 else -1)
                at = [(x0+s*ux-across*uy, y0+s*uy+across*ux)]
                if not (any(n == net and l == layer and gap(at, t) <= w for n, l, t, w in tracks if near(at, t, .5))
                        or any(r['net'] == net and hypot(at[0][0]-float(r['x1']), at[0][1]-float(r['y1'])) <= RULES['via']/2
                               for r in rows if r['kind'] == 'via')
                        or any(n == net and side == layer[0] and gap(at, p) == 0 for _, n, side, p in lands if near(at, p, .5))):
                    side = d0/2+(wa-wb)/2*(1 if d0 > 0 else -1)
                    yield net, layer, *((x0+s*ux-side*uy, y0+s*uy+side*ux) for s in (lo, hi)), open_
                    break


def parts():
    where, worst = placement(), {}
    extent = {ref: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)] for ref, (_, x0, y0, x1, y1) in extents(where).items()}
    for i, a in enumerate(PARTS):
        for b in list(PARTS)[:i]:
            if where[a][0] == where[b][0]:
                kinds = sorted(FAMILY.get(PARTS[ref].item.footprint, 'other') for ref in (a, b))
                limit = SPACING.get(tuple(kinds), (.50 if 'other' in kinds else 1.0) if 'QFN' in kinds else .20)
                worst[*kinds] = min(worst.get((*kinds,), (1e9,)), (gap(extent[a], extent[b]), limit, a, b))
    for kinds, (d, limit, a, b) in sorted(worst.items()):
        report(f'{kinds[0]} to {kinds[1]} spacing', d, limit, f'{a} {b}')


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
        bare, want = z.read('W1-NPTH.drl').decode().count('\nX'), len(list(tab_holes()))+4+1
        count('bare holes other than tabs, tooling and the microphone port', [] if bare == want else [bare, want])


def sources():
    """The files on disk are what the sources give, and KiCad agrees on how each part faces and turns."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        fab.write(tmp)
        made = [p for p in tmp.rglob('*') if p.is_file() and p.suffix != '.kicad_prl']
        count('files that differ from their sources', [
            str(p.relative_to(tmp)) for p in made if p.read_bytes() != (HERE/p.relative_to(tmp)).read_bytes()])
        fab.kicad('pos', '--format', 'csv', '--units', 'mm', '-o', tmp/'pos.csv', HERE/'W1.kicad_pcb')
        with (tmp/'pos.csv').open() as f:
            seen = {r['Ref']: r for r in csv.DictReader(f)}
    with (OUT/'W1-CPL.csv').open() as f:
        cpl = {r['Designator']: r for r in csv.DictReader(f)}
    count('parts KiCad turns or faces differently', [
        ref for ref in sorted(set(cpl) | set(seen)) if ref not in cpl or ref not in seen
        or cpl[ref]['Layer'].lower() != seen[ref]['Side'].lower()
        or (float(cpl[ref]['Rotation'])-TURN.get(PARTS[ref].item.footprint, 0)
            - (float(seen[ref]['Rot']) if seen[ref]['Side'] == 'top' else 180-float(seen[ref]['Rot']))) % 360])


def main():
    for step in (sources, kicad, copper, parts, package):
        step()
    print('FAILED: '+', '.join(failures) if failures else 'all checks pass')
    sys.exit(bool(failures))


if __name__ == '__main__':
    main()
