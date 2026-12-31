# w1-bsp

A small, allocation-free Rust library for the proposed D2 watch. The same display, controls and infrared code runs on the host and on Cortex-M4. The crate uses `no_std`, forbids unsafe code and has no external dependencies. It has only been exercised in software.

From `firmware/` run the following.

```sh
cargo test --locked -p w1-bsp
cargo build --locked -p w1-bsp --release --target thumbv7em-none-eabihf --lib
cargo run --locked -p w1-bsp --example watch > face.pbm
cargo run --locked -p w1-bsp --example watch -- qr > test-qr.pbm
cargo doc --locked -p w1-bsp --no-deps --open
```

The [host example](examples/watch.rs) writes a 128 × 128 PBM image to stdout. It simulates a Key 1 double press and reports display traffic on stderr. The QR option in this example accepts no secret and always uses the public test fixture.

With the project Python dependencies installed, run `python3 bsp/tests/scan.py` from `firmware/`. This optional test generates 256 synthetic fixtures, compares each original and alternate symbol pixel-for-pixel with Python qrcode and attempts to read each at native resolution. OpenCV 5.1.0 decoded 249 on the first image and all seven misses on the first retry. These were direct image inputs. Test actual phones, LCD contrast, lighting and the cover separately. Other decoder versions may behave differently.

## Draw from an app

```rust
use w1_bsp::{display::{Color, Display, Panel}, face};

fn tick<P: Panel>(screen: &mut Display<P>, h: u8, m: u8, s: u8) -> Result<usize, P::Error> {
    face::draw(screen, h, m, s);
    screen.pixel(120, 7, Color::Black);
    screen.flush()
}
```

Create a display once with `Display::start(&mut panel)?`. Screen coordinates start at the upper left. Drawing clips outside the glass. The [LCD](../../studies/W1D/display.md) is rotated, so each changed column requires one gate line on the wire. Redrawing an identical face costs zero transfers. Changing 10:08:31 to 10:08:32 sent 10 lines in the host test, or 200 bytes including framing. A full update costs 2,560 bytes. Each line gets one 20-byte transaction to [limit the delay to COM inversion](../nrf/README.md#lcd-timing-and-faults). The driver attempts release after every selection or write error. A failed release also invalidates the frame. The next successful flush repaints the entire image. Keep the 2 KiB framebuffer alive between ticks. For a minutes-only watch use `face::draw_minutes(screen, h, m)` on white, then redraw only when the displayed minute changes. The [nRF52840 clock](../nrf/README.md#watch-controls) demonstrates both modes and key input.

Call `screen.refresh()?` to rewrite even unchanged lines from RAM. The reference firmware does this once per hour and uses ordinary `flush()` between rewrites. Keep inversion running throughout. A write-only panel cannot report memory upsets. See [static images](../nrf/README.md#static-images).

Implement [`Panel`](src/display.rs) for a dedicated, active-high-select, mode 0 SPI bus at 500 kHz. Keep each SCS high interval shorter than the 7.8125 ms between EXTCOMIN edges, including any preemption. Finish every transfer synchronously. Report errors from both `Panel::select` calls. A [hardware sequencer](../nrf/README.md#lcd-timing-and-faults) may defer the edges to `write` if it preserves physical setup, hold and low time. Make deselection safe even if selection failed. The board adapter must run 64 Hz EXTCOMIN independently of drawing and CPU sleep, including through app failure, or arrange a qualified panel shutdown. See [Sharp LD-2023X05](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf) §§6-2, 6-3, 6-6 and 6-8. Initialization and scan direction still need verification on real glass.

## Pack voltage

Call `meter.millivolts()` on the [nRF52840 adapter](../nrf/src/battery.rs) or supply a [battery::Input](src/battery.rs) for a host fixture. The driver enables the high-side switch, waits at least 5 ms, takes one sample and switches off the divider before returning the reading or an error. Zero, negative and saturated codes are rejected. A timeout must never return a stale sample.

The 30 kΩ / 2 kΩ divider (R23/R24) gives 9600 mV full scale at STO with a 0.6 V reference and gain 1. The result rounds once to the nearest millivolt. This is numerical resolution only. Characterize divider settling, ADC loading, reference and offset error, leakage and the effect of simultaneous loads with a battery simulator. The [board](../../studies/W1D/electrical/board.md) still lacks a qualified sense circuit. Keep this reading out of charging and update policy.

## Sounder

The [D2 sounder](src/sound.rs) accepts short fixed-pitch alerts. After board startup claims the [nRF adapter](../nrf/src/sound.rs), call `buzzer.play(&[Tone(40), Rest(30), Tone(40)])?` with `use w1_bsp::sound::Step::*;`. Durations are in milliseconds. A zero interval or more than 250 ms total rejects the entire request before the first tone. The call blocks and requests low idle even on failure. An empty pattern just requests idle. Host fixtures can implement `sound::Output` and inspect one Boolean per millisecond.

## Inputs and infrared

```rust
use w1_bsp::buttons::{Buttons, Key};

let mut keys = Buttons::default();
let mut light_on = false;
// In a GPIO edge handler and again after 20 ms of quiet
let event = keys.sample(now_ms, [upper_down, middle_down, lower_down]);
if event.double_pressed(Key::One) {
    light_on = !light_on;
}
```

Supply logical pressed levels and a monotonic wrapping millisecond counter. Each button debounces independently. Two press edges separated by a release within 400 ms form a pair. An app can choose a different mapping. Hardware reset belongs to the loader.

[`ir::Command`](src/ir.rs) encodes a standard 8-bit NEC address and command into 67 alternating marks and spaces in microseconds. Gate a 38 kHz carrier during marks. Decode one complete demodulated frame with `Command::decode(&pulses)`. Repeat-only frames, extended addresses, hardware modulation, remote code databases and watch messaging are outside this codec. The tests round-trip every address and command combination. No optical range has been measured.

## Sensors

[Motion](src/motion.rs) uses a caller-supplied I²C bus on the always-on rail. Start with `Motion::start(&mut bus, Rate::Hz10)`, read `sample()` when ready, and call `power_down()` when finished. Startup first verifies the identity. It clears inherited FIFO and activity settings before selecting the sample rate. A configuration failure attempts a verified shutdown. Check the result of `power_down()` even after an application error. Dropping the handle alone keeps U7 active. Readings use native sensor axes until the mounting rotation is verified.

On a stationary board, call `Motion::self_test(&mut bus, delay_ms)?` before starting normal sampling. The callback must wait at least the specified number of milliseconds. Inspect all three results from `within_reference()`. The [bench clock](../nrf/README.md#accelerometer-self-test) shows each axis separately. The call replaces the prior configuration and requests power-down even on a failed conversion.

[Compass and barometer](src/sensors.rs) share the 100 kHz **switched sensor bus** with the light sensor. Use a fresh SENS power cycle. For LPS22HB reset, VDD must fall below 0.2 V for at least 10 ms. Allow 20 ms after the rail settles for the LIS2MDL to boot. Use an adapter with bounded transfers and a sleep callback in milliseconds. Release the bank and cycle its supply after an error so late data cannot masquerade as a new reading.

- `sensors::compass(&mut bus, sleep_ms)` returns one low-power XYZ sample. Use `.nanoteslas()` for nominal field units. Heading needs axis mapping and calibration with the final hardware.
- `sensors::pressure(&mut bus, sleep_ms)` returns one low-current sample. Use `.pascals()` and `.centi_celsius` for pressure and die temperature. Validate pressure against a reference and test the case vent.

Both devices return to idle or power-down after one conversion. The two calls budget at most 16 and 30 ms of sleep respectively, plus bus time. The trace tests check register ordering, stale data, signed values, timeouts and failure at every transaction. Verify startup, timing, idle current and signal levels on hardware.

[Ambient light](src/light.rs) also uses this bus. With the supply stable at 2.6–3.6 V, pass a [blocking I²C adapter](src/lib.rs) and a sleep function to `light::measure(&mut bus, Integration::Ms100, sleep_ms)`. The driver checks U12's identity, requests one exposure and returns raw clear, red, green, blue and IR counts. It requests shutdown on success and after conversion errors. A failed shutdown means the power state is uncertain.

All five channels use unity gain. Choose 50, 100, 200 or 400 ms and keep the watch LEDs dark during integration. The call borrows the bus while sleeping. If still busy, the driver allows another half interval before timeout. This margin is a test policy. Verify timing on silicon and calibrate through the finished cover before reporting lux. The board adapter controls the switched rail. See the [Vishay datasheet](https://www.vishay.com/docs/84968/veml3328.pdf) and [application note](https://www.vishay.com/docs/80010/designingveml3328.pdf).

## Integration boundaries

* [Pin assignments](../../studies/W1D/electrical/pins.csv) are provisional. `build.rs` reads the same table as the hardware study. `pins::KEY1.mask()` selects the port-local bit. `pins::LCD_SCLK.psel()` also encodes the port for peripheral selection. Edit the CSV when routing changes.
* [`qr::draw`](src/qr.rs) renders `w1d:` and the 32-byte enrollment seed in lowercase hexadecimal as a fixed [version 4-L QR](https://www.qrcode.com/en/about/version.html) with three pixels per module. On a physical retry, `qr::draw_alternate(screen, seed, attempt)` selects another mask for the same credential. Start retries at 1. Only the trusted loader should show a real credential. The caller must clear the screen and scrub RAM, including the stack, before launching any app. No secret storage or key generation occurs here.
* Sensors, audio, power, NFC, BLE and secure boot have separate electrical and firmware dependencies. No application needs to sequence the lights against display writes for electrical stability. That is a board requirement awaiting hardware tests.
