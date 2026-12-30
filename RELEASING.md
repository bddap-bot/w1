# Building and publishing W1

Use a fresh checkout without spaces in the path. The generators overwrite local KiCad files and exports. Keep design changes in the Python and C++ sources, project settings and reviewed routing. The saved `pcb/route.out` paths include hand corrections. Running the experimental routers is optional.

## Build

The tested environment is Linux with GNU Make, Bash, Python 3.12, Node.js 24 and npm, KiCad 10.0.8 (CLI, footprints and pcbnew bindings), Inkscape 1.4 and ngspice 44. The board scripts expect KiCad libraries under `/usr/share/kicad`. Set `PCBNEW_PYTHON` if the interpreter with pcbnew differs from `/usr/bin/python3`.

For a complete release add Blender 4.3, ImageMagick with `convert`, Rust with rustup, Arm GNU tools and Renode 1.17.1. See the [firmware setup](W1C/firmware/README.md) for the emulator platform path.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r tools/requirements.txt 'cryptography>=40'
rustup target add thumbv7em-none-eabihf
make release
(cd dist && sha256sum -c SHA256SUMS.txt)
```

For smaller builds use `make boards` for the four KiCad projects and electrical checks, `make mechanical` to add case geometry and the demo QR, or `make viewers` for those outputs plus the labs and four-color mockup. See [viewer development](tools/README.md) for print-only builds. `make tests` runs the supply and interruption models, Rust verifier and Renode tests. Different tool versions, identifiers and timestamps can change output bytes. Checksums identify a specific publication.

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

Start from a clean commit already on GitHub. Review the archives and replace the sample tag with the next unused version. With the GitHub CLI authenticated, run the following from the repository root.

```sh
tag=v0.2.0
test -z "$(git status --porcelain)" &&
  (cd dist && sha256sum -c SHA256SUMS.txt) &&
  gh release create "$tag" --target "$(git rev-parse HEAD)" --prerelease \
    --title "W1 $tag" --notes "Engineering preview only. Do not fabricate or flash." \
    dist/W1C-{Labs,Print,Mechanical,Hardware,Checks}.zip \
    dist/W1C-Schematic.pdf dist/SHA256SUMS.txt
```

Publishing triggers [Publish W1 Labs](.github/workflows/pages.yml). It downloads the released labs, verifies the archive against the manifest and deploys the landing page and both labs to [GitHub Pages](https://bddap-bot.github.io/w1/). There is no generated site branch. To redeploy, run the workflow manually on main with the published tag. For local preview, run `python3 tools/pages.py` once in a fresh build, then `python3 -m http.server --directory dist/pages`.
