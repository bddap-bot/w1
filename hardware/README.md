# W1 board

![Rear of the board with each part's reference](https://bddap-bot.github.io/w1/board/rear.png)

130 parts on a 45.7 × 34 × 0.8 mm, four-layer board. [ORDER.md](../ORDER.md) orders it, [VALIDATION.md](../VALIDATION.md) lists what has been shown and how. KiCad's netlist export warns about annotation because the pads are named TP_GND and not TP1.

| File | What it is |
| --- | --- |
| [circuit.py](circuit.py) | **Source.** Every part, its order code and the net on each pin |
| [pins.csv](pins.csv) | **Source.** The processor's pins, shared with the firmware |
| [placement.csv](placement.csv), [routes.csv](routes.csv) | **Source.** Where each part and track goes. `make route` lays all tracks afresh |
| [board.py](board.py), [schematic.py](schematic.py) | Write the KiCad files. Open `W1.kicad_pro` in KiCad 10 to look, and change the sources instead of the KiCad files |
| [fab.py](fab.py), [check.py](check.py) | Write and check the upload package in [fab](fab) |

`make hardware` rebuilds and checks everything. `git diff` is empty afterwards.

## How it works

- **Power.** USB-C feeds U2, which runs the watch and charges the pack at 59 mA to 4.1 V, 0.1 V below the pack's limit. That costs about a tenth of the capacity and keeps every tolerance inside the limit. U3 makes 3 V. D4, D14 and D15 carry the supply's charge back when power vanishes. U3 allows its output 0.30 V above its input. Typical diodes hold it to 0.29 V, and the worst might reach 0.31 V for a fraction of a millisecond when the pack is pulled under full load.
- **Charge temperature.** U4 measures the board and releases Q6 only between 10 °C and 40 °C. No firmware takes part. R56 and C28 keep charging off from a cold start until U4's first reading, and hold its last one for about a second.
- **Recovery.** SW4 holds U3's enable low and removes power from the processor, whatever its firmware did.
- **Display.** U7 alternates the panel's common voltage at 60 Hz whenever DISP is high, without the processor. Chip select is AC coupled, so a stuck pin cannot hold the panel selected.
- **Stuck pins.** Resistors limit every pin that another part also drives. The infrared gate is AC coupled, so it only lights on a carrier. U13 holds the white LEDs at 15 mA from a full or an empty pack.
- **Microphone.** It draws 12 µA asleep, so a processor pin powers it. U14 passes its clock only while it has power.

## Compared with D2

D2 was the previous design, still in [Git history](https://github.com/bddap-bot/w1/tree/6842198/studies/W1D). It was never built.

| | D2 | This board | Why |
| --- | --- | --- | --- |
| Board | 45.9 × 31.4 mm, **six** layers, 153 references | 45.7 × 34 mm, **four** layers, 130 parts | Cheaper and faster to make |
| Order codes | 77 groups, most codes unverified | 49, all in stock | One service supplies everything |
| Supply | Solar strip, harvester, 3 V buck, supervisor, electronic fuse | USB-C charger and one linear regulator | USB-C alone is required. Fewer parts can fail |
| Pack | 150 mAh, four wires, its own thermistor, no approved source | 105 mAh, two wires, sold ready to plug in | Nothing to crimp or solder |
| Charge temperature | Pack thermistor | A thermostat on the board | Works with an ordinary pack |
| NFC | Soldered coil, unproven | **Left out** | No antenna could be shown to read without tuning each watch. See [IO4](../VALIDATION.md) |
| Radio | Raytac MDBT50Q, copper at its limit | u-blox BMD-340, same nRF52840 chip, copper 0.3 mm behind its limit | In stock at the assembler, with margin for tolerance |
| Programming | 14 pads and a fixture to build | A socket for a US$12 probe's own cable | Ten minutes, no soldering |
| Flashlight | Resistors | Regulated current | Same light from a full or an empty pack |
| Sensors on a switched bus | Yes | Always powered, asleep when idle | Saves the switches and their start-up faults |
| Motion and pressure | LIS3DH, LPS22HB | LIS2DW12, LPS22HH | Less current asleep, in stock |
| Assembly frame | To be agreed | Drawn in the files | The assembler needs 70 × 70 mm |

**Kept,** because each still won against the alternatives: the nRF52840, the Sharp memory display and its self-running common clock, the piezo sounder, the compass, the light sensor, three side keys with a guarded fourth, lights along the twelve o'clock edge, and two-sided assembly. Putting everything on one face would need a larger watch.

## Discontinued parts

Murata takes last orders for the sounder BZ1, PKMCS0909E4000-R1, until 31 March 2027. The assembler has 1,850. [CPT-9019S-SMT-TR](https://www.sameskydevices.com/product/resource/cpt-9019s-smt-tr.pdf), C95163, drops in: 9 × 9 × 1.9 mm, its 3.2 × 1.0 mm terminals land on the same pads, and it makes 65 dB at 4 kHz and 3 V peak to peak.
