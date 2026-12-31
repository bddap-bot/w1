//! LIS3DH on the D2 always-powered motion bus (TWIM0). The other I²C sensors
//! use a switched supply and a separate bus. Use the sensor's native axes
//! until placement and orientation are confirmed on a physical board.
//!
//! See the [ST datasheet](https://www.st.com/resource/en/datasheet/lis3dh.pdf)
//! §§6.1, 8.5, 8.8–8.16 and [AN3308](https://www.st.com/resource/en/application_note/cd00290365-lis3dh-mems-digital-output-motion-sensor-ultralowpower-highperformance-3axis-nano-accelerometer-stmicroelectronics.pdf#page=9)
//! tables 3–4 and §§3.4, 9.3.1, 10 for operating modes, FIFO and activity.

pub use crate::I2c;

/// Seven-bit address for U7 with CS and SA0 strapped high.
pub const ADDRESS: u8 = 0x19;
const WHO_AM_I: u8 = 0x0f;
const FIFO_CTRL: u8 = 0x2e;
const ACT_THS: u8 = 0x3e;
const TEMP_CFG: u8 = 0x1f;
const CTRL1: u8 = 0x20;
const CTRL3: u8 = 0x22;
const CTRL4: u8 = 0x23;
const STATUS: u8 = 0x27;
const OUT_X_L: u8 = 0x28;
const BURST: u8 = 0x80;

/// Low-power sample rate.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Rate {
    /// One sample per second.
    Hz1,
    /// Ten samples per second.
    Hz10,
    /// Twenty-five samples per second.
    Hz25,
}

/// Acceleration in thousandths of standard gravity, including gravity.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Sample {
    /// X, Y and Z in sensor coordinates. Each count represents 16 mg.
    pub xyz_mg: [i16; 3],
    /// One or more unread samples were overwritten before the status read.
    pub overrun: bool,
}

/// Communication and configuration errors.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// Underlying transport error.
    Bus(E),
    /// Unexpected WHO_AM_I value.
    Identity(u8),
    /// The sensor did not retain the requested operating mode.
    Configuration,
    /// A conversion never arrived within the bounded poll window.
    Timeout,
    /// Data-ready stayed high or a sample was overwritten during acquisition.
    Stale,
}

/// Electrostatic response of U7 in normal mode at ±2 g.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct SelfTest {
    /// Absolute differences between the two five-sample sums in native XYZ
    /// order. Divide by five for the change in mean output in 10-bit counts.
    pub delta_fifths: [u16; 3],
}

impl SelfTest {
    /// Per-axis screening against ST table 4 (17 through 360 counts inclusive).
    /// The reference conditions are 2.5 V and 25 °C. Qualify D2 separately.
    pub fn within_reference(self) -> [bool; 3] {
        self.delta_fifths.map(|d| (5 * 17..=5 * 360).contains(&d))
    }
}

/// An active ±2 g, eight-bit sensor. Sampling continues on the always-on
/// rail after dropping this handle. Call [Motion::power_down] to stop it.
#[must_use = "call power_down when finished to stop sampling on the always-on rail"]
pub struct Motion<'a, B> {
    bus: &'a mut B,
}

impl<'a, B: I2c> Motion<'a, B> {
    /// Probe U7, discard a stale reading and start sampling without interrupts.
    /// Allow at least 5 ms after the sensor rail stabilizes before calling.
    /// A failed configuration requests power-down after a valid identity.
    /// A bus fault or reset can still leave the sensor running.
    pub fn start(bus: &'a mut B, rate: Rate) -> Result<Self, Error<B::Error>> {
        Self::identify(bus)?;
        if let Err(e) = Self::configure(bus, rate) {
            // A failed write may still have reached U7. Once the identity
            // is known, request a complete verified shutdown on any error.
            Self::idle(bus)?;
            return Err(e);
        }
        Ok(Self { bus })
    }

    fn identify(bus: &mut B) -> Result<(), Error<B::Error>> {
        let mut id = [0];
        bus.write_read(ADDRESS, &[WHO_AM_I], &mut id)
            .map_err(Error::Bus)?;
        if id[0] != 0x33 {
            return Err(Error::Identity(id[0]));
        }
        Ok(())
    }

    fn configure(bus: &mut B, rate: Rate) -> Result<(), Error<B::Error>> {
        Self::prepare(bus)?;
        let ctrl = match rate {
            Rate::Hz1 => 0x1f,
            Rate::Hz10 => 0x2f,
            Rate::Hz25 => 0x3f,
        };
        bus.write(ADDRESS, &[CTRL1, ctrl]).map_err(Error::Bus)?;
        Self::verify(bus, ctrl, 0x80)
    }

    fn prepare(bus: &mut B) -> Result<(), Error<B::Error>> {
        // The sensor survives CPU resets. Select FIFO bypass before
        // clearing FIFO_EN, then disable the automatic 10 Hz mode.
        for reg in [FIFO_CTRL, ACT_THS] {
            bus.write(ADDRESS, &[reg, 0]).map_err(Error::Bus)?;
            let mut mode = [0xff];
            bus.write_read(ADDRESS, &[reg], &mut mode)
                .map_err(Error::Bus)?;
            if mode != [0] {
                return Err(Error::Configuration);
            }
        }
        Self::idle(bus)?;
        bus.write_read(ADDRESS, &[BURST | OUT_X_L], &mut [0; 6])
            .map_err(Error::Bus)?;
        Ok(())
    }

    fn idle(bus: &mut B) -> Result<(), Error<B::Error>> {
        // Disable ADC, sampling, both IRQ routes, high resolution and
        // self-test. Clear filters and FIFO enable and retain only BDU.
        Self::standby(bus, 7, 0x80)
    }

    fn standby(bus: &mut B, axes: u8, bdu: u8) -> Result<(), Error<B::Error>> {
        bus.write(ADDRESS, &[BURST | TEMP_CFG, 0, axes, 0, 0, bdu, 0, 0])
            .map_err(Error::Bus)?;
        Self::verify(bus, axes, bdu)
    }

    fn verify(bus: &mut B, ctrl: u8, ctrl4: u8) -> Result<(), Error<B::Error>> {
        // Reading through REFERENCE also resets the filter state.
        let mut config = [0; 8];
        bus.write_read(ADDRESS, &[BURST | TEMP_CFG], &mut config)
            .map_err(Error::Bus)?;
        if config[..7] != [0, ctrl, 0, 0, ctrl4, 0, 0] {
            return Err(Error::Configuration);
        }
        Ok(())
    }

    /// Run the LIS3DH self-test (AN3308 §12, figure 35) on a stationary
    /// board. Call at least 5 ms after power-up. The callback must wait at
    /// least the requested milliseconds. Use a bus with bounded transfers.
    /// Check [SelfTest::within_reference] even on a successful acquisition.
    ///
    /// After identifying U7, always request and verify power-down with
    /// self-test off. Persistent bus errors can leave U7 active.
    pub fn self_test(
        bus: &mut B,
        mut delay_ms: impl FnMut(u16),
    ) -> Result<SelfTest, Error<B::Error>> {
        Self::identify(bus)?;
        let result = (|| {
            Self::prepare(bus)?;
            bus.write(ADDRESS, &[CTRL1, 0x47]).map_err(Error::Bus)?;
            Self::verify(bus, 0x47, 0x80)?;
            let baseline = Self::sums(bus, &mut delay_ms)?;
            bus.write(ADDRESS, &[CTRL4, 0x82]).map_err(Error::Bus)?;
            Self::verify(bus, 0x47, 0x82)?;
            let active = Self::sums(bus, &mut delay_ms)?;
            Self::verify(bus, 0x47, 0x82)?;
            Ok(SelfTest {
                delta_fifths: core::array::from_fn(|i| baseline[i].abs_diff(active[i])),
            })
        })();
        Self::shutdown(bus, 0, 0)?;
        result
    }

    fn sums(bus: &mut B, delay_ms: &mut impl FnMut(u16)) -> Result<[i16; 3], Error<B::Error>> {
        let mut sums = [0i16; 3];
        delay_ms(90);
        for sample in 0..=5 {
            // At 50 Hz the next conversion normally takes at most 20 ms.
            let mut status = [0];
            for _ in 0..25 {
                bus.write_read(ADDRESS, &[STATUS], &mut status)
                    .map_err(Error::Bus)?;
                if status[0] & 0x08 != 0 {
                    break;
                }
                delay_ms(2);
            }
            if status[0] & 0x08 == 0 {
                return Err(Error::Timeout);
            }
            // The discarded sample may have overrun during settling.
            if sample != 0 && status[0] & 0x80 != 0 {
                return Err(Error::Stale);
            }
            let mut raw = [0; 6];
            bus.write_read(ADDRESS, &[BURST | OUT_X_L], &mut raw)
                .map_err(Error::Bus)?;
            bus.write_read(ADDRESS, &[STATUS], &mut status)
                .map_err(Error::Bus)?;
            if status[0] & 0x08 != 0 {
                return Err(Error::Stale);
            }
            if sample != 0 {
                for (sum, pair) in sums.iter_mut().zip(raw.chunks_exact(2)) {
                    *sum += i16::from_le_bytes([pair[0], pair[1]]) >> 6;
                }
            }
        }
        Ok(sums)
    }

    /// Route data-ready to the active-high MOTION_INT pin. This can wake
    /// the CPU at every sample even when the watch is stationary.
    pub fn data_ready_irq(&mut self, enabled: bool) -> Result<(), Error<B::Error>> {
        self.bus
            .write(ADDRESS, &[CTRL3, if enabled { 0x10 } else { 0 }])
            .map_err(Error::Bus)
    }

    /// Fetch a new XYZ reading if available. Drain both bytes per axis for
    /// block data update. The signed high byte holds the left-aligned result.
    pub fn sample(&mut self) -> Result<Option<Sample>, Error<B::Error>> {
        let mut status = [0];
        self.bus
            .write_read(ADDRESS, &[STATUS], &mut status)
            .map_err(Error::Bus)?;
        if status[0] & 0x08 == 0 {
            return Ok(None);
        }
        let mut raw = [0; 6];
        self.bus
            .write_read(ADDRESS, &[BURST | OUT_X_L], &mut raw)
            .map_err(Error::Bus)?;
        Ok(Some(Sample {
            xyz_mg: [raw[1], raw[3], raw[5]].map(|b| i16::from(b as i8) * 16),
            overrun: status[0] & 0x80 != 0,
        }))
    }

    /// Stop sampling and remove the interrupt source while keeping I²C alive.
    /// Verify the standby configuration. Retry once on failure and report
    /// the original fault even when the second attempt succeeds.
    pub fn power_down(self) -> Result<(), Error<B::Error>> {
        Self::shutdown(self.bus, 7, 0x80)
    }

    fn shutdown(bus: &mut B, axes: u8, bdu: u8) -> Result<(), Error<B::Error>> {
        if let Err(e) = Self::standby(bus, axes, bdu) {
            Self::standby(bus, axes, bdu)?;
            return Err(e);
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Trace<'a>(&'a [(&'a [u8], &'a [u8])]);

    impl I2c for Trace<'_> {
        type Error = ();

        fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), ()> {
            self.write_read(address, bytes, &mut [])
        }

        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), ()> {
            let (&(expected, reply), remaining) = self.0.split_first().ok_or(())?;
            assert_eq!(address, 0x19);
            assert_eq!(bytes, expected);
            out.copy_from_slice(reply);
            self.0 = remaining;
            Ok(())
        }
    }

    #[test]
    fn compare_means_without_rounding() {
        for (delta_fifths, expected) in [
            ([84, 85, 86], [false, true, true]),
            ([1799, 1800, 1801], [true, true, false]),
            ([0, 500, 5115], [false, true, false]),
        ] {
            assert_eq!(SelfTest { delta_fifths }.within_reference(), expected);
        }
    }

    #[test]
    fn self_test_rejects_a_wrong_identity_and_limits_polling() {
        let mut wrong = Trace(&[(&[0x0f], &[0x32])]);
        assert_eq!(
            Motion::self_test(&mut wrong, |_| unreachable!()),
            Err(Error::Identity(0x32))
        );
        let poll: (&[u8], &[u8]) = (&[0x27], &[0]);
        let polls = [poll; 25];
        let mut bus = Trace(&polls);
        let mut elapsed = 0u16;
        let result = Motion::sums(&mut bus, &mut |ms| elapsed += ms);
        assert_eq!(result, Err(Error::Timeout));
        assert_eq!(elapsed, 140);
        assert!(bus.0.is_empty());
    }

    #[test]
    fn warm_start_status_burst_sign_and_shutdown() {
        for (rate, ctrl) in [(Rate::Hz1, 0x1f), (Rate::Hz10, 0x2f), (Rate::Hz25, 0x3f)] {
            let enable = [0x20, ctrl];
            let readback = [0, ctrl, 0, 0, 0x80, 0, 0, 0xab];
            let mut bus = Trace(&[
                (&[0x0f], &[0x33]),
                (&[0x2e, 0], &[]),
                (&[0x2e], &[0]),
                (&[0x3e, 0], &[]),
                (&[0x3e], &[0]),
                (&[0x9f, 0, 7, 0, 0, 0x80, 0, 0], &[]),
                (&[0x9f], &[0, 7, 0, 0, 0x80, 0, 0, 0x33]),
                (&[0xa8], &[0xaa; 6]),
                (&enable, &[]),
                (&[0x9f], &readback),
                (&[0x22, 0x10], &[]),
                (&[0x27], &[0x07]),
                (&[0x27], &[0x88]),
                (&[0xa8], &[0x44, 0x80, 0x55, 0xff, 0x66, 0x7f]),
                (&[0x27], &[0x08]),
                (&[0xa8], &[1, 0, 2, 62, 3, 0xc2]),
                (&[0x9f, 0, 7, 0, 0, 0x80, 0, 0], &[]),
                (&[0x9f], &[0, 7, 0, 0, 0x80, 0, 0, 0]),
            ]);
            let mut sensor = Motion::start(&mut bus, rate).unwrap();
            sensor.data_ready_irq(true).unwrap();
            assert_eq!(sensor.sample(), Ok(None));
            assert_eq!(
                sensor.sample(),
                Ok(Some(Sample {
                    xyz_mg: [-2048, -16, 2032],
                    overrun: true
                }))
            );
            assert_eq!(
                sensor.sample(),
                Ok(Some(Sample {
                    xyz_mg: [0, 992, -992],
                    overrun: false
                }))
            );
            sensor.power_down().unwrap();
            assert!(bus.0.is_empty());
        }
    }

    #[test]
    fn probe_before_writing_and_reject_bad_readback() {
        let mut bus = Trace(&[(&[0x0f], &[0x32])]);
        assert!(matches!(
            Motion::start(&mut bus, Rate::Hz1),
            Err(Error::Identity(0x32))
        ));
        assert!(matches!(
            Motion::start(&mut bus, Rate::Hz1),
            Err(Error::Bus(()))
        ));
        let mut bus = Trace(&[
            (&[0x0f], &[0x33]),
            (&[0x2e, 0], &[]),
            (&[0x2e], &[0]),
            (&[0x3e, 0], &[]),
            (&[0x3e], &[0]),
            (&[0x9f, 0, 7, 0, 0, 0x80, 0, 0], &[]),
            (&[0x9f], &[0, 7, 0, 0, 0x80, 0, 0, 0x33]),
            (&[0xa8], &[0; 6]),
            (&[0x20, 0x1f], &[]),
            (&[0x9f], &[0, 0x1f, 0, 0, 0, 0, 0, 0]),
            (&[0x9f, 0, 7, 0, 0, 0x80, 0, 0], &[]),
            (&[0x9f], &[0, 7, 0, 0, 0x80, 0, 0, 0]),
        ]);
        assert!(matches!(
            Motion::start(&mut bus, Rate::Hz1),
            Err(Error::Configuration)
        ));
        assert!(bus.0.is_empty());
    }
}
