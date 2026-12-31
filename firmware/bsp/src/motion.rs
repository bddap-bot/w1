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
        let mut id = [0];
        bus.write_read(ADDRESS, &[WHO_AM_I], &mut id)
            .map_err(Error::Bus)?;
        if id[0] != 0x33 {
            return Err(Error::Identity(id[0]));
        }

        if let Err(e) = Self::configure(bus, rate) {
            // A failed write may still have reached U7. Once the identity
            // is known, request a complete verified shutdown on any error.
            Self::idle(bus)?;
            return Err(e);
        }
        Ok(Self { bus })
    }

    fn configure(bus: &mut B, rate: Rate) -> Result<(), Error<B::Error>> {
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
        let ctrl = match rate {
            Rate::Hz1 => 0x1f,
            Rate::Hz10 => 0x2f,
            Rate::Hz25 => 0x3f,
        };
        bus.write(ADDRESS, &[CTRL1, ctrl]).map_err(Error::Bus)?;
        Self::verify(bus, ctrl)
    }

    fn idle(bus: &mut B) -> Result<(), Error<B::Error>> {
        // Disable ADC, sampling, both IRQ routes, high resolution and
        // self-test. Clear filters and FIFO enable and retain only BDU.
        bus.write(ADDRESS, &[BURST | TEMP_CFG, 0, 7, 0, 0, 0x80, 0, 0])
            .map_err(Error::Bus)?;
        Self::verify(bus, 7)
    }

    fn verify(bus: &mut B, ctrl: u8) -> Result<(), Error<B::Error>> {
        // Reading through REFERENCE also resets the filter state.
        let mut config = [0; 8];
        bus.write_read(ADDRESS, &[BURST | TEMP_CFG], &mut config)
            .map_err(Error::Bus)?;
        if config[..7] != [0, ctrl, 0, 0, 0x80, 0, 0] {
            return Err(Error::Configuration);
        }
        Ok(())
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
        if let Err(e) = Self::idle(self.bus) {
            Self::idle(self.bus)?;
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
