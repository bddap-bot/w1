"""Embed the compiled Rust simulation and its notices in an offline page."""
import base64
import html
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'dist/W1D'
WASM = 'wasm32-unknown-unknown'


def cargo(*args):
    return subprocess.check_output(['cargo', *args, '--locked'], cwd=ROOT, text=True)


metadata = json.loads(cargo('metadata', '--filter-platform', WASM, '--format-version', '1'))
target = Path(metadata['target_directory'])
binary = target / WASM / 'release/w1_lab.wasm'
subprocess.run(['node', 'lab/test.mjs', binary], cwd=ROOT, check=True)
notices = [(ROOT.parent / 'LICENSE-MIT').read_text()]
normal = set(cargo('tree', '--target', WASM, '-p', 'w1-lab', '--prefix', 'none',
                   '--format', '{p}', '--edges', 'normal').splitlines())
for p in sorted(metadata['packages'], key=lambda p:p['name']):
    key = p['name'] + ' v' + p['version']
    if key not in normal or p['source'] is None:
        continue
    folder = Path(p['manifest_path']).parent
    notice = next(folder / n for n in ('LICENSE-MIT', 'LICENSE', 'LICENSE-APACHE') if (folder / n).is_file())
    notices.append(key + '\n' + notice.read_text())
sysroot = Path(subprocess.check_output(['rustc', '--print', 'sysroot'], text=True).strip())
rust_mit = sysroot / 'share/doc/rust/licenses/MIT.txt'
if rust_mit.is_file():
    notices.append('Rust standard library\n' + rust_mit.read_text())
else:
    notices.append('Rust standard library · Copyright The Rust Project Developers · MIT OR Apache-2.0')
assert any('ed25519-dalek v' in x for x in notices)
page = (ROOT / 'lab/index.html').read_text().replace('__NOTICES__', html.escape('\n\n'.join(notices)))
OUT.mkdir(exist_ok=True, parents=True)
(OUT / 'W1D-Virtual-Watch.html').write_text(page.replace('__WASM__', base64.b64encode(binary.read_bytes()).decode()))
