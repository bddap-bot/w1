//! LIS2DW12 accelerometer. Its interrupt pin drives MOTION_INT, active high.
//!
//! Register use follows the [ST data sheet](https://www.st.com/resource/en/datasheet/lis2dw12.pdf)
//! and [AN5038](https://www.st.com/resource/en/application_note/an5038-lis2dw12-alwayson-3axis-accelerometer-stmicroelectronics.pdf).

use crate::{
    sensors::{Chip, Error, MOTION},
    I2c,
};

const CTRL1: u8 = 0x20;
const CTRL3: u8 = 0x22;
const CTRL4: u8 = 0x23;
const CTRL6: u8 = 0x25;
const STATUS: u8 = 0x27;
const OUT: u8 = 0x28;
const WAKE_UP_SRC: u8 = 0x38;
/// ±4 g.
const SCALE: u8 = 1 << 4;
/// A wake threshold step is 1/64 of full scale.
const STEP_UG: u32 = 62_500;

/// Sample rate in low-power mode.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Rate {
    /// 12.5 samples per second.
    Hz12 = 0x20,
    /// 25 samples per second.
    Hz25 = 0x30,
    /// 50 samples per second.
    Hz50 = 0x40,
}

/// Counts are left-justified: 0.488 mg in bit 2 at ±4 g.
fn milli_g(raw: i32, samples: i32) -> i32 {
    raw * 122 / (1000 * samples)
}

fn start<B: I2c>(chip: &mut Chip<B>, mode: u8) -> Result<(), Error<B::Error>> {
    chip.identify()?;
    chip.reset()?;
    chip.configure(0x21, 0x0c)?; // BDU, address increment.
    chip.configure(CTRL6, SCALE)?;
    chip.configure(CTRL1, mode)
}

/// Sample at a fixed rate until [`stop`]. Read with [`sample`].
pub fn run<B: I2c>(bus: &mut B, rate: Rate) -> Result<(), Error<B::Error>> {
    start(&mut Chip::new(bus, &MOTION), rate as u8)
}

/// After [`run`], hold MOTION_INT high while a reading waits.
pub fn announce_data<B: I2c>(bus: &mut B) -> Result<(), Error<B::Error>> {
    Chip::new(bus, &MOTION).configure(CTRL4, 1)
}

/// Return to power-down.
pub fn stop<B: I2c>(bus: &mut B) -> Result<(), Error<B::Error>> {
    Chip::new(bus, &MOTION).reset()
}

fn raw<B: I2c>(chip: &mut Chip<B>) -> Result<Option<[i16; 3]>, Error<B::Error>> {
    if chip.read(STATUS)? & 1 == 0 {
        return Ok(None);
    }
    chip.axes(OUT).map(Some)
}

/// A new reading in thousandths of standard gravity along the sensor's own
/// axes, or `None` if none has arrived since the last call.
pub fn sample<B: I2c>(bus: &mut B) -> Result<Option<[i16; 3]>, Error<B::Error>> {
    let raw = raw(&mut Chip::new(bus, &MOTION))?;
    Ok(raw.map(|r| r.map(|v| milli_g(i32::from(v), 1) as i16)))
}

/// Raise MOTION_INT, and hold it until [`woke`], once the acceleration on
/// any axis changes by about `mg` (62 to 3937). Samples at 12.5 Hz.
pub fn wake_on<B: I2c>(
    bus: &mut B,
    mg: u16,
    mut sleep_ms: impl FnMut(u16),
) -> Result<(), Error<B::Error>> {
    let chip = &mut Chip::new(bus, &MOTION);
    let steps = (u32::from(mg) * 1000 / STEP_UG).clamp(1, 63) as u8;
    start(chip, Rate::Hz12 as u8)?;
    chip.configure(0x34, steps)?;
    chip.configure(CTRL3, 1 << 4)?; // Latch the interrupt.
    chip.configure(0x3f, 1 << 5)?; // INTERRUPTS_ENABLE
    // The high-pass filter starts from zero and reports gravity as a change.
    sleep_ms(500);
    chip.read(WAKE_UP_SRC)?;
    chip.configure(CTRL4, 1 << 5) // Route wake-up to INT1.
}

/// Whether [`wake_on`] fired since the last call. Releases MOTION_INT.
pub fn woke<B: I2c>(bus: &mut B) -> Result<bool, Error<B::Error>> {
    Ok(Chip::new(bus, &MOTION).read(WAKE_UP_SRC)? & 1 << 3 != 0)
}

/// Change in mg on each axis while the sensor pushes its own proof mass.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct SelfTest(pub [u16; 3]);

impl SelfTest {
    /// Every axis within the 70 to 1500 mg of data sheet table 3.
    pub fn passed(self) -> bool {
        self.0.iter().all(|mg| (70..=1500).contains(mg))
    }
}

/// Run ST's self-test, AN5038 figure 19, on a watch that is lying still.
/// Takes about half a second and leaves the sensor in power-down.
pub fn self_test<B: I2c>(
    bus: &mut B,
    mut sleep_ms: impl FnMut(u16),
) -> Result<SelfTest, Error<B::Error>> {
    let mut chip = Chip::new(bus, &MOTION);
    let result = (|| {
        start(&mut chip, 0x44)?; // 50 Hz, high-performance mode.
        let still = sum(&mut chip, &mut sleep_ms)?;
        chip.configure(CTRL3, 1 << 6)?; // Positive self-test.
        let pushed = sum(&mut chip, &mut sleep_ms)?;
        Ok(SelfTest(core::array::from_fn(|i| {
            milli_g(pushed[i] - still[i], 5).unsigned_abs() as u16
        })))
    })();
    if !matches!(result, Err(Error::Identity(_))) {
        chip.reset()?;
    }
    result
}

/// Settle, drop one reading and add up the next five.
fn sum<B: I2c>(
    chip: &mut Chip<B>,
    sleep_ms: &mut impl FnMut(u16),
) -> Result<[i32; 3], Error<B::Error>> {
    let mut total = [0; 3];
    sleep_ms(100);
    chip.axes(OUT)?;
    for _ in 0..5 {
        let mut waits = 0;
        let sample = loop {
            if let Some(sample) = raw(chip)? {
                break sample;
            }
            if waits == 25 {
                return Err(Error::Timeout);
            }
            waits += 1;
            sleep_ms(2);
        };
        for (sum, value) in total.iter_mut().zip(sample) {
            *sum += i32::from(value);
        }
    }
    Ok(total)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::sensors::tests::Fake;

    fn fake() -> Fake {
        Fake::new(0x19, 0x0f, 0x44, (0x21, 1 << 6))
    }

    fn put(bus: &mut Fake, axes: [i16; 3]) {
        for (i, v) in axes.into_iter().enumerate() {
            bus.regs[0x28 + 2 * i..0x2a + 2 * i].copy_from_slice(&v.to_le_bytes());
        }
        bus.regs[0x27] |= 1;
    }

    #[test]
    fn samples_scale_to_milli_g_once_each() {
        let mut bus = fake();
        run(&mut bus, Rate::Hz25).unwrap();
        assert_eq!(bus.writes, [(0x21, 0x40), (0x21, 0x0c), (0x25, 0x10), (0x20, 0x30)]);
        assert_eq!(sample(&mut bus), Ok(None));
        put(&mut bus, [8192, -8192, i16::MIN]);
        assert_eq!(sample(&mut bus), Ok(Some([999, -999, -3997])));
        assert_eq!(bus.regs[0x28], 0);
        stop(&mut bus).unwrap();
        assert_eq!(bus.writes.last(), Some(&(0x21, 0x40)));
    }

    #[test]
    fn wake_latches_after_the_filter_settles() {
        for (mg, steps) in [(0, 1), (125, 2), (4000, 63)] {
            let mut bus = fake();
            let mut slept = 0;
            wake_on(&mut bus, mg, |ms| slept += ms).unwrap();
            assert!(slept >= 160, "two samples at 12.5 Hz");
            assert_eq!(
                bus.writes[4..],
                [(0x34, steps), (0x22, 0x10), (0x3f, 0x20), (0x23, 0x20)]
            );
            assert_eq!(woke(&mut bus), Ok(false));
            bus.regs[0x38] = 0x0c;
            assert_eq!(woke(&mut bus), Ok(true));
        }
    }

    #[test]
    fn self_test_compares_means_and_always_powers_down() {
        for (push, mg, passed) in [(4592, 560, true), (570, 69, false), (12400, 1512, false)] {
            let mut bus = fake();
            bus.every_read = Some(|bus| {
                let pushed = bus.regs[0x22] & 0x40 != 0;
                let x = if pushed { bus.extra } else { 0 };
                put(bus, [x - 600, 600 - x, x + 8192]);
            });
            bus.extra = push;
            let result = self_test(&mut bus, |_| {}).unwrap();
            assert_eq!(result, SelfTest([mg; 3]));
            assert_eq!(result.passed(), passed);
            assert_eq!(
                bus.writes,
                [(0x21, 0x40), (0x21, 0x0c), (0x25, 0x10), (0x20, 0x44), (0x22, 0x40), (0x21, 0x40)]
            );
        }
        let mut silent = fake();
        let mut slept = 0;
        assert_eq!(self_test(&mut silent, |ms| slept += ms), Err(Error::Timeout));
        assert_eq!(slept, 150);
        assert_eq!(silent.writes.last(), Some(&(0x21, 0x40)));
        let mut other = Fake::new(0x19, 0x0f, 0x33, (0x21, 1 << 6));
        assert_eq!(self_test(&mut other, |_| {}), Err(Error::Identity(0x33)));
        assert!(other.writes.is_empty());
    }
}
