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
| W5 | Hardware | Worn with every load on, the [case model](case/README.md#closed-shell-thermal-screen--w5) gives 42.0 °C on the strap side and rim on a 5.5 V charger and 40.8 °C on battery. While charging, the thermostat stops the charge within a minute and the same surfaces peak at 41.0 °C. The glass, which faces away from the wrist, reaches 44.2 °C | [Surface temperatures](#measure-first) with every load on, on a charger and on battery. Check the lights behind their window |

## Display and time

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| T1 | Pass | LS013B7DH03, reflective, 128 × 128 at eleven full frames a second. The case checks project the 23.04 mm active square through the lens throughout the allowed display adjustment | |
| T2 | Firmware | 0.4 s a day in the trim model. Signed time advanced through a simulated update, confirmation and rollback | Measure drift, reset losses and retained SRAM |
| T3 | Hardware | 79 days at typical currents, where 75 leaves the 25% to spare | Current asleep, over several days |

## Inputs and outputs

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| IO1 | Hardware | Three captive keys. See the margins for switch logic levels. At 45° and 4 N the pad model delivers ≥2.195 N against 2.138 N to click. A flat 30° press can miss or hit a neighbour. See the [section](case/README.md#key-section--io1-and-io2) | Measure force, click and release on each key. Check bounce, leakage, wrist and sleeve contact |
| IO2 | Hardware | SW4 cuts processor power. The guarded film model takes a rounded 0.9 mm probe reaching 2.57 mm at 2.91 N | Check paper clip reach, puncture and accidental presses |
| IO3 | Hardware | u-blox BMD-340 at the board edge, copper at least 4.4 mm from it, as its maker asks. Only one of the module's own pads is nearer than 4.7 | Phone interoperability and a link at 5 m, worn |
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
| E1 | Hardware | 105 mAh pack with its own protection. Charged to at most 4.12 V and 66 mA against 4.2 V and 105 mA, only between trips set at 10 and 36 °C on a sensor pressed against the pack, with no firmware involved. In the [case model](case/thermal.py) charging never starts on a pack outside 0 to 45 °C anywhere the watch has to work, even on a flat pack | Charge cut off when warmed and cooled, and after quick replugs |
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
| B3 | Pass | All 54 order codes in stock for 15 boards. Display, pack and case parts on sale. One part is being discontinued and has a [named replacement](hardware/README.md#discontinued-parts). About 7 working days before shipping | |
| B4 | Hardware | Two plugs and a prepared, fitted kit. The [assembly budget](case/README.md#final-assembly--b4) totals 28 minutes | Time a complete build |
| B5 | Hardware | The case checks cover ±0.2 mm print error, soft supports, harness, flex and 10% pack swelling. Gauge and finish key stacks separately. Rehearse with the four-colour 3MF in the [case guide](case/README.md#trial-assembly) | Verify bridges, fit, glass support and closure on a print |
| B6 | Pass | About $133 each for five, before shipping and tax: board 96, display 12, pack 6, case and strap 19 | |
| B7 | Hardware | The margins. Typical values carry the allowance stated on their line | The [tightest](#tightest-margins), which depend on parts' worst cases adding up |
| B8 | Hardware | Electrical and design rules give 0 errors and 0 warnings. Two independent checks compared each part with its data sheet, and its position and angle with the published rotation tables | The service's own preview, which needs the upload. [ORDER.md](ORDER.md#3-check-the-preview) says what to compare |
| B9 | Hardware | A US$12 probe on a socket, two commands, no soldering. Rails and reset have labelled pads. The [board test](firmware/README.md#board-test) covers every function | Ten minutes, timed |

## The last circuit check

Someone who did not design the board derived every rail's currents and every pin's limits from the data sheets, simulated the supply coming and going, and advised holding the order. This is what changed since. What stays open is under [Only a built watch can settle](#only-a-built-watch-can-settle).

| Finding | Answer |
| --- | --- |
| A quick replug could leave charging enabled before the thermostat's first reading | Changed. D14 empties C28 through R61 within 20 ms of U4 refusing or USB going, and R58 halves what Q6 sees of U4's low level. U4 is now powered whenever the watch is, so it also remembers a refusal from before the plug. On a pack too flat to run it, U4 starts only once U2 has raised the supply, and can take 16 ms more to read. Charging may run for that fraction of a second before a refusal |
| U3's output could stand above its input for a long time when a sleeping watch loses its pack | Changed. D4 lets V3 hold up U3's input. A sleeping watch draws under 10 µA through it, which D4 passes at less than 0.24 V. The limit is 0.30 V. The fast case is [open](#only-a-built-watch-can-settle) |
| The pack's plug-in surge passed U15's pulse rating | Changed. R59, 2.2 Ω in series with C3, keeps it to 2.21 A from any source, even one without resistance. The limit is 2.5 A |
| The display's enable and its inversion clock could disagree | Changed. One Schmitt input takes the processor's enable and feeds both, so a reset that lets the pin float still gives one clean edge |
| C17 was smaller than the display maker recommends | Removed. The data sheet calls that capacitor a recommendation (Sharp LD-26X06A p25) and requires a rise of 50 ns or less (p13), which its 0.1 µF would prevent. Without it DISP also falls with the supply instead of after it |
| USB input limit above a 500 mA port | Changed to at most 498 mA with R3 |
| Sensor bus lows, recovery switch and sounder currents | Changed. R30 and R31 are 100 Ω, R57 and the larger R37 and R38 limit the other two |
| Infrared receiver's photodiode below the recommended area | Changed to 7.5 mm². 2.3 is recommended |
| The display's inputs may stand above its supply while that supply dies | Changed. U18 watches V3. When V3 falls to between 2.59 and 2.69 V, U18 pulls one line low within 50 µs, by its maker's maximum. That line closes AND gates in front of SI, SCLK, DISP and SCS, and DISP closes the one in front of COM. With every load on and every capacitor at its least, V3 takes 97 µs more to reach 1.65 V, the least the gates are rated for. The firmware sees the inversion clock stop and redraws the whole image afterwards. R67 to R71 draw more current from each line than its capacitance can return while V3 falls, so no line can lag above V3, whatever the gates' resistance. U18 then holds the lines low for at least 130 ms after V3 is back. No firmware takes part, so it works through sleep, reset, updates and crashes |
| Pulling the pack or holding the recovery button skips the display's shutdown sequence | Kept. The watch follows the sequence whenever it shuts itself down. Otherwise U18 takes all five inputs low at once, which Sharp does not warn against as damage. An image may linger |
| The charger's own protection may trip when the pack is plugged in | Answered by the order of assembly. With USB in first, the charger already holds the supply above the pack, so its battery switch closes onto nothing empty and there is no surge. Plugged in alone, a strong pack may pass the charger's 2.57 A for some microseconds. At worst the charger then refuses the pack until USB is plugged in (TI BQ25185 §6.3.7.3). That harms nothing. A resistor large enough to rule it out, 1.6 Ω, would take 0.15 V from the supply with every load on |
| Output high levels of the microphone and for the infrared supply | Kept. The data sheets quote them at 0.5 and 5 mA. These pins carry 0.5 mA at most |
| The processor's microphone supply pin charges 100 nF directly | Kept. 0.3 µC once per recording |
| The bus lows are not guaranteed at the light sensor's 0.40 V | Kept. The processor sinks at least 6 mA at 0.4 V and the bus asks 1.4 mA. See the margin below |
| The display's fingers are 0.35 mm wide, 0.05 more than the connector prefers | Changed. J3 is now the [Panasonic AYF531035](https://industry.panasonic.com/global/en/products/control/connector/fpc-ffc/number/ayf531035) that Sharp names for this display (LD-26X06A p23 and 24). Its maker asks for fingers of 0.35 ±0.03, an end 0.30 ±0.03 thick and 5.5 wide, which is this display's (Panasonic ACCTB1E p3) |
| The thermostat sat beside the pack, not on it, so a hot or cold pack could be charged | Changed. U4 is now under the pack and reads it through a soft thermal pad, with no copper planes around it to tell it the board's temperature instead. It charges between 10 and 36 °C and forgets nothing while the watch has power. The [case model](case/thermal.py) tries a watch that ran everything for hours at 35, 40 and 45 °C, or lay at 0 °C, then is plugged in at the worst moment at 0, 25 or 45 °C. Charging starts with the pack between 4.5 and 41.8 °C in still air, at U4's worst error and on every mesh, and between 2.9 and 44.9 °C in a storm. If the pad and the pack also conducted half as well as assumed, the one worst case, hours of everything on at 45 °C and then straight into freezing wind, would start at 45.8. A pack too flat to run U4 costs it its memory but also makes no heat. Anywhere in the 0 to 45 °C it has to work it then starts between 2.2 and 43.1 °C, storm included. Left flat in a freezer or a 60 °C car and plugged in straight after, it could charge for some minutes a few degrees beyond the pack's range, at under two thirds of the pack's rated current. The [case guide](case/README.md) asks for half an hour in a room first. The pad is one piece of the case kit |
| U4 alone had to sink C28's charge through D14 | Changed. R61 keeps it under 1 mA. Its maker asks for 1 kΩ or more at that output. With R11, 10 kΩ, the pull-up stays in its maker's range, and R8 and R65 keep the output below U4's own supply at any USB voltage. Only for the first milliseconds on a flat pack, before the charger has raised that supply, does it stand higher. The absolute limit of 6 V holds then too |
| The charge switch Q6 has no guaranteed current at U4's low level | Kept. At the 0.2 V left on its gate it would have to pass 18 µA to let the charger on. Its maker gives at most 250 µA at 0.5 V, and a transistor of this kind passes ten times less for every 0.12 V below that, so about 1 µA. [Step 2](#measure-first) tests it before any pack is fitted |
| The placement file gives pad centres, which differ from body centres by up to 2 mm | Kept. The service's library puts its origin there too. [ORDER.md](ORDER.md#3-check-the-preview) and the note to the service say so, and the preview shows a part that is off its pads |
| 271 vias were nearer to a mask opening than the 0.35 mm that plugging needs | Changed. Every via was routed again, and each hole is 0.35 mm or more from every opening |
| U2 and U5 stood 0.95 mm apart where 1.00 is recommended | Changed to 1.05 mm |
| A powered debug probe can feed an unpowered watch | Kept. The bring-up steps connect power first |
| A short press of the recovery button may not reset every sensor | Kept. The pressure sensor asks for 10 ms at ground. Hold the button for a second |

## Only a built watch can settle

Four questions have no guaranteed figure to answer them. In each, a bad result costs neither a new board nor a hazard.

**U3's output above its input while every light is on and the pack is pulled.** U15 disconnects U3's input from the falling supply. Its maker gives a typical 2 µs for that and no maximum. The margin is 31 µs before U3's 0.30 V limit, from the fastest fall the capacitors allow. If U15 were far slower than typical, V3's capacitors would feed the lights' 42 mA at most back through U3 for microseconds. Nothing heats or shorts, and the watch is losing power anyway. The lights cause most of the fall, so firmware that limits how many run at once slows it. [Step 6](#measure-first) measures it.

**Skin temperature (W5).** The model says 42.0 °C against 43 with every load on. It rests on how well this case sheds heat to air and wrist, which no data sheet gives. Measure on a dummy wrist, never first on skin. If it runs hotter, firmware dims the lights, or larger R47 and R60 do so for any firmware. U4 stops the charge by itself.

**The charger's battery protection when the pack is plugged in without USB.** Its maker gives the current at which it acts, but not how soon. If it acts, the watch stays off until USB is plugged in. The pack goes in once, and the case guide has USB in first. [Step 5](#measure-first) tries it the other way.

**What Q6 leaks at 0.2 V.** It should pass about 1 µA and may pass 18. [Step 2](#measure-first) finds out with a simulated cell, so no pack is at risk. If it leaked more, a smaller R58 by hand would cure it.

## Tightest margins

The smallest calculated reserves. The next section says what to measure.

| What | Calculated | Limit |
| --- | --- | --- |
| The 3 V supply when every load starts at once (E3) | 2.76 V on a pack at cutoff. U18 acts at 2.69 V or lower | Panel 2.70 V |
| Capacity between full charge and cutoff (usable range) | 86 mAh, from typical curves of this cell type | 84 mAh |
| U3's input on a pack at cutoff with every load on (E3) | 0.152 V above its output, with the maker's typical dropout raised by a quarter | 0.118 V |
| Average current on the minutes page (T3) | 45.2 µA | 47.8 µA |
| Strap side, worn, with USB at 5.5 V and every load on (W5) | 42.0 °C | 43 °C |
| A low from the debug probe against the processor's strongest pull (B9) | 0.284 of the 3 V supply, before the probe's own loss | 0.3 |
| A low on the sensor bus at the light sensor (IO8) | 0.37 V, scaling the processor's rated drive to this load | 0.40 V |
| Battery voltage reading with every load on (IO14) | 48 mV | 50 mV |

## Measure first

On the first board, in this order, before it is worn. Steps 1 to 4 need no pack and no display, so a fault there costs neither. The simulated cell is a 3.7 V bench supply with 47 Ω across it, so that it can also take current, on a PH plug in J2.

1. **Supplies from USB.** No short from V3, SYS or the + of J2 to ground. At J3, contacts 1 and 2 are both ground and 3 to 5 are all V3. Every other contact is separate. With USB in, SYS 4.3 to 4.8 V and V3 2.9 to 3.1 V. Under 500 mA with every light on.
2. **Charge interlock, simulated cell.** 53 to 66 mA into it at room temperature. Warm U4 above 39 °C, then cool it below 7 °C. Each time the current stops and U2's /CE goes high. It stays so through ten quick replugs.
3. **Display lines, 22 pF from each line to ground in place of the display, simulated cell.** Scope SI, SCLK, SCS, COM and DISP against V3 while cutting the cell with USB out: asleep, drawing, with every light on, and during an update. No line may stand above V3. All five are low before V3 passes 1.65 V and stay low 130 ms or more after it returns. COM runs at 54 to 65 Hz.
4. **Recovery.** With the simulated cell at 3.4 V, hold and release SW4. The watch must restart. If the charger cuts the cell off instead, USB restarts it. That costs convenience only.
5. **Display, then pack.** Unplug everything and fit the display. The folded tail must not change a reading when nudged. Plug in USB first, then the pack. With USB out the watch must keep running. On a spare moment unplug and replug the pack alone. If the watch then stays off until USB comes, the charger's own protection acted, which harms nothing.
6. **Losing supplies.** Scope SYS, LDO_IN and V3 while pulling the pack, once asleep and once with every light on. V3 must never stand more than 0.30 V above LDO_IN.
7. **Charging.** 53 to 66 mA into the pack, ending at 4.08 to 4.12 V.
8. **Charging hot and cold.** In the closed watch, lay the pack on its pad with its plug out and a thermocouple on it, and the simulated cell in J2. Chill the watch to −10 °C, plug in USB in the room and note the pack's temperature when current starts. Repeat from 45 °C after 20 minutes with every light on. Both must be within 0 to 45 °C.
9. **Sleep.** Under 48 µA from a 3.9 V pack on the minutes page, averaged over ten minutes, and V3 steady at 45 °C.
10. **Temperature.** In the closed watch at 30 °C on a dummy wrist, a bag of water held at 35 °C, with the board test's combined load: strap side and rim under 43 °C after 30 minutes on a 5.5 V charger, through two hot restarts of the charge, and on battery. The model says 42.0 and 40.8 °C. Still-air convection is the assumption it is most sensitive to. It uses 4 W/m²K, where textbook correlations give 7 to 8 for a surface this size. At 2 the strap side would reach 43.5 °C on a charger. Only then wear it.
11. **Signals.** A low on SDA and SCL under 0.40 V at U11, microphone level at 30 cm, and the infrared range both ways.

## NFC

W1 has no NFC tag, because no design could be shown to read within 10 mm without tuning each watch. The best loop that fits was calculated with a pack behind it and a copper cutout around it. At its weakest corner one phone model gave 1.204 V at the processor's field detector, whose maker gives 1.2 V as a **typical** threshold and no maximum. Moving the pack changed the loop from 2.40 to 1.73 µH, and no single tuning worked in both places. The maker of the best ferrite coil publishes its range on a test board only. The calculation was first checked against a published antenna measurement, and gave its inductance within 3%.
