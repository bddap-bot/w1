# W1 D2 · Four-color wrist gauge

Print **one rigid piece**, 49.30 × 34.20 × 13.20 mm including the raised keys. Hold it against your wrist to check proportions and button reach. The three right buttons are 5.80 mm apart, center to center. Try reaching the middle one without touching its neighbors. No assembly, electronics, removable back or moving buttons. The strap sockets are shallow impressions. Do not insert a strap or cable.

1. Open `W1D-Four-Color.3mf` in your slicer. Keep it at **100% in mm, face down**, as supplied. A mirrored clock is correct when seen from above through the bed. Use a smooth build plate for a crisp watch face.
2. Check for **one object with four parts**. Assign **1 graphite** (case, numerals, panel and buffers), **2 pine green** (board), **3 brass or yellow** (collectors and flex), **4 ivory** (LCD, legend and small parts). Use compatible filaments such as four PLA colors. The model includes no printer profile.
3. If the slicer combines colors, import **all four** files from `Aligned-STLs/` together as one multipart object, preserving positions. Leave the parts aligned. Use either the STLs or the 3MF.
4. Try a 0.4 mm nozzle, 0.20 mm first and subsequent layers, three walls and 15% infill. Preview the first three layers for legible digits and solar lines. Only these layers use multiple colors. Check the shallow edge recesses and the 0.60 mm button overhangs before deciding whether to add support. Purge adequately between dark and light colors.

Look for two graphite buffers and seven ivory passives to the right of the solar strip. Their positions come from the same CAD bodies that locate the circuit footprints. Check the 0.55 mm details in your slicer.

The model uses Fit Lab’s CAD frame, key caps and back. A solid core backs the buttons and turns deep holes into shallow reliefs. The flush face simplifies the clear cover into a color print, enlarging the W1 mark and thinning out the scale and solar grid for an FDM nozzle. Fit, colors and slicer behavior need a physical test. This dummy cannot house electronics.

To regenerate from the repository root with the dependencies in `tools/requirements.txt` installed, run `python3 studies/W1D/fit.py` then `python3 studies/W1D/print.py`. The archive is `dist/W1D/W1D-Print.zip`. MIT OR Apache-2.0.
