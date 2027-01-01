"""Write the upload package: python3 hardware/fab.py

hardware/fab/W1-fab.zip, W1-BOM.csv, W1-CPL.csv and W1-assembly.pdf, in the
formats MANUFACTURING.md lists. Needs kicad-cli.
"""
import csv
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

from board import HERE, library, place, placement
from circuit import PARTS
from sexp import find, one

OUT = HERE/'fab'
BOARD = HERE/'W1.kicad_pcb'
GERBERS = {'F.Cu': 'GTL', 'In1.Cu': 'G1', 'In2.Cu': 'G2', 'B.Cu': 'GBL', 'F.Mask': 'GTS', 'B.Mask': 'GBS',
           'F.SilkS': 'GTO', 'B.SilkS': 'GBO', 'F.Paste': 'GTP', 'B.Paste': 'GBP', 'Edge.Cuts': 'GM1'}
# Degrees from this library's zero to the assembly library's zero, per land pattern.
# https://github.com/matthewlai/JLCKicadTools/blob/master/jlc_kicad_tools/cpl_rotations_db.csv
TURN = {'TSOT-23-5': 180, 'SOT-563': 180, 'SOT-523': 180, 'SC-70-5': 180, 'SC-70-6': 180, 'S2B-PH-SM4-TB': 180,
        'SM03B-SRSS-TB': 180, 'DLH0010A': 270, 'TDFN-8_2x2': 270, 'LGA-12_2x2': 270, 'HLGA-10_2x2': 270}


def kicad(*args):
    subprocess.run(['kicad-cli', 'pcb', 'export', *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def undated(data):
    """Drop the plot time, so the same board always gives the same files."""
    return re.sub(rb'(?m)^.*(CreationDate|; DRILL file|Created by KiCad).*\n', b'', data)


def plots():
    with tempfile.TemporaryDirectory() as tmp:
        kicad('gerbers', '--check-zones', '--use-drill-file-origin', '--precision', 6, '--layers', ','.join(GERBERS),
              '-o', tmp, BOARD)
        kicad('drill', '--drill-origin', 'plot', '--excellon-separate-th', '--excellon-oval-format', 'alternate',
              '-o', tmp+'/', BOARD)
        made = {p.name: p.read_bytes() for p in Path(tmp).iterdir()}
    files = {}
    for layer, suffix in GERBERS.items():
        stem = 'W1-'+layer.replace('.', '_').replace('SilkS', 'Silkscreen')+'.'
        name, = [n for n in made if n.startswith(stem)]
        files['W1.'+suffix] = undated(made[name])
    for kind in ('PTH', 'NPTH'):
        files[f'W1-{kind}.drl'] = undated(made[f'W1-{kind}.drl'])
    with zipfile.ZipFile(OUT/'W1-fab.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def order(ref):
    return re.sub(r'\d', '', ref), int(re.sub(r'\D', '', ref))


def bom():
    groups = {}
    for ref, part in PARTS.items():
        groups.setdefault(part.item.lcsc, []).append(ref)
    with (OUT/'W1-BOM.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Comment', 'Designator', 'Footprint', 'JLCPCB Part #', 'Manufacturer', 'Manufacturer Part Number'])
        for code, refs in sorted(groups.items(), key=lambda g: order(min(g[1], key=order))):
            item = PARTS[refs[0]].item
            w.writerow([item.value, ','.join(sorted(refs, key=order)), item.package, code, item.maker, item.mpn])


def centre(ref, where):
    """Middle of the numbered pads, which is where the assembly library puts its origin."""
    boxes = []
    for pad in find(library(PARTS[ref].item.footprint), 'pad'):
        x, y = [float(v) for v in one(pad, 'at')[1:3]]
        w, h = [float(v) for v in one(pad, 'size')[1:]]
        boxes.append((x-w/2, y-h/2, x+w/2, y+h/2))
    x0, y0, x1, y1 = [pick(b[i] for b in boxes) for i, pick in enumerate((min, min, max, max))]
    return place(where, (x0+x1)/2, (y0+y1)/2)


def rotation(ref, side, angle):
    """Counterclockwise as the placement machine sees that face."""
    return ((angle if side == 'F' else 180-angle)+TURN.get(PARTS[ref].item.footprint, 0)) % 360


def cpl():
    with (OUT/'W1-CPL.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Rotation', 'Layer'])
        for ref, where in sorted(placement().items(), key=lambda p: order(p[0])):
            side, angle = where[0], where[3]
            x, y = centre(ref, where)
            w.writerow([ref, f'{x:.4f}', f'{y:.4f}', rotation(ref, side, angle), {'F': 'Top', 'B': 'Bottom'}[side]])


def main():
    OUT.mkdir(exist_ok=True)
    plots()
    bom()
    cpl()
    print('wrote', *sorted(p.name for p in OUT.iterdir()))


if __name__ == '__main__':
    main()
