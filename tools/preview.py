"""Package only the D2 study exports. Never include the working tree or target/."""
from base64 import b64decode
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import posixpath
import re
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'dist/W1D'
DEST = ROOT / 'dist/preview'
MEDIA = ['W1D-Fit-Lab.html', 'W1D-Four-Color.3mf', 'W1D-Print.zip', 'W1D-Virtual-Watch.html']
CAD = ['D2.step', 'D2-board.step', 'D2.json', 'rail.txt', 'D2-fixture.zip']


# Offline capture commands and the complete local imports of their self-tests.
CAPTURE_DIR = Path('studies/W1D/electrical')
ANALYZERS = ('lcd_capture.py', 'rail_capture.py', 'usb_capture.py', 'usb_inrush.py')
CAPTURE_FILES = (*ANALYZERS, 'scope.py', 'input_power.py', 'usb_filter.py')


def check_capture_files(archive):
    expected = {(CAPTURE_DIR / name).as_posix() for name in CAPTURE_FILES}
    found = [n for n in archive.namelist() if n.startswith('studies/') or n.endswith('.py')]
    if len(found) != len(expected) or set(found) != expected:
        raise ValueError('Unexpected, duplicate or missing trace tool')
    for member in expected:
        if archive.read(member) != (ROOT / member).read_bytes():
            raise ValueError(f'Trace tool differs from source at {member}')


def test_capture_files():
    """Run only allowlisted checkout sources, isolated from the rest of the tree."""
    with TemporaryDirectory() as tmp:
        scripts = Path(tmp) / CAPTURE_DIR
        scripts.mkdir(parents=True)
        for name in CAPTURE_FILES:
            copyfile(ROOT / CAPTURE_DIR / name, scripts / name)
        python = [sys.executable, '-E', '-s', '-S', '-B']
        for name in ANALYZERS:
            subprocess.run([*python, CAPTURE_DIR / name, '--self-test'], cwd=tmp, check=True)

        # Exercise CLI output on a UTF-8 BOM and CRLF input. Raw bytes must
        # be fingerprinted before newline or encoding conversion.
        fixture = Path(tmp) / 'synthetic.csv'

        def verify(name, data, flags, status, settings):
            fixture.write_bytes(data)
            run = subprocess.run([*python, CAPTURE_DIR / name, fixture, *flags.split()],
                                 cwd=tmp, stdout=subprocess.PIPE)
            if run.returncode != status:
                raise ValueError(f'Unexpected {name} status {run.returncode}')
            record = json.loads(run.stdout)['record']
            hashes = {f: sha256((scripts / f).read_bytes()).hexdigest()
                      for f in (name, 'scope.py')}
            if record != dict(csv_sha256=sha256(data).hexdigest(), csv_bytes=len(data),
                              code_sha256=hashes, settings=settings):
                raise ValueError(f'Untraceable {name} result')

        lcd = subprocess.check_output([*python, '-c',
            'from lcd_capture import synthetic; print(chr(10).join(synthetic()))'], cwd=scripts)
        verify('lcd_capture.py', lcd, '--rails-v -0.5 4 --error-mv 3 --unseen-mv 2 --time-ns 2',
               0, dict(rails_v=[-.5, 4], error_mv=3, unseen_mv=2, time_ns=2))
        pin = ['time_us,U4.15_V,clipped']
        pin.extend(f'{n/100},{5.49 if n <= 0 else 0},0' for n in range(-500, 25001))
        verify('usb_capture.py', '\r\n'.join(pin).encode('utf-8-sig'),
               '--pin U4.15 --rails-v -0.5 6 --error-mv 1 --unseen-mv 2',
               1, dict(pin='U4.15', rails_v=[-.5, 6], error_mv=1, unseen_mv=2))
        port = ['time_us,J2_A,clipped']
        port.extend(f'{n},{0 if n < 0 else .2 if n < 500 else .02},0' for n in range(-100, 100001))
        verify('usb_inrush.py', '\r\n'.join(port).encode('utf-8-sig'),
               '--rails-a -0.5 1 --error-ma 1 --unseen-ma 2',
               1, dict(rails_a=[-.5, 1], error_ma=1, unseen_ma=2))
        rail = subprocess.check_output([*python, '-c',
            'from rail_capture import synthetic; print(chr(10).join(synthetic("partial")))'], cwd=scripts)
        verify('rail_capture.py', rail, '--expect cycle --rails-v -0.5 5 --error-mv 3 --unseen-mv 2 --time-us 1',
               1, dict(expect='cycle', rails_v=[-.5, 5], error_mv=3, unseen_mv=2, time_us=1))
        print('Four offline analyzers verified against synthetic records and exact input bytes.')


def notes(archive, rev, *, electrical=False):
    """Keep the checks and harness pinout together in either download."""
    study = ROOT / 'studies/W1D'
    docs = {study / name: 'notes/'+name for name in (
        'README.md', 'assembly.md', 'display.md', 'enclosure.md', 'power.md', 'print.md', 'review.md')}
    for name in ('README.md', 'board.md', 'bom.md', 'fixture.md', 'first-article.md', 'pins.csv'):
        docs[study / 'electrical' / name] = name if electrical else 'notes/electrical/'+name

    if electrical:
        for name in CAPTURE_FILES:
            docs[ROOT / CAPTURE_DIR / name] = (CAPTURE_DIR / name).as_posix()

    def link(match):
        href = match[1]
        if href.startswith(('https://', 'http://', '#')):
            return href
        path, mark, anchor = href.partition('#')
        target = (source.parent / path).resolve(strict=True)
        if target in docs:
            dest = posixpath.relpath(docs[target], posixpath.dirname(member) or '.')
        else:
            # Source files outside the document set stay on the exact revision.
            kind = 'tree' if target.is_dir() else 'blob'
            dest = f'https://github.com/bddap-bot/w1/{kind}/{rev}/'+quote(target.relative_to(ROOT).as_posix())
        return dest+mark+anchor

    for source, member in docs.items():
        if source.suffix == '.md':
            archive.writestr(member, re.sub(r'(?<=\]\()([^\s)]+)(?=\))', link, source.read_text()))
        else:
            archive.write(source, member)


def electrical_inputs():
    # Include only the patterns used by this board. Never glob a developer's library.
    pcb = (OUT / 'electrical/W1D.kicad_pcb').read_text()
    patterns = re.findall(r'\(footprint "W1D:(\w+)"', pcb)
    if not patterns or len(patterns) != pcb.count('(footprint '):
        raise ValueError('Unrecognized footprint library')
    yield from ('W1D.kicad_pro', 'W1D.kicad_dru', 'W1D.kicad_pcb', 'W1D.kicad_sch', 'W1D.kicad_sym',
                'sym-lib-table', 'fp-lib-table', 'design.json', 'layout.json',
                'BOM-review.csv', 'placement-audit.csv', 'checks.json')
    for package in sorted(set(patterns)):
        yield f'W1D.pretty/{package}.kicad_mod'


def check_kit(archive, expected):
    """Check the complete inert kit inventory and match its report to this build."""
    parts = {'01-tray', '02-bezel', '03-cover', '04-back', '05-board-rest', '05-board-pressed',
             '06-key-0.05', '06-key-0.15', '07-reset-0.05', '07-reset-0.15', '08-height-gauge', '09-tab'}
    members = {name+'.stl' for name in parts}
    members.update(('checks.json', 'README.md', 'D2-inert.step', 'LICENSE-MIT', 'LICENSE-APACHE'))
    names = archive.namelist()
    if len(names) != len(members) or set(names) != members or archive.testzip():
        raise ValueError('Missing, duplicate, unexpected or damaged fit kit member')
    if any(not item.file_size for item in archive.infolist()):
        raise ValueError('Empty fit kit member')
    if json.loads(archive.read('checks.json')) != expected:
        raise ValueError('Fit kit and CAD checks disagree')


def package():
    rev = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    html = (OUT / MEDIA[0]).read_bytes()
    packed = re.search(rb'id="cad"[^>]*>([^<]+)', html)
    if not packed or decompress(b64decode(packed[1], validate=True)) != (OUT / 'scene.json').read_bytes():
        raise ValueError('Lab does not embed this build of the watch')
    with ZipFile(OUT / MEDIA[2]) as z:
        if z.testzip() or z.read(MEDIA[1]) != (OUT / MEDIA[1]).read_bytes():
            raise ValueError('Exported 3MF and print archive disagree')
    model = json.loads((OUT / 'D2.json').read_text())
    dims = model['outside_mm']
    if ' × '.join(map(str, dims))+' mm' not in (ROOT / 'site/index.html').read_text():
        raise ValueError('Print dimensions on site disagree with CAD')
    DEST.mkdir(exist_ok=True)
    for name in MEDIA:
        copyfile(OUT / name, DEST / name)
    kit = DEST / 'W1D-Enclosure.zip'
    copyfile(OUT / 'D2-enclosure.zip', kit)
    with ZipFile(kit) as z:
        check_kit(z, model['enclosure'])
    with ZipFile(OUT / 'D2-fixture.zip') as z:
        if z.testzip() or len(json.loads(z.read('checks.json'))['contacts']) != 14:
            raise ValueError('Damaged fixture study')
    cad = DEST / 'W1D-D2-Fit.zip'
    with ZipFile(cad, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
        for name in CAD:
            z.write(OUT / name, name)
        for name in ['LICENSE-MIT', 'LICENSE-APACHE']:
            z.write(ROOT / name, name)
        notes(z, rev)
        z.writestr('READ-ME.txt', f"""W1 D2 · unbuilt fit study · {' × '.join(map(str, dims))} mm
https://github.com/bddap-bot/w1/tree/{rev}/studies/W1D

D2.step includes the shell. D2-board.step is the bench assembly.
See notes/enclosure.md and W1D-Enclosure.zip for the split case and inert test assembly.
For the solid four-color dummy use the separate W1D-Print.zip.
D2-fixture.zip has four inert gauges for the rear contacts. No power or spring load.
D2.json records nominal fit. Power calculations in rail.txt are estimates.
Do not fabricate, fit a live cell or flash firmware from this study.
""")
    with ZipFile(cad) as z:
        if z.testzip():
            raise ValueError('Damaged CAD archive')
    test_capture_files()
    electrical = DEST / 'W1D-Electrical.zip'
    with ZipFile(electrical, 'w', compression=ZIP_DEFLATED, compresslevel=9) as z:
        for name in electrical_inputs():
            z.write(OUT / 'electrical' / name, name)
        if json.loads((OUT / 'electrical/checks.json').read_text())['kicad']:
            for name in ('erc.txt', 'W1D-Schematic.pdf'):
                z.write(OUT / 'electrical' / name, name)
        notes(z, rev, electrical=True)
        for name in ['LICENSE-MIT', 'LICENSE-APACHE']:
            z.write(ROOT / name, name)
        inspector = ROOT / 'studies/W1D/electrical/inspector.py'
        z.writestr('Board.html', subprocess.check_output([sys.executable, inspector]))
        z.writestr('SOURCE.txt', f'Routed engineering layout and draft schematic. No fabrication.\nhttps://github.com/bddap-bot/w1/tree/{rev}/studies/W1D/electrical\n')
    with ZipFile(electrical) as z:
        check_capture_files(z)
        if z.testzip():
            raise ValueError('Damaged schematic archive')
    with (DEST / 'SHA256SUMS.txt').open('w') as sums:
        for name in sorted([*MEDIA, cad.name, electrical.name, kit.name]):
            print(sha256((DEST / name).read_bytes()).hexdigest(), name, sep='  ', file=sums)


if __name__ == '__main__':
    package()
