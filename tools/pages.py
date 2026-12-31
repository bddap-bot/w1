"""Stage the published D2 labs and wrist model preview."""
from hashlib import sha256
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image, ImageDraw

from preview import check_capture_files, electrical_inputs

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
PREVIEW = DIST / 'preview'
SITE = DIST / 'pages'


def watch_face(path):
    """View the actual first-layer polygons through the bed, face upright."""
    with ZipFile(path) as archive:
        model = ET.fromstring(archive.read('3D/3dmodel.model'))
    colors = [m.get('displaycolor')[:7] for m in model.findall('.//{*}base')]
    image = Image.new('RGBA', (2520, 1800))
    # The case can grow asymmetrically around the electrical datum.
    points = [(float(v.get('x')),float(v.get('y'))) for v in model.findall('.//{*}vertex')]
    xs, ys = zip(*points)
    cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2
    scale = .94 * min(image.width/(max(xs)-min(xs)), image.height/(max(ys)-min(ys)))
    pen = ImageDraw.Draw(image)
    for obj in model.findall('.//{*}object'):
        mesh = obj.find('{*}mesh')
        if mesh is None:
            continue
        verts = [(1260 + round(scale * (float(v.get('x'))-cx)),
                  900 + round(scale * (float(v.get('y'))-cy)),
                  float(v.get('z'))) for v in mesh.find('{*}vertices')]
        for tri in mesh.find('{*}triangles'):
            points = [verts[int(tri.get(k))] for k in ('v1', 'v2', 'v3')]
            if all(abs(p[2]) < 1e-5 for p in points):
                pen.polygon([p[:2] for p in points], fill=colors[int(obj.get('pindex'))])
    bounds = image.getbbox()
    if not bounds or min(bounds) == 0 or bounds[2] >= image.width or bounds[3] >= image.height:
        raise ValueError('Check print preview bounds')
    image.resize((1260, 900), Image.Resampling.LANCZOS).save(SITE / 'face.png')


def check_electrical(archive):
    """In make verify the checked design is regenerated *after* packaging."""
    check_capture_files(archive)
    generated = DIST / 'W1D/electrical'
    for name in electrical_inputs():
        if archive.read(name) != (generated/name).read_bytes():
            raise ValueError(f'Electrical archive differs from generated design at {name}')


def stage():
    expected = (PREVIEW / 'SHA256SUMS.txt').read_text().splitlines()
    for name in ['W1D-Fit-Lab.html', 'W1D-Four-Color.3mf', 'W1D-Virtual-Watch.html', 'W1D-Electrical.zip']:
        digest = sha256((PREVIEW / name).read_bytes()).hexdigest()
        if f'{digest}  {name}' not in expected:
            raise ValueError(f'Checksum missing or incorrect for {name}')
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if not re.fullmatch('[0-9a-f]{40}', rev):
        raise ValueError('Expected a Git commit')
    SITE.mkdir(exist_ok=True)
    index = (ROOT / 'site/index.html').read_text().replace('__REV__', rev)
    (SITE / 'index.html').write_text(index)
    for url, lab in [('fit', 'W1D-Fit-Lab.html'), ('virtual', 'W1D-Virtual-Watch.html')]:
        (SITE / url).mkdir(exist_ok=True)
        copyfile(PREVIEW / lab, SITE / url / 'index.html')
    with ZipFile(PREVIEW / 'W1D-Electrical.zip') as archive:
        check_electrical(archive)
        (SITE / 'board').mkdir(exist_ok=True)
        (SITE / 'board/index.html').write_bytes(archive.read('Board.html'))
    watch_face(PREVIEW / 'W1D-Four-Color.3mf')

    for old, new in [('watch', '../virtual/'), ('power', f'https://github.com/bddap-bot/w1/blob/{rev}/studies/W1D/power.md')]:
        path = SITE / old
        path.mkdir(exist_ok=True)
        (path/'index.html').write_text(
            f'<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url={new}">'
            f'<title>W1</title><a href="{new}">Open the current W1 design</a>')


if __name__ == '__main__':
    stage()
