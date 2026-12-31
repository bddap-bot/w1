# D2 split enclosure · inert fit kit

Test how the watch goes together with plastic parts on a desk. Use **no electronics, cable, battery or wrist load**. The dummy buttons have no spring return. The joints use temporary tape. Wearable fasteners, alignment, strap strength, sealing, finger force, cell protection and temperature remain open.

The USB-C nose extends beyond the board edge and the strap pockets narrow the rear entrance. Two halves split at the button centres let the board drop straight into the tray. Four small ledges support the underside of the board. The back meets the perimeter of the tray without posts bearing on the PCB. Each button has ears behind the wall and a relief below the board. The bezel closes over the ears.

## Print at 100% in millimetres

Use the supplied orientations. Start at 0.10 mm layers with a fine nozzle, or preview a 0.4 mm nozzle carefully for missing walls. Check the 0.55 mm wall at the antenna, 0.65 mm walls at the button lips and sounder corner, tiny stem overhangs and strap bridges. Apply removable supports locally as needed. Clean first-layer spread off sliding surfaces. These are design dimensions. Measure the actual print.

| STL prefix | Quantity | Purpose |
| --- | ---: | --- |
| 01, 02, 03, 04 | 1 each | Tray, bezel, front window blank and back |
| 05-board-rest | 1 | Rigid board, USB nose, radio, sounder block, keys at rest and enlarged pack block |
| 05-board-pressed | 1 | Alternative to the rest board, stems retracted 0.20 |
| 06-key | 3 | Right controls. Start with 0.15 clearance. Try 0.05 separately |
| 07-reset | 1 | Smaller recessed left control. Same two clearances |
| 08-height-gauge | 1 | Oversize glass and solar stand-ins, connected by a thin bridge |
| 09-tab | 2 | Optional flexible strap-end samples |

Keep the two key lengths in separate trays. The 0.15 version is 0.10 shorter on its inner face. The two boards are separate tests. The supplied STEP shows the rest board and 0.05 buttons in assembly coordinates.

## Assemble and measure

1. Place the tray with the four ledges up, USB opening to the left and three optical openings away from you. Lower the rest board, pack block first. Its USB nose sits in the left cutout. Check all four ledges for contact and centre the board. The shallow ledge at the top clears the test pads. The nominal 0.40 edge play exceeds the button clearance. Hold the board centred with temporary side shims while measuring.
2. Lower the buttons from the seam, ears in their grooves. Each cutaway faces the screen. The narrower reset fits left of the board near twelve o'clock. Set the bezel on the tray. Check that the seam closes and the buttons slide freely without pulling out. Tape the corners. Never force a pinched cap.
3. Push each cap gently against the rest board. Measure the cap face relative to the wall. Swap in the pressed board and repeat with the same caps and centring. Expect another 0.20 of inward movement. Push adjacent keys toward one another along the edge and check the full stroke on each. Repeat for both pairs, and with both outer buttons pressed together for recovery. With 0.15 clearance a user key moves 0.35 from the outer stop to the pressed stem, or 0.25 with the 0.05 version. CAD sweeps another 0.10 for clearance only. Do not force the switch past its rated travel. Reject preload, binding, loose ears and unreliable finger reach. These stand-ins test travel only.
4. Put the height gauge on the front of the board, wide block left, shorter solar strip at upper right. Leave 3.4 to the top and right edges of the PCB, 1.05 to the left and 1.4 to the bottom. The display and solar strip share the same top edge. The window hole lines up with the board hole above the flex slot. Measure clearance before taping the window. The 2.30 tall solar stand-in leaves 0.50 nominal clearance to the underside of the window. Record the actual thickness and any window bowing. Never use force to close it.
5. Hold the assembly together and turn it over. Fit the optional tabs in the two T-shaped pockets, then place the back against the rim. Verify it seats without pressure on the pack block. A 0.50 nominal gap remains above the enlarged block. Tape the back temporarily. Measure the complete body and check for rocking. No part of this test establishes a safe pouch clearance.

## What the model checks

The body measures 48.70 × 34.20 × 13.20 including the window and back. The three right keys stand 0.60 above the side wall, making the overall width **49.30 mm**. With the larger 0.15 clearance and a 0.20 stroke they still stand 0.25 above the wall. Reset stays recessed. The bezel sets the cover height directly. Two stops near the bottom corners leave 0.20 to the PCB edge. Slide the board against both stops and check the radio clears the recessed 0.55 wall. Check that assembly variations cannot transfer side loads to the antenna. The clearance estimate assumes a centered module and 0.20 outline allowance. Reject a missing perimeter in the slicer or a wall that can flex into the antenna. Allow for skew, corner radii and actual placement scatter before relying on it.

The board has 0.80 corner radii. The tray cavity follows it at 0.40 nominal clearance. The upper bezel follows the outside of the frame, leaving 0.80 of wall at the corners. The [CAD checks](fit.py) measure the entire profiles before local recesses, stops and openings. Measure both diagonals and check the print for corner lift or binding.

The inert board includes a 0.75 growth allowance and a rear sounder block at maximum body size with 0.10 for solder. Check that the block clears the recessed wall and the three adjacent key caps slide independently. The three key centers are 5.80 apart. Each 3.85 face moves in a 4.40 opening. Its ears span 5.05 and leave a 0.75 gap to the next pair when centered. With both keys shifted 0.275 toward each other, 0.20 remains. The model sweeps the full stroke with that sideways play and checks outward stops on both halves. Reset has a separate pocket limiting its sideways movement to 0.20 in either direction. Check for tilt, layer spread, wear and unintended presses on a real print. The gauge rounds the estimated maximum glass stack up to 1.50 and the solar stack up to 2.30.

`checks.json` records vertical insertion sweeps, hard stops, strap and lid clearance and example tolerance budgets. The budgets add selected errors in the same adverse direction. They are hypotheses for testing. The print, adhesive, stack and deflection values are unmeasured. Positive residuals do not establish a process capability.

| Interface | Nominal gap | Remaining under stated allowances |
| --- | ---: | ---: |
| Glass to window | 1.575 | 0.965 |
| Glass to frame | 1.464 | 0.514 after 0.20 print error, 0.40 board float, 0.20 placement and 0.15 edge error |
| Pouch to back | 1.25 | 0.05 including growth |
| Pouch to strap pocket wall | 0.975 | 0.225 |
| Sounder to frame | ≥1.10 | ≥0.329 after 0.20 print error, 0.40 board float, ±0.10 per axis and 0.029 for yaw |
| Sounder to PCB outline | 0.430 | 0.109 after ±0.10 per axis, ±0.25° yaw and 0.20 contour error |
| Maximum radio to frame | 0.75 | 0.05 after 0.20 board travel, 0.20 differential print error, 0.20 outline and 0.10 placement |
| Solar to window | 0.90 | 0.15 after 0.20 depth, 0.10 board thickness, 0.10 window deflection, 0.30 cell and 0.05 solder |

The optical window, microphone alignment and actuator lengths need measured parts. The powered design must positively locate the board relative to both shell halves. The inert fit test uses loose insertion and temporary registration to find the dimensions that need adjustment.

Generated by [the W1 D2 study](https://github.com/bddap-bot/w1/tree/main/studies/W1D) with `python3 studies/W1D/fit.py`. MIT OR Apache-2.0.
