# W1 assembly sources

Run `make case` in the repository shell. The first build also obtains the
pinned KiCad packages3d output from the signed Nix cache. No CAD library is
shipped in the tree. The generated HTML works offline. Use `?view=board`,
`?view=board-rear`, `?view=exploded`, or a camera name in lower case in a
link or iframe. Select a reference to isolate the board and face its side.
Orange marks the selection and cyan marks other components on a tapped net.

## Geometry and rights

The model key is the footprint in [the circuit](../hardware/circuit.py).
[packages.py](packages.py) reads the full KiCad library and model names
from the corresponding [land descriptions](../hardware/W1.pretty).
K means [KiCad packages3D](https://gitlab.com/kicad/libraries/kicad-packages3D),
CC BY-SA 4.0 with the [electronic design exception](https://www.kicad.org/libraries/license/).
The STEP faces retain their finish groups. W means original W1 geometry,
MIT or Apache-2.0, drawn from the cited mechanical information. No supplier
CAD with unresolved redistribution terms is bundled. The search for direct
manufacturer files with clear reuse terms did not yield usable STEP sources.
For example, [ST](https://www.st.com/en/mems-and-sensors/lis2dw12.html)
offers a choice of model providers. The next source is a matching KiCad
package, followed by the part drawing when the library lacks a match.

| Footprint or assembly | Model source | Licence |
| --- | --- | --- |
| R_0402, C_0402, C_0603 | KiCad metric chip packages | K |
| SC-70-5, SC-70-6, SOT-563, TSOT-23-5, SOD-523 | KiCad SOT-353, SOT-363, SOT-563, TSOT-23-5, D_SOD-523 | K |
| Crystal_3215, PKMCS0909E | KiCad two-pad crystal and Murata sounder | K |
| HLGA-10_2x2, LGA-12_2x2 | KiCad ST HLGA and generic LGA with stack adapted to ST height | K |
| USB4135-GF-A, SM03B-SRSS-TB | KiCad GCT USB-C and JST SH | K |
| BMD-340 | u-blox UBX-19033353, module outline and pad drawing | W |
| DLH0010A, DPY0002A | TI BQ25185 and TPD1E05U06 package drawings | W |
| TDFN-8_2x2, SOT-523 | Maxim 21-0168 and Diodes SOT523 case outlines | W |
| VSOP38338, VEML3328, VEMD2023SLX01, VSMY14940 | Vishay package dimensions and diode orientation on W1 lands | W |
| CUW_Y3SH_B2, APHF1608 | ams OSRAM CUW Y3SH.B2 and Kingbright APHF1608 package outlines | W |
| LGA-5_3.5x2.65_Mic | TDK T3902 bottom port and metal lid | W |
| S2B-PH-SM4-TB, FH34SRJ-10S | JST PH side entry and Hirose FH34SRJ ten-way housing and latch | W |
| EVQP7J01P | Panasonic EVQP7J side push switch and actuator | W |
| LCD and tail, cell, PH plug and leads | Sharp LS013B7DH03 and Adafruit 1570, [kit drawings and harness](README.md) | W |
| Strap and enclosure | ANBEER webbing section at the rails and [case solids](watch.py) | W |

The viewer is an illustration. Terminal widths on drawn packages, antenna
artwork, colours, die details, markings, folds and crimps are schematic.
Only the section of strap through and just beyond the case is shown. The
clearance checks and printer exports still use the engineering solids.
The viewer independently checks the mounted body extrema against F.Fab
within 0.065 mm per edge and the height against the allocated stack within
0.18 mm. Feet and shell tabs extend outside the body. The first contact
datum must touch metal at the seating plane and fall in its own copper land
after the board transform. Side diodes use K and USB uses A5.

## Surfaces

The build plots both sets of copper, mask openings and legend from the
fabrication layers with KiCad at 40 pixels/mm. Gold follows openings, with
a separate metallic map. Through vias follow the routing table. The dark
face print and sample LCD image illustrate the window layout. The generated
studio panorama and artwork are original W1 assets under the same terms as
the case. The viewer batches components by finish and side, draws on demand
and limits the drawing buffer to 1.5 pixels per CSS pixel.

## Cycles stills

Run `python3 case/stills.py` from the repository root with Nix available.
It rebuilds the case and loads the embedded viewer meshes, finishes and maps
in headless Blender. The camera and section use the generated geometry.
Cycles uses a fixed seed, a supported compute device when available and
CPU otherwise. The output in `dist/stills/` includes `closed.png` on a desk,
`exploded.png`, `front.png`, `rear.png` and `button.png`. The desk shot
continues the free strap ends out of frame. The section shows the actuator
and its housing, with a solid fill for the board core. These illustrations
use the same simplifications as the viewer.
