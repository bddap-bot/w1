//! One-shot pack voltage on the gated D2 divider.
//!
//! The converter, charger and application share STO. A sample describes
//! that node under the present load. Neither remaining capacity nor safe
//! update power can be inferred from one voltage reading.

/// Exclusive access to BAT_EN, BAT_SENSE and the ADC.
pub trait Input {
    /// Peripheral, calibration or timeout error.
    type Error;

    /// Drive BAT_EN high to sample, low to disconnect. Start with it low.
    fn enable(&mut self, high: bool);

    /// Wait at least this many microseconds for the divider to settle.
    fn wait_us(&mut self, micros: u16);

    /// Take a bounded single-ended sample on P0.28/AIN4, input buffer and
    /// pulls disconnected. Use 12 bits, a 0.6 V internal reference, gain 1
    /// and at least 40 µs of acquisition. Return the signed EasyDMA value.
    fn sample(&mut self) -> Result<i16, Self::Error>;
}

/// The voltage could not be estimated.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// The ADC did not deliver a complete sample.
    Adc(E),
    /// Zero, negative, clipped or outside the 12-bit conversion range.
    OutOfRange(i16),
}

/// Enable the divider, measure STO once and turn it off before returning.
///
/// Returns nominal millivolts with no correction for input loading, gain,
/// offset or resistor ratio error. Measure those on a battery simulator.
/// The 5 ms settling allowance needs checking on the populated board.
///
/// ```
/// use w1_bsp::battery::{self, Input};
///
/// fn voltage<M: Input>(meter: &mut M) -> Result<u16, battery::Error<M::Error>> {
///     battery::millivolts(meter)
/// }
/// ```
pub fn millivolts<M: Input>(meter: &mut M) -> Result<u16, Error<M::Error>> {
    meter.enable(true);
    meter.wait_us(5_000);
    let result = meter.sample();
    meter.enable(false);
    let code = result.map_err(Error::Adc)?;
    if !(1..4095).contains(&code) {
        return Err(Error::OutOfRange(code));
    }
    // 600 mV full scale at the ADC. R23 (30 kΩ) and R24 (2 kΩ) divide STO by 16.
    Ok(((code as u32 * 9600 + 2048) / 4096) as u16)
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Probe {
        code: Result<i16, ()>,
        enabled: bool,
        settled: bool,
        starts: usize,
    }

    impl Input for Probe {
        type Error = ();

        fn enable(&mut self, high: bool) {
            assert_ne!(self.enabled, high);
            self.enabled = high;
            self.settled = false;
            self.starts += usize::from(high);
        }

        fn wait_us(&mut self, micros: u16) {
            assert!(self.enabled && micros >= 5_000);
            self.settled = true;
        }

        fn sample(&mut self) -> Result<i16, Self::Error> {
            assert!(self.enabled && self.settled);
            self.code
        }
    }

    fn probe() -> Probe {
        Probe {
            code: Err(()),
            enabled: false,
            settled: false,
            starts: 0,
        }
    }

    #[test]
    fn divider_off_after_faults_and_retry() {
        let mut m = probe();
        assert_eq!(millivolts(&mut m), Err(Error::Adc(())));
        assert!(!m.enabled);
        for code in [i16::MIN, -1, 0, 4095, 4096, i16::MAX] {
            m.code = Ok(code);
            assert_eq!(millivolts(&mut m), Err(Error::OutOfRange(code)));
            assert!(!m.enabled);
        }
        for (code, mv) in [(1408, 3300), (1536, 3600), (1762, 4130), (1792, 4200)] {
            m.code = Ok(code);
            assert_eq!(millivolts(&mut m), Ok(mv));
            assert!(!m.enabled);
        }
        assert_eq!(m.starts, 11);
    }

    #[test]
    fn round_once_within_half_a_millivolt() {
        let mut m = probe();
        for code in 1..4095 {
            m.code = Ok(code);
            let mv = i32::from(millivolts(&mut m).unwrap());
            // One count represents exactly 75/32 mV at the pack.
            assert!((mv * 32 - i32::from(code) * 75).abs() <= 16);
            assert!(!m.enabled);
        }
    }
}
