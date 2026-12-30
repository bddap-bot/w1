# D2 parts and placement review

**Engineering review only.** Quantities are schematic positions for one board, including unresolved options. No part, alternate, pin orientation or assembly process is approved. Never send these CSVs for procurement or pick-and-place.

Run `python3 studies/W1D/electrical/bom.py` after `check.py` and `board.py`, or use `make preview`. Both reports are in `dist/W1D/electrical/`.

| Report | How to read it |
| --- | --- |
| `BOM-review.csv` | Positions grouped by category, nominal value or design ID, proposed requirements and actual draft footprint. A missing footprint stays in a separate group. |
| `placement-audit.csv` | One row per component. Reference and group link the two files. Resolve every missing footprint and every part-specific check. A CAD reservation is a space allowance. Only a footprint in the emitted board earns a side and draft status. |

A design ID comes directly from the circuit. It can be a family, incomplete ordering code or candidate. **TBD** means device selection, tuning or package choice is still open. A common value and draft geometry can suggest a shared part. Confirm all individual requirements before consolidating. For example, C11 and C43 share nominal ratings but serve different sides of the protection switch.

## Selection criteria

Use the [circuit](https://github.com/bddap-bot/w1/tree/main/studies/W1D/electrical), [power analysis](https://github.com/bddap-bot/w1/blob/main/studies/W1D/power.md) and [assembly notes](https://github.com/bddap-bot/w1/blob/main/studies/W1D/assembly.md) when reviewing these provisional targets.

- Begin with 1% resistors. Keep 0.1% on the OVLO and measurement dividers. Verify working voltage, pulse energy and power across the supported range for each actual package.
- Prefer C0G for oscillator, NFC, display edge and timing capacitors. C26 and C40 require at least 16 V. C37 specifies class I. Check package feasibility, especially for the 100 nF parts. The 13 pF load values are trials. C5 and C6 count as two positions with no fixed capacitance until the mounted coil is characterised.
- C20 and C21 target 33 µF combined after derating. Verify the [TDK candidates](../power.md#converter-capacitance) at operating voltage, temperature and age. Measure startup with maximum capacitance. The ordinary capacitor screen proposes 10 V X7R or better with 10% tolerance. C11 and C43 target 16 V X5R. C13 is a 10 V polarized polymer capacitor. Verify pin 1 to VIN5 and check leakage with the cable removed. Validate effective capacitance under bias, ageing and temperature at each position. Small draft lands may need to grow.
- Check both inductors at startup, under simultaneous operation and in faults. Verify the solar assembly sequence separately. J3 denotes a board socket only. Its mating cable, pin order and part number remain open.

## Count separately

The display and pack connect after board assembly. Allow one LS013B7DH03 LCD with integral flex, one qualified protected three-wire LiPo with bonded NTC and mating lead, two display pads, five insulating supports, an insulation sheet and two pack adhesive strips. The shell needs its own retention hardware, front window, microphone gasket, tray, bezel, back, three user caps, reset cap and strap hardware. Evaluate the optional window shim on the inert fit kit. None of these contribute to the board quantities.

The audit checks the circuit against `design.json`, partitions all references exactly once between placed and missing in `layout.json`, and compares placed references, values, paths and numbered pad nets to `W1D.kicad_pcb`. TP1–14, the fiducials and H1 (microphone drill) are board features. They must remain excluded from assembly. Empty paste apertures and mechanical anchors on J1 do not add electrical terminals. Check the board report separately for open routes.

Before assembly, freeze manufacturer part numbers, approved alternates, population variants, stackup and stencil. Resolve missing lands. Verify each footprint and pad function independently, then inspect the assembler's own polarity, centroid and rotation preview. No coordinates or rotations are inferred here.
