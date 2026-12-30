# Watch Lab, Power Lab and four-colour mockup

The [downloads](../downloads/) directory contains ready-to-use files. Open the HTML files locally in a browser. Watch Lab needs WebGL 2 and its clock and stopwatch run in JavaScript. The QR is public test data. Power Lab contains 684 precomputed ngspice results plus a separate average-current calculator.

## Rebuild from source

Start in this directory. The full build was tested with Python 3.12, Node.js 24 with npm, KiCad CLI 10.0.8 and Inkscape 1.4 on Linux. Ensure `kicad-cli` and `inkscape` are on PATH. Blender 4.3 is optional for the studio render.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
npm ci
python build.py
```

Build products and intermediates go to `tools/dist/`. The prepared downloads and hardware sources are left untouched. To rebuild one target, supply a name to `build.py`.

| Target | Output | Requirements |
| --- | --- | --- |
| `power` | W1C-Power-Lab.html | Python standard library and [sweep.csv](../studies/Power/sweep.csv) |
| `print` | W1C-Four-Color.3mf, W1C-PrusaSlicer.3mf and four aligned STLs | Python packages in requirements.txt |
| `watch` | W1C-Watch-Lab.html and print files | Print dependencies, npm dependencies, KiCad CLI and Inkscape |
| `all` (default) | Power, print and watch | Combined requirements above |
| `render` | W1C-Assembly-and-Print.png plus watch and print | Watch dependencies and Blender |

## How the assets are built

- [mock.py](mock.py) reads the reference board's stored routing, clips the visible traces to the case openings and enlarges them for a 0.4 mm nozzle. It checks solid volumes, overlaps and connectivity. [three_mf.py](three_mf.py) exports a four-component model, validates it with lib3mf and adds Bambu-style part metadata. [prusa.py](prusa.py) converts this model to four volumes in one object for PrusaSlicer.
- [data.py](data.py) exports each of the four KiCad board variants to SVG, rasterizes their layers and packages the textures, BOM, public demo QR and STL meshes. [app.js](app.js) builds the interactive scene. The hardware variants appear in PCB mode. Assembly and print modes use the 48 × 45 mm Rev C board. Component envelopes, antenna and fasteners are illustrative.
- [build.py](build.py) embeds those assets and the bundled script in [base.html](base.html). It also embeds the power sweep into [power.html](power.html). To regenerate the sweep, run [study.py](../studies/Power/study.py) with ngspice from its own directory.
- [studio.py](studio.py) renders the assembly and print side by side.

Keep the router files, PCB files and CAD exports in sync after editing a layout. Board datums, case dimensions, the LCD bend and the number of power scenarios are specific to this revision. Updated geometry can require matching changes to the generators.

The appearance model is solid. Import the four parts together with their original offsets, set the flat back on the bed and inspect the filament assignments before slicing. The suggested slot order is graphite, green, brass and ivory. A 0.20 mm first layer and 0.20 mm subsequent layers preserve the model's colour boundaries. There is no printer profile or machine code in the 3MF files.

## Third-party software

Watch Lab embeds [Three.js](https://github.com/mrdoob/three.js) and [fflate](https://github.com/101arrowz/fflate), each under its own MIT licence. The build copies both copyright and permission notices into the HTML. Other build tools and Python packages retain their respective licences.
