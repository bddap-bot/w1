# Building and publishing W1

Use a fresh checkout without spaces in the path. The generators overwrite local KiCad files and exports. Keep design changes in the Python and C++ sources, project settings and reviewed routing. The saved `W1C/pcb/route.out` includes hand corrections. Running the experimental router is optional.

## Current D2 preview

Every push to `main` runs [D2 preview](.github/workflows/pages.yml). A manual run on the current `main` can retry a failed publication. It builds the fit and power reports, the solid four-color wrist model, the draft KiCad schematic and unrouted PCB template, the standalone Fit Lab and the WebAssembly virtual watch. The schematic ZIP has generated sources and Python check results. Run `python3 studies/W1D/electrical/check.py --kicad` locally after building D2 to render the PDF, run ERC and compare exported connectivity. Release tags use `d2-<full commit SHA>`. Keep these engineering previews separate from versioned hardware releases.

- The build has read-only access. It runs checks, uses the locked npm dependency tree and Python wheels, and retrieves the two historic Rev C labs using the pinned v0.1.0 archive digest.
- A separate job with contents write access uses the current run’s artifact only. It skips stale commits, compares the exact six allowed checksums and publishes a prerelease. It never checks out code, runs a downloaded script or overwrites release files. On rerun it verifies the published HTML matches.
- Only the Pages job gets Pages and OIDC write permissions. The `github-pages` environment should allow deployment from `main` alone. The site offers the current D2 print download, serves that release’s HTML at `fit/` and `virtual/`, and preserves the original `watch/`, `power/` and `assembly.jpg` URLs. PR checks cannot publish. No user tokens or signing keys are needed.

For a local build, run `nix-shell --run 'make preview'` or use rustup and the Python and npm setup below. The first Rust invocation installs the pinned compiler and two targets. Run `make simulate` separately for D2 Renode and scanner tests. The preview workflow compiles those Thumb binaries but ships neither them nor any private keys. Check `dist/preview/SHA256SUMS.txt` in its directory. After building Rev C locally or fetching the pinned archive and checksum per the workflow, run `python3 tools/pages.py` with a fresh `dist/pages` destination and serve with `python3 -m http.server --directory dist/pages`. Preview links target the checked-out commit.

## Rev C build

With [Nix](https://nixos.org/download/), [shell.nix](shell.nix) provides every build tool at a pinned version and installs the Python packages into `.venv`.

```sh
nix-shell --run 'make release'
(cd dist && sha256sum -c SHA256SUMS.txt)
```

Without Nix, the tested environment is Linux with GNU Make, Bash, Python 3.12, Node.js 24 and npm, KiCad 10.0.8 (CLI, footprints and pcbnew bindings), Inkscape 1.4 and ngspice 44. The board scripts expect KiCad footprints under `/usr/share/kicad/footprints` or in `KICAD10_FOOTPRINT_DIR`. Set `PCBNEW_PYTHON` if the interpreter with pcbnew differs from `/usr/bin/python3`.

For a complete release add Blender 4.3, ImageMagick with `convert`, Rust with rustup, Arm GNU tools and Renode 1.17.1. See the [firmware setup](W1C/firmware/README.md) for the emulator platform path.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r tools/requirements.txt
make release
(cd dist && sha256sum -c SHA256SUMS.txt)
```

For smaller builds use `make boards` for the Rev C KiCad project and electrical checks, `make mechanical` to add case geometry and the demo QR, or `make viewers` for those outputs plus both labs and the four-color mockup. See [viewer development](tools/README.md) for print-only builds. `make check` runs the D2 workspace tests, Rev C verifier and abstract power-cut model, as CI does. `make tests` adds the supply model and Renode tests. Different tool versions, identifiers and timestamps can change output bytes. Checksums identify a specific publication.

## Release files

| File | Contents |
| --- | --- |
| W1C-Labs.zip | Both standalone HTML viewers and the assembly preview |
| W1C-Print.zip | Four-color mockup, two 3MF variants, aligned STL set and printing notes |
| W1C-Mechanical.zip | STEP assembly, individual solids, fit samples and fit checks |
| W1C-Hardware.zip | Rev C KiCad project, schematic, placement data, parts list and board views |
| W1C-Schematic.pdf | Rev C schematic |
| W1C-Checks.zip | KiCad reports, geometry, firmware simulation, power and QR results |
| SHA256SUMS.txt | SHA-256 for each of the six files above |

These are engineering previews. The allowlist in [package.py](tools/package.py) excludes manufacturing exports, raw emulator files and test binaries. Do not send these files to a factory or flash test firmware. Review the [physical release gates](W1C/README.md#release-gates).

## Manual Rev C publication

For a separately reviewed Rev C release, run `make publish TAG=v0.2.0` with an unused version in a clean, authenticated checkout of the current GitHub `main`. This publishes the six reference assets and their checksums. It leaves the D2 site unchanged.
