# Building and publishing W1

Use a fresh checkout without spaces in the path. The generators overwrite local KiCad files and exports. Keep design changes in the Python and C++ sources, project settings and reviewed routing. The saved `pcb/route.out` paths include hand corrections. Running the experimental routers is optional.

## Build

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

For smaller builds use `make boards` for the four KiCad projects and electrical checks, `make mechanical` to add case geometry and the demo QR, or `make viewers` for those outputs plus the labs and four-color mockup. See [viewer development](tools/README.md) for print-only builds. `make check` runs the Rust verifier test and the power-cut model, as CI does. `make tests` adds the supply model and Renode tests. Different tool versions, identifiers and timestamps can change output bytes. Checksums identify a specific publication.

## Release files

| File | Contents |
| --- | --- |
| W1C-Labs.zip | Both standalone HTML viewers and the assembly preview |
| W1C-Print.zip | Four-color mockup, two 3MF variants, aligned STL set and printing notes |
| W1C-Mechanical.zip | STEP assembly, individual solids, fit samples and fit checks |
| W1C-Hardware.zip | Four KiCad projects with schematics, placement data, parts lists and baseline board views |
| W1C-Schematic.pdf | Rev C schematic |
| W1C-Checks.zip | KiCad reports, geometry, firmware simulation, power and QR results |
| SHA256SUMS.txt | SHA-256 for each of the six files above |

These are engineering previews. The allowlist in [package.py](tools/package.py) excludes manufacturing exports, raw emulator files and test binaries. Do not send these projects to a factory or flash test firmware. Review the [physical release gates](W1C/README.md#release-gates).

## Publish

Use a clean checkout of the current GitHub `main`. Review the generated assets with `make release`. Sign in with the GitHub CLI, replace the example tag with the next unused version and run the following.

```sh
make publish TAG=v0.2.0
```

The [publishing script](tools/publish.sh) rebuilds the files, verifies their checksums, creates a GitHub prerelease and starts [Publish W1 Labs](.github/workflows/pages.yml) from `main`. GitHub Pages allows deployments from that branch. The workflow downloads the released labs, checks the manifest and deploys the landing page and both viewers to [GitHub Pages](https://bddap-bot.github.io/w1/).

For a release created through GitHub's website, or to redeploy an existing release, run the workflow on `main` with the published tag. This also works from the command line.

```sh
gh workflow run pages.yml --ref main -f tag=v0.1.0
```

To preview locally, run `python3 tools/pages.py` once in a fresh build, then `python3 -m http.server --directory dist/pages`.
