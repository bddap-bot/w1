"""Embed the compiled Rust simulation and its notices in an offline page."""
import base64
import html
import json
import os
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
# Panic locations can expose the build machine's registry or vendor directory.
# Use name and version even when a vendor folder omits the version.
folders = {Path(p['manifest_path']).parent: f"/cargo/{p['name']}-{p['version']}"
           for p in metadata['packages'] if (p['source'] or '').startswith('registry+')}
remaps = [f'--remap-path-prefix={src}={dst}' for src,dst in folders.items()]
build = ['cargo', 'build', '--release', '--locked', '--target', WASM, '-p', 'w1-lab']
env = os.environ.copy()
if 'CARGO_ENCODED_RUSTFLAGS' in env or 'RUSTFLAGS' in env:
    # Environment flags override Cargo config. Keep paths containing spaces intact.
    flags = env.get('CARGO_ENCODED_RUSTFLAGS', '\x1f'.join(env.get('RUSTFLAGS', '').split()))
    env['CARGO_ENCODED_RUSTFLAGS'] = '\x1f'.join(([flags] if flags else []) + remaps)
    subprocess.run(build, cwd=ROOT, env=env, check=True)
else:
    # Cargo ignores build.rustflags when target-specific flags take priority.
    subprocess.run([*build, '--config', 'build.rustflags=' + json.dumps(remaps)], cwd=ROOT, check=True)
    wasm = binary.read_bytes()
    if any(os.fsencode(path) in wasm for path in folders):
        subprocess.run([*build, '--config', f'target.{WASM}.rustflags=' + json.dumps(remaps)],
                       cwd=ROOT, check=True)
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
watch = OUT / 'W1D-Virtual-Watch.html'
watch.write_text(page.replace('__WASM__', base64.b64encode(binary.read_bytes()).decode()))
subprocess.run(['node', 'lab/test.mjs', binary, watch], cwd=ROOT, check=True)
