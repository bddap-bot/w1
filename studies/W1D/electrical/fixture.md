# D2 · Inert fixture for the 14 rear contacts

Use this print to check whether a board can seat repeatably and a probe carrier can approach both rows straight down. **Use only the four plastic test pieces.** No electronics, probes, cable, battery or spring load belong in the printed jig. The production concept would contact the exposed pads before attaching the pack, insulating sheet or case. It adds no connector to the watch.

## Print and try it

Find `D2-fixture.zip` inside `W1D-D2-Fit.zip`. Print the four STLs as supplied, at 100% in mm. Try 0.10 mm layers and a 0.20 mm nozzle. Inspect the bridge in the slicer for open holes, intact 0.41 webs and a flat seating face. Remove first-layer spread. Support the USB nose locally if needed. Check the 0.80 board blank for curl before using it.

1. Set **01-nest** on a flat surface with the tall guides away from you. The smaller third guide belongs on the far right. On **03-board**, identify the overhanging USB block on the right and the two rows of shallow circular marks facing up. Twelve o’clock faces the guides.
2. Lower the blank onto the three seats. Slide it against the two far stops, then the lower right stop. The USB block should clear the low gate below it. Check that the left stop misses the buttons. Use temporary edge shims to hold registration without pressing a stem.
3. Repeat with **04-face** against the underside of the blank. Use removable tape on the dummy only. Viewed from the rear the shorter solar block belongs on the left. Both panels stop 3.40 from the far board edge, the glass 1.40 from the right and the solar block 3.40 from the left. Check for daylight below both. The board should sit at the same height with and without this gauge.
4. Lower the empty **02-bridge**, raised central boss down. Its shoulders must meet both round stops without rocking or touching the mock components. Check the sight holes against the 14 recesses under magnification. Lift the bridge fully before removing the blank. Repeat ten times and record seating height, alignment and any binding. Reject a fit that needs force. The marks test gross orientation only.
5. With the other piece removed, offer the blank or bridge to the nest reversed and upside down. Stop at the first obstruction. Neither should seat. A real workholder would need controlled vertical motion, positive registration, detection of incomplete seating and a separately qualified probe plate.

## What the CAD checks

The rear view keeps twelve up, reverses X relative to Fit Lab and has Z = 0 at the front PCB surface. The generator reads KiCad contact centers and Fab rectangles through the board inspector, then checks the watch envelopes from Fit Lab. TP1 and TP8 are at X +1.10. Each row proceeds left at 1.27 pitch to X −6.52. TP1–7 are at Y 11.88 and TP8–14 at Y 13.15.

The 74 × 42 base supports the front board margin. The upper rail starts at Y 14.10, leaving 0.80 to the glass. The bed is 3.60 deep, leaving 1.30 below the 2.30 solar surrogate. Two primary guides differ in diameter and a third keys the bridge face. The 5.60 stop height clears the electronics including U1. A lower central boss serves just the two pad rows. The model checks straight insertion, three incorrect orientations of each keyed piece, clearance at the stops and closed, single-body STL exports. The printed blank represents the main obstructions. The computational check also covers smaller parts. Most rear footprints reserve height up to Z 3.20, with J2 to 4.05 and J3 to 4.95. Check actual heights and solder joints.

## Candidate for a future precision fixture

`D2-fixture.step` adds contact surfaces and compressed probe envelopes for review only. The drawn sleeve includes the hidden barrel. It omits internal details, cable bends and strain relief.

- [FEINMETALL F11118S053N040, 1001350](https://www.feinmetall.com/en/products/product-finder/1001350) has a 30° conical tip on a Ø0.53 plunger, Ø0.69 barrel, 16.50 overall length, 0.09 pointing accuracy, 2.00 rated stroke and 2.80 maximum stroke. At rated stroke 14 × 0.40 N gives 5.60 N nominal. Measure force and contact quality at the shorter design stroke.
- [H111LI, 1001692](https://www.feinmetall.com/en/products/product-finder/1001692) is a prewired receptacle with a 17.70 length, Ø0.86 body and Ø1.00 ring 0.10 high. The [probe family drawing, page 1](https://plytix-files.com/api/v1.1/file/public_files/pim/assets/bc/e9/fa/64/64fae9bc1013e50001766336/texts/17/46/5a/68/685a461767a76f972c73ec15/1001350_F11118S053N040_EN.pdf) shows 4.10 free projection with a 0.10 collar on H111LA. This study assumes the same seating for H111LI. Confirm compatibility, installed height, force curve, wire exit, retention and bore tolerance with the supplier. The printed Ø0.86 sight holes do not specify a press fit.

`checks.json` reports the following illustrative worst-direction budgets. Values are assumptions pending measurement.

| Check | Result in mm |
| --- | --- |
| Conical point inside the 0.95 square pad | 0.475 inscribed radius less 0.32 total radial error, 0.04 contact spot radius and 0.03 mask error leaves **0.085** |
| Board loose at the far corner | Replacing 0.03 registration error with 0.40 play on both axes leaves **−0.451**. The plate alone cannot center the board |
| Shaft to nearest obstacle | TP1 center is 0.844 from C21 and 0.70 from the broader passive reservation. After 0.265 shaft radius, 0.32 error and 0.075 component allowance, **0.040** remains |
| Stroke | Free projection 4.10 less the 2.80 from pad to boss gives 1.30. With ±0.40 combined error the range is **0.90–1.70** |
| Collar above the reserved rear heights | 3.63 boss height less 0.10 collar, 3.20 body limit and 0.30 stack error leaves **0.030** |

The conical contact budget does not apply to a flat or crown tip. Raw FDM accuracy, board outline registration and loaded deflection are unproven. Before any production use, measure repeated contact marks on a sacrificial coupon, force distribution, board strain near C21, sleeve retention, tip wear, ESD performance and clearances to the glass, tail and optical parts. Reject any load on the display, solar strip or switches. No electrical or recovery test is demonstrated here.

Regenerate with `make d2`, or run `python3 studies/W1D/electrical/fixture.py` after generating the scene, schematic and board. MIT OR Apache-2.0.
