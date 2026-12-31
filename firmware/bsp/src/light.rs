//! One-shot VEML3328 color and ambient light on D2's switched sensor bus.
//! Supply power and the appropriate I²C adapter separately. Keep the RGB
//! LED and other emitters dark during integration to measure ambient light.
//!
//! See [Vishay 84968](https://www.vishay.com/docs/84968/veml3328.pdf)
//! tables 1–3 and [Vishay 80010](https://www.vishay.com/docs/80010/designingveml3328.pdf)
//! on active force mode and reading the five channels.

use crate::I2c;

/// Seven-bit address of U12.
pub const ADDRESS: u8 = 0x10;
const CONFIG: u8 = 0;
const ID: u8 = 0x0c;
pub(crate) const EXPECTED_ID: u8 = 0x28;
const SHUTDOWN: u16 = 0x8001; // Both SD1 and SD0 must change together.
const FORCE: u16 = 1 << 3;
const TRIGGER: u16 = 1 << 2;

/// Integration time at unity analog and digital gain, full sensitivity.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Integration {
    /// 50 ms.
    Ms50 = 0,
    /// 100 ms.
    Ms100 = 1,
    /// 200 ms.
    Ms200 = 2,
    /// 400 ms.
    Ms400 = 3,
}

impl Integration {
    /// Nominal integration duration, excluding startup, I²C and any retry.
    pub const fn milliseconds(self) -> u16 {
        50 << self as u16
    }
}

/// Raw counts from one exposure. Absolute lux needs optical calibration.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Sample {
    /// Clear channel.
    pub clear: u16,
    /// Red channel.
    pub red: u16,
    /// Green channel.
    pub green: u16,
    /// Blue channel.
    pub blue: u16,
    /// Infrared channel.
    pub infrared: u16,
}

/// Failed measurement or uncertain power state.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// Underlying transfer error.
    Bus(E),
    /// Unexpected low byte of the device ID.
    Identity(u8),
    /// The trigger did not latch or the operating mode changed.
    Configuration,
    /// The sensor was still busy after the extra wait.
    Timeout,
    /// Shutdown failed. This takes priority over a preceding sample error.
    Shutdown(E),
}

fn word<B: I2c>(bus: &mut B, register: u8) -> Result<u16, Error<B::Error>> {
    let mut bytes = [0; 2];
    bus.write_read(ADDRESS, &[register], &mut bytes)
        .map_err(Error::Bus)?;
    Ok(u16::from_le_bytes(bytes))
}

pub(crate) fn device_id<B: I2c>(bus: &mut B) -> Result<u8, Error<B::Error>> {
    // Read both bytes, even though the high byte is reserved.
    Ok(word(bus, ID)? as u8)
}

fn configure<B: I2c>(bus: &mut B, mode: u16) -> Result<(), B::Error> {
    let [lo, hi] = mode.to_le_bytes();
    bus.write(ADDRESS, &[CONFIG, lo, hi])
}

/// Trigger a single exposure, read five stable words and request shutdown.
///
/// Call with a stable sensor supply and 10–400 kHz bus. The caller provides
/// a sleep in milliseconds. This borrows the bus across one integration
/// interval and, only if TRIG is still set, half an interval more. This is
/// a bounded software timeout, not a guaranteed sensor conversion limit.
/// Shutdown is attempted even on error once U12 has been identified.
///
/// ```
/// use w1_bsp::{I2c, light::{self, Integration}};
///
/// fn ambient<B: I2c>(bus: &mut B, sleep_ms: impl FnMut(u16))
///     -> Result<u16, light::Error<B::Error>> {
///     Ok(light::measure(bus, Integration::Ms100, sleep_ms)?.clear)
/// }
/// ```
pub fn measure<B: I2c>(
    bus: &mut B,
    integration: Integration,
    mut sleep_ms: impl FnMut(u16),
) -> Result<Sample, Error<B::Error>> {
    let id = device_id(bus)?;
    if id != EXPECTED_ID {
        return Err(Error::Identity(id));
    }
    // Stop any conversion inherited across an MCU reset before arming AF.
    configure(bus, SHUTDOWN).map_err(Error::Shutdown)?;
    let result = (|| {
        let mode = FORCE | ((integration as u16) << 4);
        configure(bus, mode).map_err(Error::Bus)?;
        configure(bus, mode | TRIGGER).map_err(Error::Bus)?;
        // Fail closed on a missed trigger instead of returning old data.
        if word(bus, CONFIG)? != mode | TRIGGER {
            return Err(Error::Configuration);
        }
        let ms = integration.milliseconds();
        for delay in [ms, ms / 2] {
            sleep_ms(delay);
            match word(bus, CONFIG)? {
                state if state == mode => {
                    return Ok(Sample {
                        clear: word(bus, 0x04)?,
                        red: word(bus, 0x05)?,
                        green: word(bus, 0x06)?,
                        blue: word(bus, 0x07)?,
                        infrared: word(bus, 0x08)?,
                    });
                }
                state if state == mode | TRIGGER => continue,
                _ => return Err(Error::Configuration),
            }
        }
        Err(Error::Timeout)
    })();
    configure(bus, SHUTDOWN).map_err(Error::Shutdown)?;
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Clone, Copy, Debug)]
    enum Step {
        Write([u8; 3]),
        Read(u8, [u8; 2]),
        FailRead(u8),
    }
    use Step::*;

    const PROBE: Step = Read(0x0c, [0x28, 0xa5]);
    const OFF: Step = Write([0, 1, 0x80]);
    struct Trace<'a>(&'a [Step]);

    impl I2c for Trace<'_> {
        type Error = ();

        fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), ()> {
            assert_eq!(address, 0x10);
            let (&step, rest) = self.0.split_first().ok_or(())?;
            self.0 = rest;
            match step {
                Write(expected) => assert_eq!(bytes, expected),
                _ => panic!("expected {step:?}"),
            }
            Ok(())
        }

        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), ()> {
            assert_eq!(address, 0x10);
            let (&step, rest) = self.0.split_first().unwrap();
            self.0 = rest;
            match step {
                Read(cmd, reply) => {
                    assert_eq!(bytes, [cmd]);
                    out.copy_from_slice(&reply);
                    Ok(())
                }
                FailRead(cmd) => {
                    assert_eq!(bytes, [cmd]);
                    Err(())
                }
                _ => panic!("expected {step:?}"),
            }
        }
    }

    #[test]
    fn each_integration_uses_one_trigger_and_five_little_endian_words() {
        for (it, mode, ms) in [
            (Integration::Ms50, 0x08, 50),
            (Integration::Ms100, 0x18, 100),
            (Integration::Ms200, 0x28, 200),
            (Integration::Ms400, 0x38, 400),
        ] {
            let mut bus = Trace(&[
                PROBE,
                OFF,
                Write([0, mode, 0]),
                Write([0, mode | 4, 0]),
                Read(0, [mode | 4, 0]),
                Read(0, [mode, 0]),
                Read(4, [0x01, 0x23]),
                Read(5, [0x80, 0xff]),
                Read(6, [0xff, 0xff]),
                Read(7, [0x77, 1]),
                Read(8, [0, 0]),
                OFF,
            ]);
            let mut wait = None;
            let sample = measure(&mut bus, it, |delay| assert_eq!(wait.replace(delay), None));
            assert_eq!(wait, Some(ms));
            assert_eq!(
                sample,
                Ok(Sample {
                    clear: 0x2301,
                    red: 0xff80,
                    green: 0xffff,
                    blue: 0x0177,
                    infrared: 0,
                })
            );
            assert!(bus.0.is_empty());
        }
    }

    #[test]
    fn timeout_never_reads_old_data_and_still_requests_shutdown() {
        let mut bus = Trace(&[
            PROBE,
            OFF,
            Write([0, 8, 0]),
            Write([0, 12, 0]),
            Read(0, [12, 0]),
            Read(0, [12, 0]),
            Read(0, [12, 0]),
            OFF,
        ]);
        let mut waits = [50, 25].into_iter();
        let result = measure(&mut bus, Integration::Ms50, |ms| {
            assert_eq!(waits.next(), Some(ms));
        });
        assert_eq!(result, Err(Error::Timeout));
        assert!(bus.0.is_empty() && waits.next().is_none());
    }

    #[test]
    fn wrong_identity_missed_trigger_and_partial_sample() {
        let read = |bus: &mut Trace<'_>| measure(bus, Integration::Ms50, |_| {});
        let mut bus = Trace(&[Read(0x0c, [0x27, 0x28])]);
        assert_eq!(read(&mut bus), Err(Error::Identity(0x27)));
        let mut bus = Trace(&[
            PROBE,
            OFF,
            Write([0, 8, 0]),
            Write([0, 12, 0]),
            Read(0, [8, 0]),
            OFF,
        ]);
        assert_eq!(read(&mut bus), Err(Error::Configuration));
        assert!(bus.0.is_empty());

        let script = [
            PROBE,
            OFF,
            Write([0, 8, 0]),
            Write([0, 12, 0]),
            Read(0, [12, 0]),
            Read(0, [8, 0]),
            Read(4, [0, 0]),
            FailRead(5),
            OFF,
        ];
        let mut bus = Trace(&script);
        assert_eq!(read(&mut bus), Err(Error::Bus(())));
        assert!(bus.0.is_empty());
        let mut bus = Trace(&script[..script.len() - 1]);
        assert_eq!(read(&mut bus), Err(Error::Shutdown(())));
    }
}
