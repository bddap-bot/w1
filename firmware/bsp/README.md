# w1-bsp

Board support for the W1 without processor registers. Drivers take small traits ([`I2c`](src/lib.rs), [`Panel`](src/display.rs), [`Output`](src/sound.rs)) that [w1-nrf](../nrf/README.md) and the host tests implement. No heap.

| Module | Part | Notes |
| --- | --- | --- |
| [pins](src/pins.rs) | | Generated from [pins.csv](../../hardware/pins.csv) |
| [display](src/display.rs) | LS013B7DH03 | 500 kHz, up to 26 lines per select and one select per COM period, so five periods per full frame. Apps draw in upright coordinates |
| [face](src/face.rs), [font](src/font.rs), [qr](src/qr.rs) | | Clock pages, text, and the enrollment code |
| [battery](src/battery.rs) | MAX17048, BQ25185 | Voltage, charge, charger state and the cutoff |
| [motion](src/motion.rs) | LIS2DW12 | Sampling, wake on movement, self-test |
| [sensors](src/sensors.rs) | LPS22HH, LIS2MDL | One-shot measurements, identities, and `park` to put every sensor to sleep |
| [light](src/light.rs) | VEML3328 | One exposure at a time |
| [sound](src/sound.rs) | PKMCS0909E4000-R1 | Patterns of 4 kHz beeps |
| [ir](src/ir.rs) | VSOP38338, VSMY14940 | NEC codes |
| [buttons](src/buttons.rs) | | Debouncing, presses and double presses |

All five bus parts are always powered. Single measurements leave their sensor asleep. Call `motion::stop` after `motion::run` or `motion::wake_on`. `sensors::park` resets and checks all four sensors, whatever ran before. The gauge looks after itself.

To change the watch face, edit [face.rs](src/face.rs), run `make virtual` from the repository root and open `dist/virtual.html`.

```sh
cargo test --release --locked -p w1-bsp
```
