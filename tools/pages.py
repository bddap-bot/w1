"""Stage just the files built and checked for the W1 site."""
import hashlib
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import zipfile

from PIL import Image

import batch

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT/'dist'
PAGES = DIST/'pages'
CASE = PAGES/'case'
RENDERS = ['perspective.png', 'reverse.png', 'exploded.png']
FILES = RENDERS + ('watch.step charging.step frame.stl frame.3mf checks.txt pattern.svg viewer.html '
         'front.png back.png north.png side.png sections.png wiring.png').split()


class Links(HTMLParser):
    def __init__(self, directory):
        super().__init__()
        self.directory = directory
        self.links = set()

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key not in ('href', 'src'):
                continue
            if tag == 'a' and key == 'href':
                self.links.add(value)
                if value.startswith(('https://', '#')):
                    continue
            path = self.directory/value
            assert path.resolve().is_relative_to(PAGES) and path.is_file() and path.stat().st_size, value


def package(rev):
    CASE.mkdir()
    for name in FILES:
        path = CASE/name
        shutil.copyfile(DIST/'case'/name, path)
        assert path.stat().st_size > 100
        if path.suffix == '.png':
            with Image.open(path) as image:
                if name in RENDERS:
                    assert image.width >= 1600
                image.verify()
    readme = (ROOT/'case/README.md').read_text().replace('https://bddap-bot.github.io/w1/case/', '')
    readme = readme.replace('../RELEASING.md', f'https://github.com/bddap-bot/w1/blob/{rev}/RELEASING.md')
    readme = readme.replace('(thermal.py)', f'(https://github.com/bddap-bot/w1/blob/{rev}/case/thermal.py)')
    for link in re.findall(r'\]\(([^)]+)\)', readme):
        if not link.startswith('https://'):
            assert link in FILES, link
    (CASE/'README.md').write_text(readme)
    archive = PAGES/'case.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for path in sorted(CASE.iterdir()):
            z.write(path, path.name)
    with zipfile.ZipFile(archive) as z:
        assert set(z.namelist()) == set(FILES+['README.md'])
        for name in z.namelist():
            assert z.read(name) == (CASE/name).read_bytes()
    print('Case kit validated including', len(FILES), 'generated files')


def board_plots():
    """KiCad assembly plots viewed from each side. Crop out the carrier."""
    import io
    import xml.etree.ElementTree as ET
    import tempfile

    import sys
    sys.path.insert(0, str(ROOT/'hardware'))
    import board

    refs = board.placement()
    # Centre the finished board and keep the slots visible on every edge.
    ppm = 60
    size = round(board.FRAME * ppm)
    margin = board.SLOT + .5
    left, top = [round((-offset-margin)*ppm) for offset in (board.FRAME_X, board.FRAME_Y)]
    crop = left, top, size-left, size-top
    out = PAGES/'board'
    out.mkdir()
    for name, side in [('front', 'F'), ('rear', 'B')]:
        with tempfile.TemporaryDirectory() as folder:
            svg = Path(folder)/'board.svg'
            subprocess.run(['kicad-cli', 'pcb', 'export', 'svg', '--mode-single',
                            '--page-size-mode', '2', '--exclude-drawing-sheet',
                            '--drill-shape-opt', '0', '-l', side+'.Fab,Edge.Cuts',
                            *(['--mirror'] if side == 'B' else []), '-o', svg,
                            ROOT/'hardware/W1.kicad_pcb'], check=True)
            tree = ET.parse(svg)
        # The Fab labels on 0402 bodies are taller than their outlines.
        # Scale each KiCad stroke group about its own centre for this plot.
        labels = ET.Element('{http://www.w3.org/2000/svg}g', fill='none')
        boxes = {}
        groups = [(parent, child) for parent in tree.iter()
                  for child in parent.findall('{*}g[@class="stroked-text"]')]
        for parent, group in groups:
            parent.remove(group)
            ref = group.findtext('{*}desc')
            mounted, u, v, _ = refs[ref]
            assert mounted == side and ref not in boxes, ref
            points = [tuple(map(float, pair)) for path in group.iterfind('{*}path')
                      for pair in re.findall(r'[ML]([\d.]+) ([\d.]+)', path.attrib['d'])]
            x, y = [(max(v)+min(v))/2 for v in zip(*points)]
            expected = u if name == 'front' else board.WIDTH-u
            assert abs(x+board.FRAME_X-expected) < .1, (name, ref, x)
            assert abs(y+board.FRAME_Y-(board.HEIGHT-v)) < .1, (name, ref, y)
            scale = .52 if ref.startswith(('R', 'C', 'D')) else .75
            group.set('transform', f'translate({x} {y}) scale({scale}) translate({-x} {-y})')
            group.set('stroke', '#152a35')
            group.set('stroke-width', '.09')
            # Lay labels over polarity marks and body lines, on white.
            pad = .68 if board.PARTS[ref].item.footprint == 'SOD-523' else .18
            w, h = [scale*(max(v)-min(v)+pad) for v in zip(*points)]
            boxes[ref] = x-w/2, y-h/2, x+w/2, y+h/2
            ET.SubElement(labels, '{http://www.w3.org/2000/svg}rect', fill='white',
                          x=str(x-w/2), y=str(y-h/2), width=str(w), height=str(h))
            labels.append(group)
        missing = {r for r, p in refs.items() if p[0] == side} - boxes.keys()
        assert not missing, (name, missing)
        for group in tree.iterfind('.//{*}g[@style]'):
            group.set('style', re.sub(r'stroke:#[0-9A-Fa-f]{6}', 'stroke:#58a39c', group.get('style')))
        tree.getroot().append(labels)
        png = subprocess.check_output(['rsvg-convert', '-w', str(size), '-b', 'white'],
                                      input=ET.tostring(tree.getroot()))
        with Image.open(io.BytesIO(png)) as image:
            assert image.size == (size, size)
            plot = image.crop(crop)
            gray = plot.convert('L')
            labels_seen = []
            for ref, box in boxes.items():
                region = tuple(round(p*ppm)-d for p, d in zip(box, (left, top)*2))
                x0, y0, x1, y1 = region
                assert 0 < x0 < x1 < gray.width and 0 < y0 < y1 < gray.height, (name, ref)
                for a, b, c, d in labels_seen:
                    assert x0 >= c or x1 <= a or y0 >= d or y1 <= b, (name, ref)
                labels_seen.append(region)
                assert sum(gray.crop(region).histogram()[:80]) > 40, (name, ref)
            # The outer slots run along all four edges.
            w, h = gray.size
            for strip in [(0, 0, ppm, h), (w-ppm, 0, w, h), (0, 0, w, ppm), (0, h-ppm, w, h)]:
                assert sum(gray.crop(strip).histogram()[:200]) > 500, (name, strip)
            plot.save(out/(name+'.png'))
        print(name, len(boxes), 'component references')


def main():
    if PAGES.exists():
        shutil.rmtree(PAGES)
    PAGES.mkdir()
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    assert re.fullmatch('[a-f0-9]{40}', rev)
    package(rev)
    board_plots()
    virtual = DIST/'virtual.html'
    assert virtual.stat().st_size > 10000 and '__WASM__' not in virtual.read_text()
    shutil.copyfile(virtual, PAGES/virtual.name)
    assert (PAGES/virtual.name).read_bytes() == virtual.read_bytes()
    # Public link in the firmware guide.
    (PAGES/'virtual').mkdir()
    (PAGES/'virtual/index.html').write_text(
        '<meta http-equiv="refresh" content="0;url=../virtual.html"><a href="../virtual.html">Virtual watch</a>')
    for page in [CASE/'viewer.html', PAGES/virtual.name]:
        Links(page.parent).feed(page.read_text())
        scripts = re.findall('<script>(.*?)</script>', page.read_text(), re.S)
        assert scripts, page
        for script in scripts:
            subprocess.run(['node', '--check', '-'], input=script, text=True, check=True)
    report = (CASE/'checks.txt').read_text()
    dims = re.search(r'W1 closed nominal \[([^\]]+)\]', report).group(1).split()
    assert len(dims) == 3
    template = (ROOT/'site/index.html').read_text()
    dimensions = ' × '.join(f'{float(d):.1f}' for d in dims)
    html = template.replace('__DIMENSIONS__', dimensions).replace('__REV__', rev)
    (PAGES/'index.html').write_text(html)
    shared = batch.write(PAGES, rev, dimensions, re.search('<style>.*?</style>', template, re.S).group(0))
    Links(PAGES).feed(shared)
    assert '__' not in shared
    with (PAGES/'SHA256SUMS.txt').open('w') as f:
        for path in sorted(PAGES.rglob('*')):
            if path.is_file() and path.name != 'SHA256SUMS.txt':
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                print(digest, path.relative_to(PAGES), sep='  ', file=f)
    index = Links(PAGES)
    index.feed(html)
    assert {'virtual.html', 'case/viewer.html', 'case.zip', 'case/checks.txt',
            'board/front.png', 'board/rear.png'} <= index.links
    assert {'case/perspective.png', 'case/reverse.png', 'case/exploded.png'} <= index.links
    print('Verified site links, offline scripts and images')


if __name__ == '__main__':
    main()
