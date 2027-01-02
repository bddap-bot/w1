# What has been shown

Nobody has built this watch. Each requirement in [REQUIREMENTS.md](REQUIREMENTS.md) is one of:

- **Pass.** Every check it names has been made and passes.
- **Hardware.** Every check that can be made without a watch passes. What only a built watch can show is in the last column.
- **Firmware.** The board supports it and the parts that exist pass in simulation. The last column says what is still to be written. [Ready to order](REQUIREMENTS.md#how-to-use-it) allows that after ordering.

IO4 is left out, as it allows.

| Short name | Evidence | Repeat it with |
| --- | --- | --- |
| margins | [analysis.txt](hardware/fab/analysis.txt), selected margins. The command prints the full table | `python3 hardware/analysis.py` |
| board checks | [checks.txt](hardware/fab/checks.txt), design rules, electrical rules, assembly rules and the package | `nix-shell --run 'make hardware'` |
| stock | [stock.csv](hardware/fab/stock.csv) and [price.csv](hardware/fab/price.csv) | `python3 hardware/stock.py` |
| circuit | [circuit.py](hardware/circuit.py), every pin of every part, compared with its data sheet by someone other than the author | `python3 hardware/circuit.py` |
| case checks | [checks.txt](https://bddap-bot.github.io/w1/case/checks.txt), clearances, reach and heat with ±0.2 mm print error | `nix-shell --run 'make case'` |
| simulators | Firmware images on emulated processors | `nix-shell --run 'make check simulate'` |

## Wearing

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| W1 | Pass | Case checks give 46.68 × 42 × 10.906 mm and 21.382 cm³, including the wrist guard and lugs. The tolerance envelope is 47.16 × 42.4 × 11.27 mm and 22.535 cm³ | |
| W2 | Pass | Two integral rails take a 20 mm pass-through strap up to 1.05 mm thick. The case checks probe both slots and bars. See the [case guide](case/README.md) | |
| W3 | Hardware | The case checks probe sheet bonds, film coverage, port seals, vent and USB collar | Check for water after sweat, 20 s under a tap, key cycling and USB resealing |
| W4 | Hardware | USB pads have ground or [TPD1E05U06](https://www.ti.com/lit/ds/symlink/tpd1e05u06.pdf) clamps rated 12 kV contact and 15 kV air. The case checks probe the insulating collar and seals | The voltage left at the charger when a finger sparks to the closed watch |
| W5 | Hardware | Worn with every load on, the [case model](case/README.md#closed-shell-thermal-screen--w5) gives 41.7 °C on the strap side and rim on a 5.5 V charger and 40.8 °C on battery. While charging, the thermostat stops the charge within a minute and the same surfaces peak at 41.1 °C. The glass, which faces away from the wrist, reaches 44.4 °C | [Surface temperatures](#measure-first) with every load on, on a charger and on battery. Check the lights behind their window |

## Display and time

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| T1 | Pass | LS013B7DH03, reflective, 128 × 128 at eleven full frames a second. The case checks project the 23.04 mm active square through the lens throughout the allowed display adjustment | |
| T2 | Firmware | 0.4 s a day in the trim model. Signed time advanced through a simulated update, confirmation and rollback | Measure drift, reset losses and retained SRAM |
| T3 | Hardware | 81 days at typical currents, where 75 leaves the 25% to spare | Current asleep, over several days |

## Inputs and outputs

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| IO1 | Hardware | Three captive keys. See the margins for switch logic levels. At 45° and 4 N the pad model delivers ≥2.195 N against 2.138 N to click. A flat 30° press can miss or hit a neighbour. See the [section](case/README.md#key-section--io1-and-io2) | Measure force, click and release on each key. Check bounce, leakage, wrist and sleeve contact |
| IO2 | Hardware | SW4 cuts processor power. The guarded film model takes a rounded 0.9 mm probe reaching 2.57 mm at 2.91 N | Check paper clip reach, puncture and accidental presses |
| IO3 | Hardware | u-blox BMD-340 at the board edge, no copper within 4.7 mm of it where its maker asks 4.4 | Phone interoperability and a link at 5 m, worn |
| IO4 | **Left out** | See [below](#nfc) | |
| IO5 | Pass | LIS2DW12 with its interrupt on a wake-capable pin | |
| IO6 | Hardware | LIS2MDL, distances from steel, magnets and currents in the margins | Heading after calibration, band fitted |
| IO7 | Pass | LPS22HH shares the cavity with the SF2 filter. The case checks probe the open air path and filter gaps | |
| IO8 | Pass | The full VEML3328 outline and registration allowance project through clear polyester | |
| IO9 | Hardware | PDM microphone, 16 kHz. The case checks probe the board hole, tube, film and lens opening | Recorded speech at 30 cm |
| IO10 | Hardware | Case estimate of 55.8 dB(A) at 10 cm including the film and 4 dB duct allowance | Sound level, cased |
| IO11 | Hardware | D9 and D10 face clear film at the edge. 7.3 lux at 50 cm after ten minutes on battery, with half the light lost in the window and the least favourable LEDs. On a charger the board itself cuts the current to 70% to stay cool, which leaves 8.2 lux through a window that loses 20% and 5.2 through one that loses half | Lux at 50 cm for ten minutes |
| IO12 | Hardware | The D12 projection clears the face under unprinted polyester | Blue and green seen in daylight |
| IO13 | Hardware | Sends 4.2 m through 80% film. Receives from at least 2.7 m with the weakest parts and half the light lost | Both distances with an ordinary remote and receiver |
| IO14 | Pass | MAX17048 within 50 mV once the load is light. U2 reports charging | |
| IO15 | Pass | Six spare pins, V3 and ground on labelled pads | |

## Programming and recovery

The [firmware guide](firmware/README.md#what-remains-for-p1-to-p7) lists what is simulated. The [packet simulation](firmware/ble/README.md#packet-simulation) runs the install image.

| ID | Status | Shown | Left |
| --- | --- | --- | --- |
| P1 | Firmware | [Android client](firmware/android/README.md#simulation) and CLI writes matched. QR enrollment, stranger refused and 256 KiB in 39.498 simulated seconds at a 15 ms interval | Camera, GATT and hardware timing |
| P2 | Pass | Two 320 KiB slots and 256 KiB of RAM. Apps can link the [peripheral](firmware/nrf/README.md#ble-peripheral) within the existing map | |
| P3 | Firmware | Installed clock reports progress and confirms on watchdog reset in simulation. A missed report rolls back | Verify reset cause and watchdog on hardware |
| P4 | Firmware | SW4 is not wired to any processor pin. The loader and owner sit behind flash write protection in simulation | Repeat the simulated recovery upload and check protection on a real part |
| P5 | Firmware | Confirmed wipe survives lost power in simulation | Real flash timing |
| P6 | Firmware | Files carry no secret. The processor's random source makes it | The random source on a real part |
| P7 | Firmware | The clock and its flashlight in simulation | A watch running it |

## Power

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| E1 | Hardware | 105 mAh pack with its own protection. Charged to at most 4.12 V and 66 mA against 4.2 V and 105 mA, only between trips set at 10 and 40 °C, with no firmware involved | Charge cut off when warmed and cooled, and after quick replugs |
| E2 | Hardware | 5.1 kΩ on both CC pins. 90% in 2.6 h | Time to charge, both cables |
| E3 | Hardware | All loads at once take 95 mA of the pack's 105, and every supply stays in range down to the cutoff, in the margins | The board test's combined run on a low pack |
| E4 | Hardware | Plugging, unplugging and flat packs, in the margins. The clock clears the panel before it stops. The [tightest](#tightest-margins) case is pulling the pack with every light on | Pulling USB and the pack while running, with both rails on a scope |
| E5 | Hardware | USB runs the watch with no pack and wakes a tripped one | A start from a drained pack |
| E6 | Hardware | Charge limits are set by resistors. Pin loads and conflicts are in the margins | Check sustained output conflicts and pulse currents |

## Building

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| B1 | Hardware | All electrical connections are on the board. The case checks account for the added parts | Test the bare board with only pack and display |
| B2 | Pass | Board checks. [MANUFACTURING.md](MANUFACTURING.md) has the house's rules and [ORDER.md](ORDER.md) the files | |
| B3 | Pass | All 51 order codes in stock for 15 boards. Display, pack and case parts on sale. One part is being discontinued and has a [named replacement](hardware/README.md#discontinued-parts). About 7 working days before shipping | |
| B4 | Hardware | Two plugs and a prepared, fitted kit. The [assembly budget](case/README.md#final-assembly--b4) totals 28 minutes | Time a complete build |
| B5 | Hardware | The case checks cover ±0.2 mm print error, soft supports, harness, flex and 10% pack swelling. Gauge and finish key stacks separately. Rehearse with the four-colour 3MF in the [case guide](case/README.md#trial-assembly) | Verify bridges, fit, glass support and closure on a print |
| B6 | Pass | About $127 each for five, before shipping and tax: board 90, display 12, pack 6, case and strap 19 | |
| B7 | Hardware | The margins. Typical values carry the allowance stated on their line | The [tightest](#tightest-margins), which depend on parts' worst cases adding up |
| B8 | Hardware | Electrical and design rules give 0 errors and 0 warnings. Two independent checks compared each part with its data sheet, and its position and angle with the published rotation tables | The service's own preview, which needs the upload. [ORDER.md](ORDER.md#3-check-the-preview) says what to compare |
| B9 | Hardware | A US$12 probe on a socket, two commands, no soldering. Rails and reset have labelled pads. The [board test](firmware/README.md#board-test) covers every function | Ten minutes, timed |

## The last circuit check

Someone who did not design the board derived every rail's currents and every pin's limits from the data sheets, simulated the supply coming and going, and advised holding the order. What changed since, and what did not.

| Finding | Answer |
| --- | --- |
| A quick replug could leave charging enabled before the thermostat's first reading | Changed. D14 empties C28 through R61 within 20 ms of U4 refusing or USB going, and R58 halves what Q6 sees of U4's low level. Charging can run at most 81 ms before a refusal |
| U3's output could stand above its input for a long time when a sleeping watch loses its pack | Changed. D4 lets V3 hold up U3's input, 0.24 V apart against a limit of 0.30 V |
| The pack's plug-in surge passed U15's pulse rating | Changed. R59 in series with C3 takes it from 3.6 A to 0.7 A in the maker's model. The limit is 2.5 A |
| The display's enable and its inversion clock could disagree | Changed. The clock now runs from the enable itself |
| C17 was smaller than the display maker recommends | Changed to 470 pF. The maker's figure is 560 pF or more with a rise of 50 ns or less (Sharp LD-28410A p36), and 560 pF with this driver could take 50.6 ns |
| USB input limit above a 500 mA port | Changed to at most 498 mA with R3 |
| Sensor bus lows, recovery switch and sounder currents | Changed. R30 and R31 are 100 Ω, R57 and the larger R37 and R38 limit the other two |
| Infrared receiver's photodiode below the recommended area | Changed to 7.5 mm². 2.3 is recommended |
| The display's inputs may stand above its supply while that supply dies | Changed in firmware. All five inputs are driven from the display's own supply, so they follow it within 1 mV while it is above 1.65 V, the least the buffers work at (TI SCES381O §5.3). A failing supply now also takes DISP low in hardware at 2.38 V or higher whenever the processor runs, which stops the inversion clock within 50 µs, so C17, the only input with more than picofarads, is empty before then. SCS, SI and SCLK rest low except while the processor writes, and R22 to R24 take the buffers' inputs low within 30 µs of its reset. Asleep, the supply falls over tens of milliseconds and the same resistors act. What no maker states is how the buffers behave between 1.65 V and the processor's reset, 1.2 to 1.7 V, so the lines are [measured](#measure-first) |
| Pulling the pack or holding the recovery button skips the display's shutdown sequence | Kept. The watch follows the sequence whenever it shuts itself down, and a failing supply still takes DISP low first. Sharp asks for it to avoid an image that lingers and names no damage |
| The charger's own protection may trip when the pack is plugged in | Kept. Its switch conducts through its body first, so SYS is within a diode drop before the switch closes. About 0.6 V is left across 0.45 Ω of path, 1.3 A against a trip at 2.57 A or more, and it retries after 250 ms |
| Output high levels of the microphone and for the infrared supply | Kept. The data sheets quote them at 0.5 and 5 mA. These pins carry 0.5 mA at most |
| The processor's microphone supply pin charges 100 nF directly | Kept. 0.3 µC once per recording |
| The bus lows are not guaranteed at the light sensor's 0.40 V | Kept. The processor sinks at least 6 mA at 0.4 V and the bus asks 1.4 mA. See the margin below |
| The display's fingers are 0.35 mm wide, 0.05 more than the connector prefers | Changed. J3 is now the [Panasonic AYF531035](https://industry.panasonic.com/global/en/products/control/connector/fpc-ffc/number/ayf531035) that Sharp names for this display (LD-26X06A p23 and 24). Its maker asks for fingers of 0.35 ±0.03, an end 0.30 ±0.03 thick and 5.5 wide, which is this display's (Panasonic ACCTB1E p3). The lands are the same as before |
| The thermostat sits beside the pack, not on it, so a cold pack could be charged | Kept, with a rule for use. It allows charging only between 10 and 40 °C. In the [case model](case/thermal.py), a watch plugged in anywhere from 0 to 45 °C, the range [required](REQUIREMENTS.md), keeps its pack inside the maker's 0 to 45 °C. Brought in at −10 °C and plugged in at once with every light on, its pack would still be at −6 °C when charging starts, and at 52 °C out of a 60 °C car. Leave such a watch in a room for 20 minutes first |
| U4 alone had to sink C28's charge through D14 | Changed. R61 keeps it under 1 mA. Its maker asks for 1 kΩ or more at that output |
| The charge switch Q6 has no guaranteed current at U4's low level | Kept. At the 0.2 V left on its gate it would have to pass 18 µA to let the charger on. Its maker gives at most 250 µA at 0.5 V, and a transistor of this kind passes ten times less for every 0.12 V below that, so about 1 µA |
| Repeated trips while the pack is plugged in can latch the charger's battery switch off | Kept. Four trips within two seconds do it, by 2.57 A at the least. The path of cell, protection, wires and contacts would have to be under 0.23 Ω and is estimated at 0.45 Ω. Plugging in USB clears it |
| The regulator's reverse voltage has no guarantee outside 25 °C | Kept, and [measured first](#measure-first) |
| The placement file gives pad centres, which differ from body centres by up to 2 mm | Kept. The service's library puts its origin there too. [ORDER.md](ORDER.md#3-check-the-preview) and the note to the service say so, and the preview shows a part that is off its pads |
| 271 vias were nearer to a mask opening than the 0.35 mm that plugging needs | Changed. Every via was routed again |
| U2 and U5 stood 0.95 mm apart where 1.00 is recommended | Changed to 1.05 mm |
| A powered debug probe can feed an unpowered watch | Kept. The bring-up steps connect power first |
| A short press of the recovery button may not reset every sensor | Kept. The pressure sensor asks for 10 ms at ground. Hold the button for a second |

## Tightest margins

The smallest calculated reserves. The next section says what to measure.

| What | Calculated | Limit |
| --- | --- | --- |
| U3's output above its input when a watch loses its pack (E4) | 0.24 V, held by D4. 0.12 V in the fast case with every light on | 0.30 V |
| The 3 V supply when every load starts at once (E3) | 2.77 V on a pack at cutoff. The power-fail cutoff acts at 2.63 V or lower | Panel 2.70 V |
| Capacity between full charge and cutoff (usable range) | 86 mAh, from typical curves of this cell type | 84 mAh |
| Strap side, worn, with USB at 5.5 V and every load on (W5) | 41.7 °C, and 42.0 °C if the case sheds heat as badly as 28 K/W | 43 °C |
| A low from the debug probe against the processor's strongest pull (B9) | 0.284 of the 3 V supply, before the probe's own loss | 0.3 |
| A low on the sensor bus at the light sensor (IO8) | 0.37 V, scaling the processor's rated drive to this load | 0.40 V |
| Battery voltage reading with every load on (IO14) | 47 mV | 50 mV |

## Measure first

On the first board, in this order, before it is worn. Steps 1 to 3 come before the pack goes in.

1. **Continuity.** With a display fitted, each of the ten contacts of J3 against its test pad or neighbour part, and no short between neighbours. The folded tail must not change the reading when nudged.
2. **Supplies from USB, no pack.** SYS 4.3 to 4.8 V, V3 2.9 to 3.1 V. Current into USB under 500 mA with every light on.
3. **Charge interlock, no pack.** U2's /CE must go high, which refuses, when U4 is warmed above 45 °C and when it is cooled below 0 °C, and stay high through ten quick replugs while warm.
4. **Charging, pack fitted and watched.** 53 to 66 mA into the pack, ending at 4.08 to 4.12 V, and none within a second of a refusal. Tape a thermocouple to the pack and repeat with a watch taken from a freezer: no charge while the pack is below 0 °C.
5. **Losing supplies.** Scope SYS, LDO_IN and V3 while pulling the pack, once asleep and once with every light on. V3 must never stand more than 0.30 V above LDO_IN. Scope the pack current as it is plugged in. It must settle without the charger tripping repeatedly.
6. **Display lines.** At J3, no input above V3 in step 5, DISP low before V3 falls below 2.3 V with the lights on, and COM at 54 to 65 Hz.
7. **Sleep.** Under 48 µA from a 3.9 V pack on the minutes page, averaged over ten minutes, and V3 steady at 45 °C.
8. **Temperature.** In the closed watch at 30 °C, on an arm, with the board test's combined load held: strap side and rim under 43 °C after 30 minutes on a 5.5 V charger and on battery. Add a thermocouple on U2 and one on the pack. The model says 41.7 and 40.8 °C, and still-air convection is the assumption it is most sensitive to. It uses 4 W/m²K, where textbook correlations give 7 to 8 for a surface this size. At 2 the strap side would reach 43.6 °C on a charger. If it runs hotter than modelled, firmware can dim the lights.
9. **Signals.** A low on SDA and SCL under 0.40 V at U11, microphone level at 30 cm, and the infrared range both ways.

## NFC

W1 has no NFC tag, because no design could be shown to read within 10 mm without tuning each watch. The best loop that fits was calculated with a pack behind it and a copper cutout around it. At its weakest corner one phone model gave 1.204 V at the processor's field detector, whose maker gives 1.2 V as a **typical** threshold and no maximum. Moving the pack changed the loop from 2.40 to 1.73 µH, and no single tuning worked in both places. The maker of the best ferrite coil publishes its range on a test board only. The calculation was first checked against a published antenna measurement, and gave its inductance within 3%.
