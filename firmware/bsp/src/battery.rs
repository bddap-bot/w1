//! Pack voltage and charge from the MAX17048, and the charger's status pins.
//!
//! [MAX17048 rev 7](https://www.analog.com/media/en/technical-documentation/data-sheets/max17048-max17049.pdf)
//! register summary: big-endian words, VCELL in 78.125 µV and SOC in 1/256 %.
//! The gauge enters its 3 µA hibernate mode by itself, and putting it to
//! sleep would lose track of the charge, so nothing here changes its mode.

use crate::I2c;

/// Seven-bit address of the gauge.
pub const ADDRESS: u8 = 0x36;
const VCELL: u8 = 0x02;
const SOC: u8 = 0x04;

/// On battery below this pack voltage the watch shuts itself down.
pub const CUTOFF_MV: u16 = 3_200;

// The charger stops at 4.1 V. The gauge's model counts up to 4.2 V, so a full
// pack reads about 90%. Estimated from a typical discharge curve.
const FULL_PERCENT: u32 = 90;

/// One reading of the pack.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Battery {
    /// Terminal voltage under the present load.
    pub millivolts: u16,
    /// State of charge, 0 to 100 when the charger finishes.
    pub percent: u8,
}

fn word<B: I2c>(bus: &mut B, register: u8) -> Result<u16, B::Error> {
    let mut bytes = [0; 2];
    bus.write_read(ADDRESS, &[register], &mut bytes)?;
    Ok(u16::from_be_bytes(bytes))
}

/// Read voltage and charge. The gauge refreshes them every 250 ms, or every
/// 45 s while it hibernates.
pub fn read<B: I2c>(bus: &mut B) -> Result<Battery, B::Error> {
    let cell = u32::from(word(bus, VCELL)?);
    let charge = u32::from(word(bus, SOC)?);
    Ok(Battery {
        // 78.125 µV per count is exactly 5/64 mV.
        millivolts: ((cell * 5 + 32) / 64) as u16,
        percent: ((charge * 100 / FULL_PERCENT + 128) / 256).min(100) as u8,
    })
}

/// What the BQ25185 reports ([SLUSF65](https://www.ti.com/lit/ds/symlink/bq25185.pdf) table 6-2).
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Charger {
    /// No USB power.
    Unplugged,
    /// USB power present, charging finished or held off by temperature.
    Idle,
    /// Charging.
    Charging,
    /// The charger reports a fault.
    Fault,
}

impl Charger {
    /// Decode pin levels, true for high. USB_N is low with USB power present.
    pub const fn from_pins(usb_n: bool, stat1: bool, stat2: bool) -> Self {
        match (usb_n, stat1, stat2) {
            (true, _, _) => Self::Unplugged,
            (false, true, true) => Self::Idle,
            (false, true, false) => Self::Charging,
            (false, false, _) => Self::Fault,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Gauge(u16, u16);

    impl I2c for Gauge {
        type Error = ();
        fn write(&mut self, _: u8, _: &[u8]) -> Result<(), ()> {
            panic!("reading must not change the gauge");
        }
        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), ()> {
            assert_eq!(address, 0x36);
            let value = match bytes {
                [0x02] => self.0,
                [0x04] => self.1,
                _ => return Err(()),
            };
            out.copy_from_slice(&value.to_be_bytes());
            Ok(())
        }
    }

    #[test]
    fn voltage_and_charge_scale_and_round() {
        for (cell, soc, millivolts, percent) in [
            (0xd200, 0x6400, 4200, 100), // 53760 × 78.125 µV
            (0xcd00, 0x5a00, 4100, 100),
            (0xa000, 0x2d73, 3200, 50),
            (0xa007, 0x2d74, 3201, 51),
            (0, 0, 0, 0),
            (0xffff, 0xffff, 5120, 100),
        ] {
            let b = read(&mut Gauge(cell, soc)).unwrap();
            assert_eq!(b, Battery { millivolts, percent });
        }
    }

    #[test]
    fn charging_needs_usb_and_only_the_second_status_low() {
        use Charger::*;
        for (pins, state) in [
            ((true, true, true), Unplugged),
            ((true, true, false), Unplugged),
            ((false, true, true), Idle),
            ((false, true, false), Charging),
            ((false, false, true), Fault),
            ((false, false, false), Fault),
        ] {
            assert_eq!(Charger::from_pins(pins.0, pins.1, pins.2), state);
        }
    }
}
