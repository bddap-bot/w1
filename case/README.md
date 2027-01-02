# W1 · Make the case

A PETG frame carries the strap and guards three orange keys. Clear polyester sheets close both faces. Leave them unprinted. The display, flex and parts around the battery stay visible. In the [assembly viewer](https://bddap-bot.github.io/w1/case/viewer.html), remove the covers to see the board, or select the USB cable to inspect the charging fit.

![Clear front with the receiver between the sounder and microphone](https://bddap-bot.github.io/w1/case/front.png)
![Three captive keys and the lower guard rail](https://bddap-bot.github.io/w1/case/side.png)
![Edge emitters and guarded recovery](https://bddap-bot.github.io/w1/case/north.png)
![Clear rear and strap rails](https://bddap-bot.github.io/w1/case/back.png)

**Prototype status.** All dimensions and forces here come from drawings, CAD sections or calculations. No sample has been measured. The limiting trials are the tail seat, click and release, lens flex, wet seals and charge cutoff. Keep prototypes dry and off skin until tested.

## Build the files

Run `nix-shell --run 'make case'` from the repository root. Open `dist/case/viewer.html` locally with WebGL 2. The two STEP files show the worn and charging assemblies. The [report](https://bddap-bot.github.io/w1/case/checks.txt) includes tolerance checks and heat estimates. The [pattern](https://bddap-bot.github.io/w1/case/pattern.svg) looks through the front. All dimensions below are mm. The board's lower left is (0, 0), x increases right, y north and z out of the face. Mirror the pack view when working from behind.

For a rehearsal before the board arrives use `dist/case/print/`. It contains the four-colour project, the pattern and the following test page as `TEST.md`. The sockets, switches and several rear packages are integral. The test page lists the loose yellow parts by side and centre. Sockets have 0.10 clearance on sliding faces. Printed extents are nominal at 1:1. Allow for first-layer spread and layer rounding. Use local machine and filament profiles and slice afresh.

## Trial assembly

Use **unpowered dummies** and the case guide (`case/README.md`). Have clear sheet, tape, film, calipers, fine files, tweezers, two flexible insulated wires (105 long, Ø1.4 or smaller) and a blunt Ø0.9 paper clip. Dimensions are mm. Record gaps, catches and rework. Stop at resistance.

1. **Check scale.** Open `W1.3mf` as a project in Bambu Studio. Verify the X1C or P1 profile, 0.4 nozzle, textured plate and 20 objects. Map four distinct PETG colours. AMS 1 navy = frame and three plugs, 2 green = board with integral parts, 3 yellow = pack and six loose packages, 4 coral = glass, flex, three caps and three stems. After preset changes check the prime tower is still enabled, first layer 0.14 and remaining layers 0.10. Preview flex, cap marks and socket roofs. Disable scaling. Print `pattern.svg` at actual size and check its 50 mm bar.
2. **Prepare.** Inspect bridges against light. Gauge the 39.6 × 34 × 0.8 board. Deburr holes. Seat PH from north, SH from south and USB from west separately. Check shoulder clearance. Ease only dummy socket interiors if needed. Remove plugs. Match each yellow package to its grey outline by the coordinates on the test page. Align the board outlines on `pattern.svg` with the green board. Use the Board view for front parts. Flip the Pack view left to right, north up, for rear parts. Transfer the corner marks and tack all six to the board with minimal added thickness.
3. **Fold.** If stiff, trace the coral flex in 0.14 flexible film and build the last 4.5 to 0.30. Tape its wide end to the middle of the right glass edge. Follow **Display fold** in the guide. Check slot edges, glass lift and 1.5 seating depth. Try ±0.4 horizontal shifts with the dummy.
4. **Close the front.** Use 0.20 soft pads. Lower board and glass from the front, offset 0.18 west and 0.17 south. Centre once knobs clear the rim. Stop if rigid knobs catch. Dry-fit the lens. Punch only mic, sound and pressure holes. Check the clear detector area. Try USB and SH through the frame again.
5. **Try keys.** Fit recovery film and guard. Check clip reach without pressing. Remove board. Follow **Key section** to fit stems, film, cushions, caps and keepers. Check stops with the board out. Lift off the key strip, reseat the board and refit the strip. Check release gap and roll a cylinder against the wrist side to check rail contact before the caps. Rigid knobs cannot demonstrate a click.
6. **Close the rear.** Tape wires to PH and pack. Insert PH before lowering pack onto 1.35 pads. Follow **Dress leads** in the guide. Check for pinches. Add a 0.73 soft shim to simulate maximum pack thickness with swelling. Check back seating without pressure. Thread and change a 20 mm strap. Repeat without shim. Inspect for rub marks.

## Buy for five

US listings and allowances for a working set. Prices exclude shipping and tax. Verify the selected size, stock for five and gauges before paying. The basket includes whole packages except for workshop filament and ink.

| Item | Buy | USD |
| --- | --- | ---: |
| [ANBEER nylon NATO](https://www.walmart.com/ip/15623205872) | Five 20 mm black straps at $6.95. Gauge the webbing as below | 34.75 |
| [Sensirion SF2](https://www.digikey.com/en/products/detail/sensirion-ag/SF2/5872281) | Five PTFE filter caps, allow $1.89 each | 9.45 |
| [Grafix Dura-Lar clear .020](https://www.artsupplywarehouse.com/departments/duralar-sheets-%7C13%7C134%7C134000.html) | One 18 × 24 inch sheet, GFXS20DC1824 | 10.99 |
| [tesa 61395](https://www.ifixit.com/products/tesa-61395-tape) | One 4 mm roll (IF317-072-3), [0.20 mm thick](https://www.tesa.com/en-us/industry/tesa-61395.html) | 14.95 |
| [Scotch 410H](https://www.homedepot.com/b/Paint-Paint-Supplies-Tape/Clear/1-in/N-5yc1vZc5dkZ1z19xb7Z1z238wy) | One clear 1 inch × 125 inch mounting tape | 9.98 |
| [Nexcare Tegaderm](https://www.target.com/p/-/A-14796591) | One pack of eight, cut into patches | 9.19 |
| [Adafruit 4993](https://www.adafruit.com/product/4993) | One bag of ten USB-C dust plugs | 1.50 |
| [t-Global TG-A6200-15-15-1.5](https://www.digikey.com/en/products/detail/t-global-technology/TG-A6200-15-15-1-5/11616913) | One 15 mm square thermal pad, 1.5 thick, [6.2 W/mK and Shore 00 50](https://www.tglobaltechnology.com/product/tg-a6200-ultra-soft-thermal-pad/) | 0.58 |
| PETG and nonmetallic marking ink | Workshop stock, allow 50 g plus marking, trial pieces extra | 2.00 |
| **B6 case and strap** | **$18.68 each** | **93.39** |

Separately allow one [Sharp LS013B7DH03](https://www.digikey.com/en/products/detail/sharp-microelectronics/LS013B7DH03/5300387) at $12.39 and one [Adafruit 1570](https://www.adafruit.com/product/1570) at $5.95 per assembled board. Strap thickness and the film properties below are incoming inspections. The listings alone do not guarantee those limits.

## Prepare a kit

1. **Frame and keys.** The frame in `frame.3mf` or `frame.stl` is identical to the navy one in the project. Select the frame, three caps and three stem blanks in the project for a working set. Use plain PETG, 0.4 nozzle, fine layers, variable line widths, dense fill and bridge cooling. Rails and cap finger faces go down. Try without supports. Inspect the 14 mm USB bridge, webs, slots, notches and feet. Deburr and flatten rims, lightly round the strap edges. Gauge local edge positions, thickness and overall printed height to ±0.20 including sag. Check for voids against a light. Water-test an empty shell.
2. **Covers.** Score and snap 0.47–0.55 clear sheet with R1.5 corners. Trim flush to the actual frame, preserving the pattern datum. Punch only the three black lens circles. Keep the blue projections clear. Register the board to the frame within 0.10 and holes to their targets within 0.15. Trim seals within 0.10. Cut 61395 to each land with tight mitres, no stacks. Burnish and leave liners on the free sides. The narrowest perimeter bond after error is 0.40.
3. **Supports.** Each of three 3 × 1 lens pedestals uses three sheet offcuts and four 61395 layers. Select to 2.35 ±0.05 assembled. Punch the mic tube from two 410H layers with 61395 end rings, OD 2.68 and ID 1.26. Match to the pedestals for 0.02–0.08 compression. Prepare four 3 × 1 soft 61395 glass pads at 0.20 ±0.02 and three 3 × 1 pack pads from 410H faced with 61395 on both sides at 1.35 ±0.05 installed. Use only bare board at the orange marks. Check pack support height under load. Cut one 5.4 × 2 heat pad from the 1.5 silicone sheet.
4. **Face ports.** Clip the four feet off the [SF2](https://doc.platan.ru/pdf/datasheets/sensirion/SF2.pdf), lap about 0.25 off the foot side and gauge at most 1.90 including filter. Reject weld damage. Bond the flat side under the 2.1 pressure hole with a continuous 5.9 square frame of 61395 surrounding a 4.3 square opening. Filter faces the board. Air reaches U9 through the cavity. Keep the vent open. Over the 1.2 mic and 3.6 sound holes centre external film discs with 1.5 radial overlap.
5. **Seals.** Cut clear dressing on the liner, ≤0.04 including adhesive and ≤50 g/m² on acoustic ports. Neutralise exposed tack on free moving spans with a trace of talc away from electronics. Keep optics, bonding areas and the middle of each key diaphragm clean. Punch a 1.7 hole in the centre of a 6.2 square PET guard and fit a 61395 frame with a 5 square opening. Prepare the three keys as below.
6. **USB.** Use a dummy or unplugged socket. Cut a 13.3 × 5.1 PET collar with a 9.1 × 3.1 opening centred on the tongue. Trim 410H to fill behind and around it up to all four walls and the grounded shell exterior. Keep the mouth clear. Gauge the outside face 1.05 proud of the socket. Trim the dust plug flange to sit at least 0.1 inside the wall. Leave a tab for blunt tweezers.
7. **Incoming checks.** Protect components from filings, remove panel tabs flush and clean. Allow ±0.15 mounted outlines, ±0.08 PCB thickness and +0.15 front or +0.20 rear heights. Under the pack allow only +0.10 and 1.25 total. Reject a pouch over 32 × 12.3 × 4.3. The model reserves another 10% depth. Never install a swollen or damaged cell.

## Display fold

Use the [Sharp outline, Fig. 14-1](https://www.beyondinfinite.com/lcd/Library/Sharp/LS013B7DH03.pdf#page=43), [bend limits, §8-2](https://media.digikey.com/pdf/Data%20Sheets/Sharp%20PDFs/LS013B7DH03_Spec.pdf#page=26) and [AYF531035 drawing](https://industry.panasonic.com/global/en/products/control/connector/fpc-ffc/number/ayf531035), ACCTB1E p. 3. The 5.5 tongue widens to a 9.47 shoulder. The model conservatively keeps the full width for the first 6. Gauge the web at ≤0.14 and the shoulder at ≤9.57. Register its centre to J3 and the slot within 0.10. Keep both glass y edges within 0.20. The channel runs from x 30.20 to 32.40 and y 15.20 to 25.40.

Two 90° turns away from the face, each on a 0.54 centre radius, give ≥0.47 inside. The neutral line drops 1.8. Its bent length including the vertical link is `1.8 + (π − 2) × 0.54`. The two straights plus this bend and the seated tip sum to 13.63. The last 4.5 stays flat, 0.30 ±0.03 thick.

| Glass x shift | First straight | Bend | Last tangent from glass | Free return | Inside J3 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| −0.4 | 1.442 | 2.416 | 3.858 | 8.272 | 1.500 |
| 0 | 1.242 | 2.416 | 3.658 | 8.472 | 1.500 |
| +0.4 | 1.042 | 2.416 | 3.458 | 8.672 | 1.500 |

Use the maker's 1.5 as a drawing reference. Confirm full seating on a sample. Measure mouth to tip with the lever closed, using a witness mark on the stiffener. Reject a full seat outside 1.2–1.6. Never partly withdraw the tongue to make it fit. For the 16 combinations of 13.63 ±0.4 length, 1.8 ±0.28 drop, ±0.15 mouth position and the two seat limits, the check seeks a glass position in 0.01 steps. The ±0.4 travel is adjustment. At the extremes of the stack only part of it works. Inspect both tangencies between 0.8 and 6 along the strip and keep the shoulder off the slot corners.

## Key section · IO1 and IO2

A bare film across a side opening would require a fingertip to descend 1.50 to the knob before allowing for travel. With the 0.60 combined position allowance and 0.25 maximum travel the depth is 2.35. A 14.5 radius pad spanning a 5.5 opening has only 0.26 geometric sag. Each cap instead brings the press surface 2.14 outside the wall. The rail projects 2.45 and meets a bending wrist first.

```text
SW2   horizontal cut at z = −1.80              outward x →
               40.00    41.30 41.50 41.54   42.54    43.64
                 │         │     │ │           │        │
 y +3.60     frame████████████████ │← .51 →┌────────────┐
   +2.65     frame████████████████ │       └───┐        │
   +2.50             opening       │           │        │
   +1.10           ┌───────┬─────┐ │┌─────────┐│        │
 centre  switch ─┤ ┆ stem  │bond │ ║│ cushion ││  cap   ║ keeper
   −1.10           └───────┴─────┘ │└─────────┘│        │
   −2.50             opening       │           │        │
   −2.65     frame████████████████ │       ┌───┘        │
   −3.60     frame████████████████ │       └────────────┘
                 ↔ .07 play        ↑ .04 continuous film
                   1.23 stem + .20 bond      1.00 + 1.10
Foot on each side bears on backed film. Vertical head size 7.0.
The keeper wraps around both z edges. Its two tails stick to the film.
```

**Fitting.** Make a removable paper jig from the side drawing or mark centres at y 25, 16.5 and 8 on the release liner. Place the heads within 0.10 along the row, 0.15 vertically. Keep the lowest edge of each near the wrist. Give SW1 the flat head, SW2 one recess, SW3 two. Heads measure 7.2 × 7.0 on 8.5 pitch. Reliefs face out. Fit the 2.2 square stem inside the diaphragm on 61395 and a 2.2 square 410H cushion outside. Keep the membrane slack-free without prestretch. Wrap a 1.8 wide Tegaderm strip over the middle of each key and down both ends, landing on the film beyond the moving edges. It holds a loose head and slackens on pressing. Keep it off the reliefs.

Raw print tolerance alone cannot set the lost motion. Dry fit the board in register, measure knob setback from a straightedge and lap each 2.1 stem blank to setback minus measured bond minus 0.07. Check with 0.05 go and 0.09 no-go shims. Match cap face projections within 0.05 and end pillars 0.24 ±0.10 below the faces. Lap high feet or add bonded sheet shims to low ones. Use a depth gauge over the empty port to set both stops to 0.51 ±0.03. Select the bonded cushion stack against a scale and shims for 20–32 N/mm through 0.34 compression. Reject permanent set above 0.04, loose keeper ends, a wrinkle or any rubbing. These are fitted dimensions after finishing.

**Force check.** The [EVQP7J01P](https://docs.rs-online.com/0be0/A700000008632501.pdf) is modelled at 1.6 N ±30%, 0.20 ±0.05 travel. For free span `s` and deflection `d`, use strain `hypot(s,d)/s − 1` and vertical force `perimeter × thickness × modulus × strain × d/hypot(s,d)`. Allow 3 MPa secant modulus, no initial tension. Verify on coupons. At 0.34 stroke the film adds 0.058 N. A 2.138 N click including film takes at most 0.447 at the head versus 0.480 minimum stop travel. After contact the feet carry extra force. The spring model at the far stop gives ≤10.88 N on the switch versus 30 N for one minute push strength. Do not use that rating as a working load.

The [finger-pad study, Tables 1–2](https://pure-oai.bham.ac.uk/ws/files/38132920/2017_finger_pad_compression_dzidek_jroysocinterf_final_20170112.pdf) supplies curvature and contact area. Model a paraboloid on independent springs, 14.5 radius and 91 mm² gross at 2 N for 45°, 20.5 and 119 for 30°. Integrate pressure in 0.05 cells, including pillars, neighbours, recesses and rail. Aim 1.2 toward the crystal from the centre line, within 0.3 along the row. The 4 N case extrapolates beyond the study.

| Pad and applied load | Approach at modelled click position | Load on key, end / middle |
| --- | ---: | ---: |
| 45°, 2 N | 1.50–1.51 | 1.26 / 1.26 N |
| 45°, 4 N | 1.99 | 2.20 / 2.20 N |
| 30°, 2 N | 1.35–1.36 | 0.96 / 0.94 N |
| 30°, 4 N | 1.83–1.85 | 1.73 / 1.71 N |

Use the tip at about 45°. The 2 N cases cannot guarantee a click. With a 4 N tip press and the centre key bottomed the worst adjacent load stays below 1.12 N. **A flat 30° press fails this screen.** It can miss a hard key or click its neighbour. The rail and end pillars guard broad contact. A uniform 10 kPa sleeve adds ≤0.57 N. Straps, tight cuffs, off-centre presses, wet film and cap tilt need a hands-on trial.

For SW4 the 1.7 guard hole takes a rounded Ø0.9 probe. The film can travel 1.80 including the position and switch allowances. Allow 2.57 total reach through guard and bond. The model needs 2.91 N including film. Use a rounded paper clip with 3 straight at the tip. Stop at the click. Check for puncture and replace damaged film. A 5 radius rigid tip enters at most 0.11, less than the minimum guard thickness.

## Final assembly · B4

Use a prepared, dry-fitted kit, clean hands, plastic tweezers, a blunt spudger and a straightedge. Budget 28 minutes of hands-on work. Printing, finishing, the key fitting above, programming, adhesive dwell and qualification tests are separate. Time a complete build to confirm.

1. **Inspect, 2 min.** Check polarity, insulation, component heights, fitted stacks and spring return. Keep release liners on until alignment is certain.
2. **Display, 4 min.** With the board outside the frame and the J3 lever open, feed the terminal through the slot from the front. Support the shoulder on a smooth radius guide and form the two turns towards the rear. Guide the tongue level into the right-facing mouth from the right while moving the glass left. Keep the bend in its allowed zone. Check witness mark and square seating, press the lever closed along its whole width, and secure the glass to the soft tabs where it settles. Avoid re-forming the bend or pulling on the glass. Never close the lever with no flex in it.
3. **Frame, 3 min.** Start the assembly through the front at the southwest corner. Temporary gaps are 1.77 west and 0.38 south on a nominal frame. Correct for measured wall error, aiming 0.18 left and 0.17 down from the pattern within 0.02. Depress all knobs at least 0.15 with smooth guide strips ≤0.04 thick as they pass the rim. Centre when knobs enter the openings, withdraw the strips and check free return. Hold temporarily from behind.
4. **Lens, 4 min.** Fit the USB lining and check dry cable seating. Align the mic tube with a blunt pin through the board hole, then remove the pin. Bond the pedestals and lens. Check glass clearance, press the perimeter and avoid pressing on the display.
5. **Pack, 4 min.** Turn over. Confirm wire 1 positive and 2 negative independently of colour. Hold the pouch aside, leads out of the open back. Connect a USB charger, so that the board is already powered, then plug PH into J2 from the north, pushing on the housing only. Disconnect USB. Lay the heat pad over U4, R9, R10 and C35, x 22.4 to 27.6 and y 24.3 to 26.3. Through it the charging thermostat reads the pack. Without it a hot or frozen pack could be charged. Place the pack on its islands with the left edge at x 1.52 and lower edge at y 18.95. Do not squeeze, fold, nick or solder the pouch.
6. **Dress leads, 4 min.** Work in the front-view coordinates. At the left pack edge route to x −0.55, north to y 33.1, across to x 38.35 and south. Turn left at y 9.71 for red and 8.24 for black, then north at x 24.2 and left along y 17.75. Red runs nearer the back (z −5.80), black nearer the board (−3.95). Red crosses behind black at PH. For lengths from 100 to 105, increase the 9.71 and 8.24 y coordinates by 0.5 for each mm short of 105. Use small film ties and keep diameter ≤1.4, bend centre radius ≥1.45. Stop for kinks, tension or proud insulation.
7. **Close, 3 min.** Sight along the rim. Check for pinched leads. Bond the back and burnish around the perimeter. Reject bulging, creaking or any force needed to close.
8. **Seals and band, 4 min.** Keep the caps and keepers together on the diaphragm. Peel the split liner around the bonded stems and use the jig to centre each stem in its port. Burnish between keys. Fit the recovery film, guard, optics and debug patches. Fit the stopper and bridge USB from cover edge to cover edge with fresh film. Thread the strap down one slot, across the back and up through the other, below the light ports. Gauge width ≤20.2 and thickness ≤1.05. Reverse to change it.

![Harness viewed from behind, with the red wire crossing behind black at PH](https://bddap-bot.github.io/w1/case/wiring.png)

## Use and inspection

For charging peel the USB patch and remove the plug while dry. Dry the socket fully before connecting. A watch that is too hot or too cold starts charging by itself once its pack is between about 15 and 31 °C. In a room above 28 °C it may pause to cool. A watch left flat in a freezer or a hot car should first lie in a room for half an hour, because its thermostat had no power to remember with. Renew the patch after disconnecting. For SWD remove the band and back, lift the pack with its pads, keep the heat pad on U4 when it goes back, move the wires aside and peel the debug patch. Slide the JST SH cable north through the south wall into J4. Renew disturbed tape and patches.

![Cuts at sockets, seals, flex, pack, stops, buttons and optical parts](https://bddap-bot.github.io/w1/case/sections.png)

The bars span 2 mm. Coral shows film, orange adhesive or foam, blue-grey the frame, pale blue clear sheet and green key cushions. Cuts at fixed x have north on the right. Fixed y puts the keys on the right. Stops looks down on SW2. Only Charging shows USB uncovered. Debug shows the sealed, unplugged socket. The lower ticks mark the mic bore and SW4 switch centre. SW4 has an empty gap for the clip to push the film into. The sound path runs from the side of BZ1 through the cavity to the offset hole. D9–D11 emit to the right in their sections, above the stacked leads. In the rear view red hides black along most of the perimeter.

- **W1, B5, T1.** Check the finished envelope, free glass edges, unobstructed active square and pad contact. Verify the [pack](https://cdn-shop.adafruit.com/product-files/1570/1570datasheet.pdf), [PH](https://www.jst.fr/core/file.get?path=doc%2Fjst%2Ffamily%2Fpdf%2Feph0125.pdf), [SH](https://www.jst-mfg.com/product/pdf/eng/eSH.pdf) and [USB](https://www1.futureelectronics.com/doc/Global%20Connector%20Technology/USB4135.pdf) against the fit report.
- **W2–W5.** Pull-test rails. Put dry indicator paper inside a dummy assembly. Check after sweat, rain, washing and a 20 s running tap. Repeat after key cycling and a USB patch change. Only the filter component in its specified mount has a supplier ingress rating. Inspect the modified filter, seams, printed walls and USB collar with the plug out. Check ground and [TI clamps](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf) at the socket. Strike testing, dielectric strength and wet operation remain open. Use the board analysis for emitter safety.
- **IO1–IO7.** Record force versus stroke on every key. Check independent tactile events, release, deliberate recovery, wrist and cuff contact, and pressure response. Use plain polymers without conductive filler or magnetic hardware. Check radio range and calibrated heading with the buckle away from the module. See the board documentation for IO4.
- **IO8–IO13.** Keep U11, D12 and the full 5 × 4.24 D8 face projection clear. Only D9, D10 and D11 look north. Check transmission against bare signals, ≥85% through clear PET for visible light and ≥80% for edge film and both IR paths. Check steady lux, remote range, pressure response, RGB visibility and recorded speech. The [sounder](https://s3.amazonaws.com/snapeda/datasheet/PKMCS0909E4000-R1_Murata.pdf) estimate uses 50 g/m² film and a 4 dB duct allowance. Measure the assembly because membrane tension and cavity response are unknown.
- **B1, B4, B6.** Exercise the bare board first. Time assembly and compare receipts with the basket. The strap, frame and seals carry no electrical connections.

## Closed-shell thermal screen · W5

The [network](thermal.py) uses placement, the routed slot and nominal clearances. With the lights on and charging stopped the four inputs are 360 mW static, 407 with carrier, 411 with keys held and 430 with the processor also driving the keys. The electrical analysis owns the load bounds, including the reduced white current on USB and the resistance limiting contention. These inputs include 32 mW per white emitter, 47 mW extra with carrier and up to 23 mW extra at the processor. On battery the model assigns 48 mW to each white LED and less heat to the driver and charger for 370 mW total. The package allocation is approximate. Charging adds 175 mW, including 4 in the cell. Holding that increment indefinitely overheats the wrist model. The result depends on charge cutoff. Check the outward face independently.

A 0.5 to 1 mm grid conducts along two [polyester sheets](https://thermtest.com/application/thermal-conductivity-of-mylar-film) and one effective [35 µm copper plane](https://www.ti.com/lit/an/snva419c/snva419c.pdf). It approximates the cell as one temperature, the edges as wall segments and heat generation as package-centred loads. External air at 30 °C has 4 W/m²K convection plus linearised radiation at emissivity 0.85. Internal gaps use [0.026 W/mK air](https://www.nist.gov/el/fire-research-division-73300/firegov-fire-service/fire-dynamics) and effective emissivity 0.7. The free-air and insulated-band runs show sensitivity to occlusion. The wrist run assumes 35 °C, 20 W/m²K through the strap and a 3 mm air gap beside it. The rise per watt above air includes that warm boundary. The incremental K/W subtracts the zero-power temperature at each node before finding the maximum.

For the first charge interruption the whole assembly starts at 35 °C. The estimate uses 3 J/K for the pouch, 1.6 MJ/m³K for polymers and 1.8 MJ/m³K for the board. It interpolates the first 37.5 °C crossing at U4, its trip plus its error, and allows another second of charging after the first whole second at or above the threshold. Sensor lag, thermostat cycling, board copper distribution, local package coupling, band contact and actual skin temperature need measurement. Compare the calculated U4 and cell temperatures with separate probes on a fixture, including during charge and hot restart.

For the routed board the 0.5, 0.75 and 1 mm grids gave the following maxima over the back and rim with the wrist boundary. These are predictions.

| Input | Peak across grids |
| --- | ---: |
| Battery, 370 mW | 40.83 °C |
| USB, 360 / 407 / 411 / 430 mW | 40.68 / 41.69 / 41.75 / 42.04 °C |
| 605 mW until cutoff then 430 mW, first 600 s | 41.02 °C |
| 605 mW held indefinitely | 46.81 °C |

At 605 mW U4 first crossed the threshold at 9.9–11.6 s and led the cell by 2.4 K. At 430 mW sustained the hottest point on the outward face reached 44.16 °C. Keep that face away from skin. Repeat the screen after any placement or power change.
