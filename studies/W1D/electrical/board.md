# D2 mechanical PCB template

**Incomplete, unrouted, and unsuitable for fabrication.** The template transfers the case constraints and rear fixture contacts into KiCad 10. There is no component layout, stackup specification, impedance target, routed circuit or manufacturing data.

Build from the repository root. The first two steps create the CAD scene and [electrical design](README.md). The third uses only the Python standard library unless you append `--kicad`.

```sh
python3 studies/W1D/fit.py
python3 studies/W1D/electrical/check.py
python3 studies/W1D/electrical/board.py
```

Open `dist/W1D/electrical/W1D.kicad_pcb` beside the generated schematic. Regeneration replaces the template. Preserve changes in the source generators.

## Geometry

Dimensions are in millimeters. From the display side, the CAD origin is the PCB center and +Y points toward twelve o'clock. KiCad receives `(100 + x, 100 − y)`. The generator finds closed boundaries on the tessellated board and pad faces, checks their nominal dimensions and restores the rounded profiles as lines and true circular arcs.

| Feature | Geometry in CAD coordinates |
| --- | --- |
| Board | 43.90 × 29.40 × 0.80, R1.70 corners |
| Flex opening | 1.78 × 10.92, R0.45 corners, centered at (+10.74, 0) |
| Acoustic inlet H1 | Ø0.60 unplated drill at (+11.15, −7.15). Incorporate this bore into the final microphone land pattern exactly once. |
| Radio exclusion | Full width from Y = +10.90 to +14.70. Tracks, vias, pads and copper pours prohibited on all four copper layers. |
| TP1–14 | Locked rear contacts, 0.95 square with R0.22 corners at 1.27 pitch. Open rear mask, no paste. |

The radio body extends into the strip by design, so the keepout permits footprint bodies. Review footprint graphics, exposed metal and every copper layer manually before any layout signoff. Test actual RF performance on the wrist. The layer count and total thickness are provisional.

## Contact order

Read from the display side, left to right. Reverse the order when looking directly at the rear with twelve o'clock up. TP1 and TP8 both start at X = −1.10. Each contact uses its schematic symbol path and global net. The single-pad footprints have no electrical connection to the board electronics at this stage.

| Row | Y | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TP1–7 | −11.88 | SWDCLK | SWDIO | GND | RESET | VTREF | GND | AUX1 |
| TP8–14 | −13.15 | AUX2 | AUX3 | AUX4 | AUX5 | AUX6 | GND | VMON |

## What the optional check verifies

Run `python3 studies/W1D/electrical/board.py --kicad`. KiCad loads a temporary copy, measures the board and area with cutouts, then saves a copy through its DRC command. The script checks the resulting contacts, net names, coordinates, schematic paths, keepout layers and constraints.

KiCad 10.0.8 reported **two missing ground connections and 15 footprint library warnings**. The contacts and H1 are embedded prototype footprints without an external library. The check expects the open ground links and allows only library lookup warnings. It does not certify DRC, schematic parity, routing or fabrication readiness.
