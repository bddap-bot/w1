# w1-nrf

Laboratory nRF52840 adapter for [w1-bsp](../bsp/README.md) on [D2](../../studies/W1D/README.md). This library is unbuilt hardware work. There is no deployable binary. The Renode app uses a separate capture backend. Never flash this experiment.

## Check from the firmware workspace

```sh
cargo test --locked -p w1-nrf
cargo build --locked --release --lib -p w1-nrf --target thumbv7em-none-eabihf
cargo doc --locked --no-deps -p w1-nrf --target thumbv7em-none-eabihf
```

Host tests run the same register setup and transfer logic against a [register model](src/probe.rs). They check signal polarities, wire bytes, the configured path through 128 simulated ticks, timeout handling and an unacknowledged DMA stop. They do not simulate analog signals, memory ordering on silicon, graphics timing or power.

## Cold-start contract

Only trusted board startup code on the exact target may call the unsafe claim functions. Call each once, before handing out peripherals to other code. These are exclusive reservations. Do not run against a SoftDevice or another owner of the same channels. Coordinate any future radio stack and loader handoff before integration.

| Owner | Reservations | Operation |
| --- | --- | --- |
| `Controls::claim()` | KEY1–3, FLASH, RGB_R/G/B | External key pull-ups, active-high flashlight and active-low RGB. Pass `pressed()` directly to the BSP's debouncer. |
| `Lcd::claim()` | LFCLK startup, five LCD pins, SPIM2 and its shared peripheral ID | Require stable power with the panel inputs low. Use a 32.768 kHz crystal. Configure mode 0 at 1 MHz, MSB first, MISO disconnected. |
| `Display::start(&mut lcd)` | RTC2, PPI channel 0 and its fork, GPIOTE channels 0 and 1 | Clear the panel, then start a hardware inversion signal. The display handle borrows the adapter. |

[The pin table](../../studies/W1D/electrical/pins.csv) supplies all connections. The board must limit LED current in hardware and keep the lights off through reset. The controls API does not expose the physical reset signal.

* RTC2 prescaler 255 divides LFCLK to 128 ticks/s. Each tick triggers GPIOTE OUT[0] to toggle EXTCOMIN and SET[1] to keep DISP high. Both rise on the first tick. The calculated square wave is 64 Hz without a CPU interrupt. Measure the energy cost of waking the peripheral clock for each event during System ON idle.
* SPIM2 reads an 18-byte static RAM buffer. This supports commands stored in flash as well as framebuffer data. Transfers are synchronous and polled. A timeout requests STOP. If STOPPED never arrives, further writes fail with `Stalled` and the buffer stays reserved. Quiesce DMA before clearing any RAM used for enrollment. Poll limits are iteration bounds, not calibrated timeout durations.
* Scope SCS, SI, SCLK, DISP and EXTCOMIN through power-up, sleep, brownout and recovery. High-drive DISP is provisional. Measure rise and fall times with the real panel load. Verify clock startup and chip revision errata before relying on the PPI path.
* Dropping the adapter leaves inversion active. System OFF, hard reset, untrusted native firmware and power-down need a separate safe panel shutdown or independent inversion source. This adapter alone cannot maintain inversion if software can reconfigure those peripherals.

The register offsets and fields were checked against Nordic's nRF52840 SVD and product specification for [CLOCK](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html), [RTC](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rtc.html), [PPI](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ppi.html), [GPIOTE](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpiote.html), [GPIO](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpio.html) and [SPIM](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/spim.html).
