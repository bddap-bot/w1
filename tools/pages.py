"""Stage the D2 lab and preserve both historic Rev C lab URLs."""
from hashlib import sha256
from pathlib import Path
import re
from shutil import copyfile
import subprocess
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image, ImageDraw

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
    pen = ImageDraw.Draw(image)
    for obj in model.findall('.//{*}object'):
        mesh = obj.find('{*}mesh')
        if mesh is None:
            continue
        verts = [(1260 + round(52 * float(v.get('x'))), 900 + round(52 * float(v.get('y'))),
                  float(v.get('z'))) for v in mesh.find('{*}vertices')]
        for tri in mesh.find('{*}triangles'):
            points = [verts[int(tri.get(k))] for k in ('v1', 'v2', 'v3')]
            if all(abs(p[2]) < 1e-5 for p in points):
                pen.polygon([p[:2] for p in points], fill=colors[int(obj.get('pindex'))])
    bounds = image.getbbox()
    if not bounds or min(bounds) == 0 or max(bounds) >= image.width or bounds[3] >= image.height:
        raise ValueError('Check print preview bounds')
    image.resize((1260, 900), Image.Resampling.LANCZOS).save(SITE / 'face.png')


def stage():
    for folder, name in [
        (PREVIEW, 'W1D-Fit-Lab.html'), (PREVIEW, 'W1D-Four-Color.3mf'),
        (PREVIEW, 'W1D-Virtual-Watch.html'), (DIST, 'W1C-Labs.zip'),
    ]:
        expected = (folder / 'SHA256SUMS.txt').read_text().splitlines()
        digest = sha256((folder / name).read_bytes()).hexdigest()
        if f'{digest}  {name}' not in expected:
            raise ValueError(f'Checksum missing or incorrect for {name}')
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    if not re.fullmatch('[0-9a-f]{40}', rev):
        raise ValueError('Expected a Git commit')
    SITE.mkdir(exist_ok=False)
    index = (ROOT / 'site/index.html').read_text().replace('__REV__', rev)
    (SITE / 'index.html').write_text(index)
    for url, lab in [('fit', 'W1D-Fit-Lab.html'), ('virtual', 'W1D-Virtual-Watch.html')]:
        (SITE / url).mkdir()
        copyfile(PREVIEW / lab, SITE / url / 'index.html')
    watch_face(PREVIEW / 'W1D-Four-Color.3mf')
    with ZipFile(DIST / 'W1C-Labs.zip') as archive:
        for member, output in [
            ('assembly.jpg', 'assembly.jpg'),
            ('W1C-Watch-Lab.html', 'watch/index.html'),
            ('W1C-Power-Lab.html', 'power/index.html'),
        ]:
            target = SITE / output
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(archive.read(member))


if __name__ == '__main__':
    stage()
