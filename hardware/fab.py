"""Write the KiCad files and the upload package: python3 hardware/fab.py

hardware/fab/W1-fab.zip, W1-BOM.csv, W1-CPL.csv and W1-assembly.pdf, in the
formats MANUFACTURING.md lists. Needs kicad-cli.
"""
import csv
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

import board
import drawing
import schematic
from board import FRAME_X, FRAME_Y, HERE, pad_outlines, placement
from circuit import PARTS

OUT = HERE/'fab'
GERBERS = {'F.Cu': 'GTL', 'In1.Cu': 'G1', 'In2.Cu': 'G2', 'B.Cu': 'GBL', 'F.Mask': 'GTS', 'B.Mask': 'GBS',
           'F.SilkS': 'GTO', 'B.SilkS': 'GBO', 'F.Paste': 'GTP', 'B.Paste': 'GBP', 'Edge.Cuts': 'GM1'}
# Degrees from this library's zero to the assembly library's zero, per land pattern.
# https://github.com/matthewlai/JLCKicadTools/blob/master/jlc_kicad_tools/cpl_rotations_db.csv lists the packages
# in general, not these parts. The silkscreen marks decide, so a wrong row costs a correction and not a board.
TURN = {'SOT-23': 180, 'SOT-553': 180, 'TSOT-23-5': 180, 'SOT-563': 180, 'SOT-523': 180, 'SC-70-5': 180, 'SC-70-6': 180, 'S2B-PH-SM4-TB': 180,
        'SM03B-SRSS-TB': 180, 'DLH0010A': 270, 'TDFN-8_2x2': 270, 'LGA-12_2x2': 270, 'HLGA-10_2x2': 270}


def kicad(*args):
    subprocess.run(['kicad-cli', 'pcb', 'export', *map(str, args)], check=True, stdout=subprocess.DEVNULL)


def undated(data):
    """Drop the plot time, so the same board always gives the same files."""
    return re.sub(rb'(?m)^.*(CreationDate|; DRILL file|Created by KiCad).*\n', b'', data)


def plots(pcb, out):
    with tempfile.TemporaryDirectory() as tmp:
        kicad('gerbers', '--check-zones', '--use-drill-file-origin', '--precision', 6, '--layers', ','.join(GERBERS),
              '-o', tmp, pcb)
        kicad('drill', '--drill-origin', 'plot', '--excellon-separate-th', '--excellon-oval-format', 'alternate',
              '-o', tmp+'/', pcb)
        made = {p.name: p.read_bytes() for p in Path(tmp).iterdir()}
    files = {}
    for layer, suffix in GERBERS.items():
        stem = 'W1-'+layer.replace('.', '_').replace('SilkS', 'Silkscreen')+'.'
        name, = [n for n in made if n.startswith(stem)]
        files['W1.'+suffix] = undated(made[name])
    for kind in ('PTH', 'NPTH'):
        files[f'W1-{kind}.drl'] = undated(made[f'W1-{kind}.drl'])
    with zipfile.ZipFile(out/'W1-fab.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)


def order(ref):
    return re.sub(r'\d', '', ref), int(re.sub(r'\D', '', ref))


def bom(out):
    groups = {}
    for ref, part in PARTS.items():
        groups.setdefault(part.item.lcsc, []).append(ref)
    with (out/'W1-BOM.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Comment', 'Designator', 'Footprint', 'JLCPCB Part #', 'Manufacturer', 'Manufacturer Part Number'])
        for code, refs in sorted(groups.items(), key=lambda g: order(min(g[1], key=order))):
            item = PARTS[refs[0]].item
            w.writerow([item.value, ','.join(sorted(refs, key=order)), item.package, code, item.maker, item.mpn])


def centres():
    """Middle of each part's lands, which is where the assembly library puts its origin."""
    lands = {}
    for name, _, side, _, points in pad_outlines():
        if side:
            lands.setdefault(name.split('.')[0], []).extend(points)
    return {ref: [(min(v)+max(v))/2 for v in zip(*points)] for ref, points in lands.items()}


def rotation(ref, side, angle):
    """Counterclockwise as the placement machine sees that face."""
    return ((angle if side == 'F' else 180-angle)+TURN.get(PARTS[ref].item.footprint, 0)) % 360


def cpl(out):
    middle = centres()
    with (out/'W1-CPL.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Designator', 'Mid X', 'Mid Y', 'Rotation', 'Layer'])
        for ref, where in sorted(placement().items(), key=lambda p: order(p[0])):
            side, angle = where[0], where[3]
            x, y = middle[ref]
            w.writerow([ref, f'{x-FRAME_X:.4f}', f'{y-FRAME_Y:.4f}', rotation(ref, side, angle), {'F': 'Top', 'B': 'Bottom'}[side]])


def write(out=HERE):
    """The KiCad files and, from them, the upload package."""
    board.write(out)
    schematic.write(out)
    package = out/'fab'
    package.mkdir(exist_ok=True)
    plots(out/'W1.kicad_pcb', package)
    bom(package)
    cpl(package)
    drawing.write(package/'W1-assembly.pdf')


if __name__ == '__main__':
    write()
