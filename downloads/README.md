# Four-color mockup

Extract `W1C-Print.zip` from [GitHub Releases](https://github.com/bddap-bot/w1/releases). The separate `W1C-Mechanical.zip` contains the enclosure and fit samples.

W1C-Four-Color.3mf is one 1:1 object with four components. It contains base materials and Bambu-style part slot metadata, with no machine profile or tool commands. Choose your own printer and filaments, confirm that all parts stay together and verify the colors. For PrusaSlicer use the rewrapped W1C-PrusaSlicer.3mf. If needed, import all four files in Aligned-STLs together as one multipart object. Do not auto-arrange or individually drop the meshes to the bed.

1. Graphite for the body and display details
2. Pine green for the board
3. Brass or ochre for visible copper routes
4. Ivory for the screen

Use a 0.4 mm nozzle with 0.20 mm layers including the first. Flat back down. 54 × 62.7 × 12.6 mm including lugs. No support in the test slice. Check prime tower, purge and filament compatibility on your printer. The green, brass and ivory parts start above the bed on the graphite body. Total height is 63 layers. The main file passed strict lib3mf reading with all four meshes manifold and oriented. Its four-volume PrusaSlicer 2.9.2 equivalent sliced with all four tools and six transitions. Confirmed all 32 trace and via regions have toolpaths in this test. Bambu Studio import and physical print remain untested.

The model is a solid visual study. Lug bottoms, holes and case solids are simplified. The trace paths come from B.Cu of the four-layer reference. The print enlarges 0.15 mm traces to approximately 0.52 mm, enlarges via marks, merges close neighbors, clips ends and omits sub-nozzle slivers. Brass stands 0.40 mm proud of the green. The board is at 9.4 mm from the model base. The watch face and cover are represented by raised digits and a landscape on ivory. There is no cavity for live electronics.
