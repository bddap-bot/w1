# w1-nrf

nRF52840 drivers for [w1-bsp](../bsp/README.md), the [clock](src/clock.rs) and the [board test](src/selftest.rs). See the [firmware guide](../README.md) for how to use those two.

| Driver | Peripheral |
| --- | --- |
| [Lcd](src/lcd.rs) | SPIM2, in step with COM |
| [SensorBus](src/twim.rs) | TWIM0 at 100 kHz, with recovery of a stuck bus |
| [Ticker](src/ticker.rs) | RTC2 at 128 Hz, for time and wake-ups |
| [RecoveryKeys](src/recovery.rs) | RTC1 at 1024 Hz |
| [Sounder](src/sound.rs) | PWM3, both sides of the sounder in opposite phase, for at most 32 s |
| [Infrared](src/infrared.rs) | PWM0 and TIMER1 |
| [Microphone](src/mic.rs) | PDM at 16 kHz |
| [Beacon](src/radio.rs) | RADIO, a fixed test advertisement only |
| [RandomBlock](src/entropy.rs) | RNG with bias correction |
| [TrialWatchdog](src/watchdog.rs) | WDT, four seconds, never fed |
| [Controls](src/adapter.rs) | Keys and charger status, and lights on GPIOTE channels 0 to 3. Channel 4 is DISP |

Each `claim` is unsafe because it returns the only owner of its peripheral. The drivers poll. Interrupts only wake the processor and stay masked.

Any functions can run together. Each DMA driver has its own static buffer, so a transfer that never stops cannot write into reused memory. Its driver then refuses further work until reset.

- **Reset cause.** The recovery button removes the supply, which leaves RESETREAS at zero. A brownout does the same. Every other reset sets a bit, so KEY1 held through a crash or a watchdog reset does not enter recovery. The one-second hold keeps a tap during a brownout from doing so.
- **Pins.** `reset_pins` sets every pin first, because GPIO settings outlast a wake from System OFF.
- **NFC pads.** No net uses them. The [installed images](../release.py) make them ordinary pins, which stay in their reset state.
- **Debug port.** [startup.s](src/startup.s) reopens the debug port that revision 3 parts close at reset. It also needs UICR.APPROTECT, which the installed images set.
- **Power.** The apps turn on the DC/DC converter, whose inductor is inside the module.
- **Supply failure.** When V3 falls below 2.5 V (2.38 to 2.63 V) in an app, the power-fail comparator stops the lights, the infrared carrier and the sounder and takes DISP low through PPI, without software. The lights and DISP go at once, the others within 32 µs, and their pins end low. DISP also stops the inversion clock, so the panel's inputs are low before its supply goes. This acts once per failure. If the supply recovers, the clock shows its image again at its next wake. The flashlight then stays off until the app switches it off and on again, but the app can start the others again while the supply is still low. The comparator works only while HFCLK runs, so the clock runs the crystal whenever the flashlight is on.
- **Microphone.** It and its clock buffer have power only during a recording.

## Tests

```sh
cargo test --release --locked -p w1-nrf  # drivers against a register model
bash nrf/build.sh                        # Arm images
python3 nrf/emulate.py                   # the clock on an emulated Cortex-M4
python3 nrf/selftest.py                  # the board test, with a scripted operator
```

[machine.py](machine.py) models the board for both emulator scripts and for the loader tests in [device/](../device/).

## BLE peripheral

[Peripheral](src/ble/mod.rs) is a single-connection LE 1M stack. It polls like the other drivers so the loader can keep interrupts masked, keep its vectors at zero and use the existing blocking flash driver. It uses the [nRF52840 radio](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/radio.html) shortcuts for the 150 µs turnaround. It runs from the module's 32 MHz crystal, checks Y1 at startup and uses TIMER0 with PPI channel 6 for packet end times. It needs no GPIO or interrupt. The power-fail routes use channels 0 through 5. Infrared and board tests use TIMER1 and TIMER2. Only the separate test image uses Beacon.

After reset, implement [Service](src/ble/mod.rs) with your own UUID and values, claim Peripheral once and call `advertise` at intervals with jitter. It blocks while connected. Keep both crystals on. The loader enters it after the recovery gesture and the wipe window. An app can use the same driver after handoff. The loader sets flash write protection before dispatch. Check enforcement on a board.

The subset of the [link layer](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Core_v6.3/out/en/low-energy-controller/link-layer-specification.html) here uses legacy advertising, channel selection algorithm 1, one packet pair per event, retransmission and data length exchange. It skips events during erases. Check missed events, packet turnaround, phone discovery and supervision on a board. No bonding or confidentiality. A nearby peer can occupy the link. Use a signed application protocol for privileged requests.
