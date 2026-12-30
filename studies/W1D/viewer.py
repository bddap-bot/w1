"""Build the standalone Rev D viewer from the CAD scene and existing lab dependencies."""

import base64
import gzip
import json
import subprocess
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'electrical'))
from design import design

ROOT = HERE.parents[1]
TOOLS = ROOT / 'tools'
DIST = ROOT / 'dist/W1D'


def main():
    data = (DIST / 'scene.json').read_bytes()
    pins, circuit = design()
    facts = json.dumps(dict(
        fit=json.loads((DIST / f"{json.loads(data)['id']}.json").read_text()),
        circuit={ref: asdict(part) for ref, part in circuit.items()},
        modes={row['pad']: row['mode'] for row in pins},
    ), separators=(',', ':')).replace('<', r'\u003c')
    modules = TOOLS / 'node_modules'
    esbuild = modules / '.bin/esbuild'
    if not esbuild.exists():
        raise SystemExit('Install the lab dependencies with npm --prefix tools ci')
    bundle = subprocess.run(
        [esbuild, '--bundle', '--minify', '--sourcefile=viewer.js', '--legal-comments=none'],
        input=(HERE / 'viewer.js').read_bytes(), cwd=TOOLS, check=True, stdout=subprocess.PIPE,
    ).stdout.decode()
    notices = '\n'.join((modules / name / 'LICENSE').read_text() for name in ('fflate', 'three'))
    template = (HERE / 'viewer.html').read_text()
    html = template.replace('__CAD__', base64.b64encode(gzip.compress(data, mtime=0)).decode())
    html = html.replace('__FACTS__', facts)
    html = html.replace('__SCRIPT__', f'/*\n{notices}\n*/\n{bundle}'.replace('</script', r'<\/script'))
    destination = DIST / 'W1D-Fit-Lab.html'
    destination.write_text(html, encoding='utf-8')
    print(destination)


if __name__ == '__main__':
    main()
