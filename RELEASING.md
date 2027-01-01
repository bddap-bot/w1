# Build and publish W1

Start in the repository root. [shell.nix](shell.nix) pins the development tools. Run `nix-shell --run 'make check simulate verify'` to exercise all three targets.

For a standalone site build, use Python 3.12, Make, Bash, KiCad 10, rsvg-convert, Node 24, npm and rustup. The [toolchain file](rust-toolchain.toml) selects Rust and the WebAssembly and Thumb targets.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r tools/requirements.txt
make verify
python3 -m http.server --directory dist/pages
```

- `make hardware` regenerates and checks the fabrication package. Run `git diff --exit-code -- hardware` afterwards. Use `make route` to reroute from source and `make stock` for a live stock check.
- `make check` runs the firmware host tests. `make simulate` uses Arm GNU binutils and Renode with the [firmware workspace](firmware/). The repository shell supplies the emulator and its platform model.
- `make case` installs locked viewer dependencies and reads the current board geometry. A fit failure stops the build. Inspect the [case guide](case/README.md) and `dist/case/checks.txt` for measured-part limits and bench tests.
- `make virtual` builds the Rust lab for WebAssembly and runs its Node tests.
- `make verify` builds both, checks the print meshes and STEP assemblies, plots both board faces with KiCad, stages the offline kit, checks links and scripts, and validates a fresh SHA-256 manifest. Recheck a copied site with `sha256sum -c SHA256SUMS.txt` from its root. The manifest belongs to the specific build.
- Run `python3 tools/browser.py google-chrome` after verification to exercise the viewer in a WebGL 2 browser. Supply the Chromium executable name or path as the argument.

[Pages](.github/workflows/pages.yml) builds a read-only preview on pull requests and pushes to the development and main branches. The build checks hardware regeneration, runs device simulation, checks the viewer controls and uploads the site as an artifact. Only pushes to main can deploy it. Restrict the github-pages environment to main. The published site includes the complete case kit, assembly viewer and standalone virtual watch. No separate release or deployment credential is needed to run the local checks.
