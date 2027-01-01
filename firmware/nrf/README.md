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
| [Controls](src/adapter.rs) | Keys and charger status, and lights on GPIOTE channels 0 to 3 |

Each `claim` is unsafe because it returns the only owner of its peripheral. The drivers poll. Interrupts only wake the processor and stay masked.

Any functions can run together. Each DMA driver has its own static buffer, so a transfer that never stops cannot write into reused memory. Its driver then refuses further work until reset.

- **Reset cause.** The recovery button removes the supply, which leaves RESETREAS at zero. A brownout does the same. Every other reset sets a bit, so KEY1 held through a crash or a watchdog reset does not enter recovery. The one-second hold keeps a tap during a brownout from doing so.
- **Pins.** `reset_pins` sets every pin first, because GPIO settings outlast a wake from System OFF.
- **NFC pads.** No net uses them. The [installed images](../release.py) make them ordinary pins, which stay in their reset state.
- **Debug port.** [startup.s](src/startup.s) reopens the debug port that revision 3 parts close at reset. It also needs UICR.APPROTECT, which the installed images set.
- **Power.** The apps turn on the DC/DC converter, whose inductor is inside the module.
- **Supply failure.** When V3 falls below 2.5 V (2.38 to 2.63 V) in an app, the power-fail comparator stops the lights, the infrared carrier and the sounder through PPI, without software. The lights go out at once, the others within 32 µs, and their pins end low. This acts once per failure. The flashlight then stays off until the app switches it off and on again, but the app can start the others again while the supply is still low. The comparator works only while HFCLK runs, so the clock runs the crystal whenever the flashlight is on.
- **Microphone.** It and its clock buffer have power only during a recording.

## Tests

```sh
cargo test --release --locked -p w1-nrf  # drivers against a register model
bash nrf/build.sh                        # Arm images
python3 nrf/emulate.py                   # the clock on an emulated Cortex-M4
python3 nrf/selftest.py                  # the board test, with a scripted operator
```

[machine.py](machine.py) models the board for both emulator scripts and for the loader tests in [device/](../device/).
