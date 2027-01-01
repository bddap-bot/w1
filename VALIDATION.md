# What has been shown

Nobody has built this watch. Each requirement in [REQUIREMENTS.md](REQUIREMENTS.md) is one of:

- **Pass.** Every check it names has been made and passes.
- **Hardware.** Every check that can be made without a watch passes. What only a built watch can show is in the last column.
- **Firmware.** The board supports it and the parts that exist pass in simulation. The last column says what is still to be written. [Ready to order](REQUIREMENTS.md#how-to-use-it) allows that after ordering.
- **Fail.** A calculated margin is negative. The power-fail threshold and U3 reverse voltage calculations fail E3, E4 and B7.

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
| W1 | Pass | 49.5 × 42 × 10.5 mm and 21.7 cm³. At the worst print error 50 × 42.4 × 10.9 mm and 22.9 cm³, in the case checks | |
| W2 | Pass | Any 20 mm pass-through strap up to 1.05 mm thick, [case guide](case/README.md) | |
| W3 | Hardware | Every opening has a film, filter or plug | 20 s under a tap, and after sweat and key wear |
| W4 | Hardware | USB contacts have clamps rated 8 kV contact beside the socket. Every other opening is sealed, and the keys' grounded covers face it | |
| W5 | Hardware | The model gives 42.11 °C on the strap side and rim with keys released, 42.21 °C with all held and 42.76 °C if the processor also drives them high. The glass faces away from the wrist | Measure surface temperatures under load and during charge cutoff. Check the lights behind their window |

## Display and time

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| T1 | Pass | LS013B7DH03: reflective, 128 × 128, 23.04 × 23.04 mm (531 mm²). Eleven full frames a second | |
| T2 | Firmware | 0.4 s a day after trimming against a reference. Time keeps through resets that keep power | Setting the time by phone, keeping it across an update, and a day's drift |
| T3 | Hardware | 81 days at typical currents, where 75 leaves the 25% to spare | Current asleep, over several days |

## Inputs and outputs

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| IO1 | Hardware | Three side keys, 1.6 N click, film and reach in the case checks | Feel through the film |
| IO2 | Hardware | SW4 behind a 1.7 mm guard hole. It cuts the processor's power | Reach with a paper clip, no accidental press |
| IO3 | Hardware | u-blox BMD-340 at the board edge, no copper within 4.7 mm of it where its maker asks 4.4 | A link at 5 m, worn |
| IO4 | **Left out** | See [below](#nfc) | |
| IO5 | Pass | LIS2DW12 with its interrupt on a wake-capable pin | |
| IO6 | Hardware | LIS2MDL, distances from steel, magnets and currents in the margins | Heading after calibration, band fitted |
| IO7 | Pass | LPS22HH under a filtered hole | |
| IO8 | Pass | LTR-329 under clear film | |
| IO9 | Hardware | PDM microphone, 16 kHz, its own hole, tube and film | Recorded speech at 30 cm |
| IO10 | Hardware | 60 dB(A) at 10 cm with a 10 dB allowance for the case | Sound level, cased |
| IO11 | Hardware | 6.9 lux at 50 cm after ten minutes, with the dimmest LEDs and half the light lost | Lux at 50 cm for ten minutes |
| IO12 | Pass | RGB light behind clear film on the face | |
| IO13 | Hardware | Sends 4.2 m through 80% film. Receives from 2.4 m typically, 1.3 m with the weakest parts | Both distances with an ordinary remote and receiver |
| IO14 | Pass | MAX17048 within 50 mV once the load is light. U2 reports charging | |
| IO15 | Pass | Six spare pins, V3 and ground on labelled pads | |

## Programming and recovery

The [firmware guide](firmware/README.md#what-remains-for-p1-to-p7) lists what is simulated. The loader has no radio yet, so apps load over the debug socket until it has.

| ID | Status | Shown | Left |
| --- | --- | --- | --- |
| P1 | Firmware | QR enrollment and signed upload in simulation | The radio stack and the phone app, then 256 KiB in 60 s |
| P2 | Firmware | Two 320 KiB slots and 256 KiB of RAM. Every function is on the app's pins | Radio for apps |
| P3 | Firmware | Interrupted, corrupt, hanging and unconfirmed updates roll back in simulation | The health check on the watch |
| P4 | Firmware | SW4 is not wired to any processor pin. The loader and owner sit behind flash write protection in simulation | Upload in recovery. The protection on a real part |
| P5 | Firmware | Confirmed wipe survives lost power in simulation | Real flash timing |
| P6 | Firmware | Files carry no secret. The processor's random source makes it | The random source on a real part |
| P7 | Firmware | The clock and its flashlight in simulation | A watch running it |

## Power

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| E1 | Hardware | 105 mAh pack with its own protection. Charged to at most 4.12 V and 66 mA against 4.2 V and 105 mA, only from 10 to 40 °C, with no firmware involved | Charge cut off when warmed and cooled |
| E2 | Hardware | 5.1 kΩ on both CC pins. 90% in 2.6 h | Time to charge, both cables |
| E3 | Fail | The pack current calculation passes, but the supply dip can trigger the power-fail warning and stop lights, infrared and sound | Monitor V3, POFWARN and outputs on simultaneous starts at low battery and on USB |
| E4 | Fail | Pulling power with every light on can exceed the reverse limit at U3. A late warning at 2.66 V comes below the panel floor. Start orderly shutdown earlier. See [tightest margins](#tightest-margins) | Scope both rails together over temperature and capacitor lots |
| E5 | Hardware | USB runs the watch with no pack and wakes a tripped one | A start from a drained pack |
| E6 | Hardware | Charge limits are set by resistors. Pin loads and conflicts are in the margins | Check sustained output conflicts and pulse currents |

## Building

| ID | Status | Shown | Left for a built watch |
| --- | --- | --- | --- |
| B1 | Hardware | Every connection is on the board | The board test, without a case |
| B2 | Pass | Board checks. [MANUFACTURING.md](MANUFACTURING.md) has the house's rules and [ORDER.md](ORDER.md) the files | |
| B3 | Pass | All 48 order codes in stock for 15 boards. Display, pack and case parts on sale. One part is being discontinued and has a [named replacement](hardware/README.md#discontinued-parts). About 7 working days before shipping | |
| B4 | Hardware | Two plugs and a case, 28 minutes by the [case guide](case/README.md) | One timed build |
| B5 | Hardware | Case checks at ±0.2 mm | A print that closes |
| B6 | Pass | About $122 each for five, before shipping and tax: board 84, display 12, pack 6, case and strap 19 | |
| B7 | Fail | The earliest warning is above the loaded rail. U3 exceeds its reverse limit by 7.58 mV in the mixed capacitor calculation | Verify diode sharing and effective capacitance |
| B8 | Hardware | Electrical and design rules give 0 errors and 0 warnings. Two independent checks compared each part with its data sheet, and its position and angle with the published rotation tables | The service's own preview, which needs the upload. [ORDER.md](ORDER.md#3-check-the-preview) says what to compare |
| B9 | Hardware | A US$12 probe on a socket, one command, no soldering. Rails and reset have labelled pads. The [board test](firmware/README.md#board-test) covers every function | Ten minutes, timed |

## Tightest margins

Measure these first on a built watch.

| What | Calculated | Limit |
| --- | --- | --- |
| U3's output above its input when the pack is pulled with every light on (E4) | Typical diode voltage plus 10% gives 0.29964 V at both minimum capacitances and **0.30758 V** at minimum SYS and maximum V3. Interpolating maximum diode voltages gives 0.319 V at both minimum capacitances | 0.300 V |
| The display's common input above its supply in the same moment (E4) | 0.13 V, 63 µA | 0 V by the maker's table. A junction needs about 0.5 V to conduct |
| V3 when every load starts at once (E3) | 2.723 V on battery at cutoff and 2.776 V on USB with a dead or absent pack. Both clear the panel floor but fall below the nominal warning threshold. Response to a brief dip is unverified | Panel 2.70 V. POFWARN 2.80 V nominal, up to 2.94 V |
| V3 at sustained load (E3) | 2.874 V minimum. A warning can fire on enable. Check rearming after load shedding and again at full load | Up to 3.00 V to rearm with hysteresis |
| Capacity between full charge and cutoff (usable range) | 86 mAh, from typical curves of this cell type | 84 mAh |
| Strap side with USB at 5.5 V and every load on (W5) | 42.76 °C extrapolated at 26.86 K/W with all keys held against high outputs. At 28 K/W the estimate rises to 43.30 °C | 43 °C |
| Battery voltage reading with every load on (IO14) | 46 mV | 50 mV |
| Receiving infrared with the weakest parts (IO13) | 1.34 m | 1.25 m, the 1 m required plus 25% |

The first two need the case open and the lights on, and last a fraction of a millisecond.

## NFC

W1 has no NFC tag, because no design could be shown to read within 10 mm without tuning each watch. The best loop that fits was calculated with a pack behind it and a copper cutout around it. At its weakest corner one phone model gave 1.204 V at the processor's field detector, whose maker gives 1.2 V as a **typical** threshold and no maximum. Moving the pack changed the loop from 2.40 to 1.73 µH, and no single tuning worked in both places. The maker of the best ferrite coil publishes its range on a test board only. The calculation was first checked against a published antenna measurement, and gave its inductance within 3%.
