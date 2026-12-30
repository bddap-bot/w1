# Watch Lab, Power Lab and four-colour mockup

Download the viewers and printable models from [GitHub Releases](https://github.com/bddap-bot/w1/releases). Open the HTML files locally in a browser. Watch Lab needs WebGL 2 and its clock and stopwatch run in JavaScript. The QR is public test data. Power Lab contains 684 precomputed ngspice results plus a separate average-current calculator.

## Rebuild from source

Run these commands from the repository root. `nix-shell --run 'make viewers'` supplies every tool. Without Nix, the viewer build uses Linux, Make, Python 3.12, Node.js 24 with npm, KiCad 10.0.8 with footprints and Python bindings, Inkscape 1.4 and ngspice. The board scripts use `/usr/bin/python3` for KiCad and read footprints from `/usr/share/kicad/footprints` or `KICAD10_FOOTPRINT_DIR`. Set `PCBNEW_PYTHON` if another interpreter provides `pcbnew`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r tools/requirements.txt
make viewers
```

`make viewers` installs the locked npm packages and regenerates the board data, case meshes, demo QR and power sweep needed to build both HTML files and the print models. The viewers, models and their intermediates go to `tools/dist/`. For the full set of release artifacts, follow the [project build instructions](../RELEASING.md) and run `make release`.

For the four-colour mockup alone, install the Python requirements and run `python3 tools/build.py print`. It reads the saved routes directly and skips the board rebuild. For quick iterations after a full viewer build, run `python3 tools/build.py TARGET` to reuse the existing inputs. Rebuild those inputs with `make viewers` after changing hardware sources.

| Target | Output | Inputs |
| --- | --- | --- |
| `power` | W1C-Power-Lab.html | Python standard library and generated `studies/Power/sweep.csv` |
| `print` | W1C-Four-Color.3mf, W1C-PrusaSlicer.3mf and four aligned STLs | Python packages and `W1C/pcb/route.out` |
| `watch` | W1C-Watch-Lab.html and print files | Print dependencies, npm packages, KiCad CLI, Inkscape, generated boards, case meshes and QR |
| `all` (default) | Power, print and watch | Combined requirements above |
| `render` | W1C-Assembly-and-Print.png plus watch and print | Watch dependencies and Blender 4.3 |

## How the assets are built

- [mock.py](mock.py) reads the reference board's stored routing, clips the visible traces to the case openings and enlarges them for a 0.4 mm nozzle. It checks solid volumes, overlaps and connectivity. [three_mf.py](three_mf.py) exports a four-component model, validates it with lib3mf and adds Bambu-style part metadata. [prusa.py](prusa.py) converts this model to four volumes in one object for PrusaSlicer.
- [data.py](data.py) exports each of the four KiCad board variants to SVG, rasterizes their layers and packages the textures, BOM, public demo QR and STL meshes. [app.js](app.js) builds the interactive scene. The hardware variants appear in PCB mode. Assembly and print modes use the 48 × 45 mm Rev C board. Component envelopes, antenna and fasteners are illustrative.
- [build.py](build.py) embeds those assets and the bundled script in [base.html](base.html). It also embeds the power sweep into [power.html](power.html). To regenerate the sweep, run [study.py](../studies/Power/study.py) with ngspice from its own directory.
- [studio.py](studio.py) renders the assembly and print side by side.

Edit the board generators and reviewed routes in source. The rebuild overwrites generated KiCad files and CAD exports. Board datums, case dimensions, the LCD bend and the number of power scenarios are specific to this revision. Updated geometry can require matching changes to the generators.

The appearance model is solid. Import the four parts together with their original offsets, set the flat back on the bed and inspect the filament assignments before slicing. The suggested slot order is graphite, green, brass and ivory. A 0.20 mm first layer and 0.20 mm subsequent layers preserve the model's colour boundaries. There is no printer profile or machine code in the 3MF files.

## Third-party software

Watch Lab embeds [Three.js](https://github.com/mrdoob/three.js) and [fflate](https://github.com/101arrowz/fflate), each under its own MIT licence. The build copies both copyright and permission notices into the HTML. Other build tools and Python packages retain their respective licences.
