# Design studies

[W1D](W1D/README.md) explores a rechargeable watch with USB-C, solar and an optional larger display. Its CAD and power calculations are separate from the routed boards below.

## Rev C KiCad studies

Download `W1C-Hardware.zip` and `W1C-Checks.zip` from [GitHub Releases](https://github.com/bddap-bot/w1/releases) or run `make boards` from the repository root after [setting up the tools](../RELEASING.md).

| Project | mm | Layers | Vias | Total explicit track mm | Clock ground-fill overlap, LCD / mic |
|---|---|---|---|---|---|
| ../W1C | 48 × 45 | 4 | 161 | 1379 | 94% / 91% |
| W1C-2L | 48 × 45 | 2 | 168 | 1723 | 53% / 31% |
| W1C-Compact-4L | 44 × 42 | 4 | 154 | 985 | 92% / 80% |
| W1C-Compact-2L | 44 × 42 | 2 | 152 | 1345 | 41% / 47% |

Total explicit track includes ground routes and excludes pours. Run python3 metrics.py ../W1C/pcb/route.out W1*/pcb/route.out. The ground screen projects each clock centerline onto In1 for four layers or the opposite copper face for two layers. It excludes ground tracks, pads, fringing fields and frequency-dependent effects. A high number cannot establish good signal integrity. All four have zero ERC, DRC and schematic parity violations with the existing rules and exclusions. These checks cannot independently verify the custom component mappings or RF, noise and transient behavior.

The compact boards use a 2 × 4 expansion pad array, moved microphone, barometer, LED and associated parts, altered button locations and a relocated FPC. The 14.4% saving compares bounding rectangle areas. At unchanged nominal case margins the body could approach 50 × 48.5 mm, subject to a new mechanical design. Three old screw bosses conflict with simply scaling to the proposed corners. Recheck lid supports, switch actuation, mic path, vents, antenna wiring, glass fold and BLE keepout. The battery is only about 0.2 mm from the board edge. With the screen translated with the FPC, the microphone hole center is about 0.21 mm within the glass footprint. Plan a spacer channel or relocate the mic.

For a first prototype favor the compact four-layer direction after mechanical design and a power review. Seek comparable vendor quotes for 0.8 mm boards. Retain one-sided assembly, compare part availability and feeder charges, panel requirements, finish and fine pitch before choosing two layers. JLCPCB lists green 0.8 mm two-layer economy options with HASL. The baseline calls for ENIG. Changing finish requires assembly and pogo contact review. No savings are assumed.

## Power

Open [Power Lab](https://bddap-bot.github.io/w1/power/). See Power/sweep.csv for raw results and Power/study.py to regenerate with ngspice. Run the script from its own directory. Each of 36 source conditions has 10 steady or pulsed profiles and 9 independent switch-on tests. These are parameter sweeps, not probabilities. Assumptions and references are inside the page. No measured cell, RF or startup waveforms were available. The 2.7 V threshold belongs to the LCD. A transient excursion does not demonstrate visible failure, CPU reset or flash corruption.

At 3 V, full discharge and recharge of the nominal 11.5 µF sensor bank costs about 34.5 µC per wake before any sensor activity. At one wake per second that alone averages 34.5 µA. At an effective 8 µF it is 24 µA. C9, C12, C14, C15, C16, C21 and C22 feed this load. R1 also sinks about 3 µA when DISP is high at 3 V. Vary the switch slew in the model before changing hardware. TPS22919 has fixed slew. A slower startup may require changing the switch or splitting the power domains. Verify capacitor bias and vendor decoupling requirements before changing any value.

Bench priority is to scope BAT and SENS during cold starts, high-power transmit, sustained receive, microphone acquisition, LED and piezo use, flash erase and overlapping loads on representative fresh and aged cells. Measure rest current with the panel active and all apps idle. Keep protection against interrupted writes and measure the point where sensor standby beats repeated cold starts. Do not assume a single software policy covers arbitrary user firmware.

Sources
- https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf
- https://www.ti.com/lit/ds/symlink/tps22919.pdf
- https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/_tmp/nrf52840/autodita/current/parameters.i_radio.html
- https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/_tmp/nrf52840/autodita/current/parameters.i_cpu.html
- https://energizer.com/wp-content/uploads/2024/09/cr2032.pdf
- https://jlcpcb.com/capabilities/pcb-assembly-capabilities
- https://jlcpcb.com/help/article/pcb-assembly-price
