//! Bounded, single-conversion reads of the two switched MEMS sensors.
//!
//! Use the same 100 kHz bus as [the color sensor](crate::light). Start with
//! a fresh SENS power cycle, wait for the rail to settle and allow 20 ms for
//! boot. The adapter owns rail sequencing, bus timeouts and sleep in ms.
//! The bus stays borrowed during the sleeps. After any error release the
//! bank and cycle its supply before retrying. A late result can remain unread.
//!
//! See [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf)
//! tables 4, 11 and 25, and [AN5069](https://www.st.com/resource/en/application_note/an5069-lis2mdl-ultralowpower-highperformance-3d-magnetometer-stmicroelectronics.pdf)
//! §§3–6. For U11 see [LPS22HB](https://www.st.com/resource/en/datasheet/lps22hb.pdf)
//! §§9.5–9.6, 9.14–9.22 and [AN4833](https://www.st.com/resource/en/application_note/an4833-measuring-pressure-data-from-sts-lps22hb-digital-pressure-sensor-stmicroelectronics.pdf)
//! §§1 and 5.

use crate::I2c;

/// U10 LIS2MDL seven-bit address.
pub const COMPASS: u8 = 0x1e;
/// U11 LPS22HB seven-bit address with SA0 low.
pub const PRESSURE: u8 = 0x5c;

const MAG_REG: u8 = 0x4f;
const MAG_ID: u8 = 0x40;
const BARO_REG: u8 = 0x0f;
const BARO_ID: u8 = 0xb1;

/// Expected identity bytes in board order U10, U11, U12.
pub const EXPECTED_IDS: [u8; 3] = [MAG_ID, BARO_ID, crate::light::EXPECTED_ID];

/// Read the compass, pressure and light IDs in board order, without
/// changing configuration or triggering a measurement. Use a freshly
/// powered, settled bank. Keep mismatches for display. A failed read
/// yields `None` at that position, never a value from an earlier scan.
/// A stalled bus can prevent subsequent probes too. Drop the session
/// after this diagnostic and power cycle before doing other work.
pub fn read_ids<B: I2c>(bus: &mut B) -> [Option<u8>; 3] {
    let mag = Chip {
        bus: &mut *bus,
        address: COMPASS,
    }
    .read(MAG_REG);
    let baro = Chip {
        bus: &mut *bus,
        address: PRESSURE,
    }
    .read(BARO_REG);
    [mag.ok(), baro.ok(), crate::light::device_id(bus).ok()]
}

/// A failed single measurement. Never interpret a partial transfer as a reading.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// I²C transaction failed.
    Bus(E),
    /// Actual WHO_AM_I byte. No configuration writes were attempted.
    Identity(u8),
    /// Unexpected mode, inherited data or configuration readback mismatch.
    State,
    /// A pending result was overwritten.
    Overrun,
    /// No complete sample within the driver's two sleep intervals.
    Timeout,
}

/// Uncalibrated magnetic field in the sensor's native X, Y and Z axes.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct MagneticField {
    /// Signed raw axis counts from one measurement.
    pub counts: [i16; 3],
}

impl MagneticField {
    /// Nominal nT at 1.5 milligauss per count, before board calibration.
    pub fn nanoteslas(self) -> [i32; 3] {
        self.counts.map(|v| i32::from(v) * 150)
    }
}

/// Pressure and sensor die temperature from a single acquisition.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Pressure {
    /// Signed 24-bit pressure word, 4096 counts per hPa.
    pub counts: i32,
    /// Die temperature in hundredths of a degree Celsius.
    pub centi_celsius: i16,
}

impl Pressure {
    /// Pressure rounded to the nearest pascal. Validate the 260–1260 hPa
    /// operating range separately before interpreting altitude.
    pub fn pascals(self) -> i32 {
        let n = i64::from(self.counts);
        ((n * 100 + n.signum() * 2048) / 4096) as i32
    }
}

struct Chip<'a, B> {
    bus: &'a mut B,
    address: u8,
}

impl<B: I2c> Chip<'_, B> {
    fn read(&mut self, reg: u8) -> Result<u8, Error<B::Error>> {
        let mut byte = [0];
        self.bus
            .write_read(self.address, &[reg], &mut byte)
            .map_err(Error::Bus)?;
        Ok(byte[0])
    }

    fn signed(&mut self, low: u8) -> Result<i16, Error<B::Error>> {
        Ok(i16::from_le_bytes([self.read(low)?, self.read(low + 1)?]))
    }

    fn identify(&mut self, reg: u8, expected: u8) -> Result<(), Error<B::Error>> {
        let id = self.read(reg)?;
        if id != expected {
            return Err(Error::Identity(id));
        }
        Ok(())
    }

    fn write(&mut self, reg: u8, value: u8) -> Result<(), Error<B::Error>> {
        self.bus
            .write(self.address, &[reg, value])
            .map_err(Error::Bus)
    }

    fn configure(&mut self, reg: u8, value: u8) -> Result<(), Error<B::Error>> {
        self.write(reg, value)?;
        if self.read(reg)? != value {
            return Err(Error::State);
        }
        Ok(())
    }
}

/// Trigger one temperature-compensated low-power measurement. U10 returns
/// to idle automatically. No offset cancellation or heading calibration.
/// Allow one 8 ms sleep and another if needed (6.4 ms nominal turn-on).
pub fn compass<B: I2c>(
    bus: &mut B,
    mut sleep_ms: impl FnMut(u16),
) -> Result<MagneticField, Error<B::Error>> {
    const CFG_A: u8 = 0x60;
    const STATUS: u8 = 0x67;
    let mut chip = Chip {
        bus,
        address: COMPASS,
    };
    chip.identify(MAG_REG, MAG_ID)?;
    // Only idle power-on state or our own finished mode. No filters,
    // offset cancellation, active conversion or unread previous axes.
    if !matches!(chip.read(CFG_A)?, 0x03 | 0x93)
        || chip.read(0x61)? != 0
        || chip.read(STATUS)? != 0
    {
        return Err(Error::State);
    }
    chip.configure(0x62, 0x10)?; // BDU, little endian, interrupts off.
    chip.write(CFG_A, 0x91)?; // COMP_TEMP_EN | LP | MD=01.
    for _ in 0..2 {
        sleep_ms(8);
        let status = chip.read(STATUS)?;
        if status & 0xf0 != 0 {
            return Err(Error::Overrun);
        }
        if status & 0x08 != 0 {
            // Zyxda marks a full acquisition. MD returns to 11 at completion.
            if chip.read(CFG_A)? != 0x93 {
                return Err(Error::State);
            }
            return Ok(MagneticField {
                counts: [chip.signed(0x68)?, chip.signed(0x6a)?, chip.signed(0x6c)?],
            });
        }
    }
    Err(Error::Timeout)
}

/// Acquire one low-current pressure and temperature sample. U11 returns
/// to power-down automatically. Two 15 ms sleeps at most, a software
/// timeout policy to verify on hardware.
///
/// ```
/// use w1_bsp::{I2c, sensors};
///
/// fn read<B: I2c>(bus: &mut B, mut sleep_ms: impl FnMut(u16))
///     -> Result<([i32; 3], i32), sensors::Error<B::Error>> {
///     let field = sensors::compass(bus, &mut sleep_ms)?;
///     let air = sensors::pressure(bus, sleep_ms)?;
///     Ok((field.nanoteslas(), air.pascals()))
/// }
/// ```
pub fn pressure<B: I2c>(
    bus: &mut B,
    mut sleep_ms: impl FnMut(u16),
) -> Result<Pressure, Error<B::Error>> {
    const CTRL1: u8 = 0x10;
    const CTRL2: u8 = 0x11;
    const RES: u8 = 0x1a;
    const STATUS: u8 = 0x27;
    let mut chip = Chip {
        bus,
        address: PRESSURE,
    };
    chip.identify(BARO_REG, BARO_ID)?;
    // Accept the reset defaults or previous completed one-shot state.
    if !matches!(chip.read(CTRL1)?, 0 | 2)
        || !matches!(chip.read(CTRL2)?, 0x10 | 0)
        || chip.read(STATUS)? & 0x33 != 0
    {
        return Err(Error::State);
    }
    chip.configure(CTRL1, 2)?; // BDU, ODR=000 (power-down).
    // LC_EN may only change in power-down. Preserve reserved bit 1.
    let resolution = (chip.read(RES)? & 2) | 1;
    chip.configure(RES, resolution)?;
    chip.write(CTRL2, 1)?; // ONE_SHOT, IF_ADD_INC=0 for byte reads without FIFO.
    for _ in 0..2 {
        sleep_ms(15);
        match chip.read(CTRL2)? {
            1 => continue,
            0 => {}
            _ => return Err(Error::State),
        }
        let status = chip.read(STATUS)?;
        if status & 0x30 != 0 {
            return Err(Error::Overrun);
        }
        if status & 3 == 3 {
            // Require T_DA and P_DA. Read PRESS_OUT_H last to release BDU.
            let centi_celsius = chip.signed(0x2b)?;
            let bytes = [0, chip.read(0x28)?, chip.read(0x29)?, chip.read(0x2a)?];
            return Ok(Pressure {
                counts: i32::from_le_bytes(bytes) >> 8,
                centi_celsius,
            });
        }
    }
    Err(Error::Timeout)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[derive(Clone, Copy, Debug, Eq, PartialEq)]
    enum Step {
        Read(u8, u8),
        Write(u8, u8),
    }
    use Step::*;

    const MAG: [Step; 16] = [
        Read(0x4f, 0x40),
        Read(0x60, 3),
        Read(0x61, 0),
        Read(0x67, 0),
        Write(0x62, 0x10),
        Read(0x62, 0x10),
        Write(0x60, 0x91),
        Read(0x67, 7), // Individual flags alone are insufficient.
        Read(0x67, 0x0f),
        Read(0x60, 0x93),
        Read(0x68, 0),
        Read(0x69, 0x80),
        Read(0x6a, 0xff),
        Read(0x6b, 0xff),
        Read(0x6c, 0xff),
        Read(0x6d, 0x7f),
    ];
    const AIR: [Step; 18] = [
        Read(0x0f, 0xb1),
        Read(0x10, 0),
        Read(0x11, 0x10),
        Read(0x27, 0),
        Write(0x10, 2),
        Read(0x10, 2),
        Read(0x1a, 2),
        Write(0x1a, 3), // Preserve bit 1.
        Read(0x1a, 3),
        Write(0x11, 1),
        Read(0x11, 1),
        Read(0x11, 0),
        Read(0x27, 3),
        Read(0x2b, 0x2e),
        Read(0x2c, 0xfb),
        Read(0x28, 0x15),
        Read(0x29, 0x54),
        Read(0x2a, 0x3f),
    ];

    struct Trace<'a> {
        address: u8,
        steps: &'a [Step],
    }

    impl Trace<'_> {
        fn next(&mut self, address: u8) -> Result<Step, ()> {
            assert_eq!(address, self.address);
            let (&step, rest) = self.steps.split_first().ok_or(())?;
            self.steps = rest;
            Ok(step)
        }
    }

    impl I2c for Trace<'_> {
        type Error = ();

        fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), ()> {
            let Write(reg, value) = self.next(address)? else {
                panic!("unexpected write");
            };
            assert_eq!(bytes, &[reg, value]);
            Ok(())
        }

        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), ()> {
            let Read(reg, value) = self.next(address)? else {
                panic!("unexpected read");
            };
            assert_eq!(bytes, &[reg]);
            out.copy_from_slice(&[value]);
            Ok(())
        }
    }

    fn field(steps: &[Step]) -> Result<MagneticField, Error<()>> {
        let mut bus = Trace {
            address: 0x1e,
            steps,
        };
        let mut elapsed = 0u16;
        let result = compass(&mut bus, |ms| elapsed += ms);
        assert!(elapsed <= 16 && bus.steps.is_empty());
        result
    }

    fn air(steps: &[Step]) -> Result<Pressure, Error<()>> {
        let mut bus = Trace {
            address: 0x5c,
            steps,
        };
        let mut elapsed = 0u16;
        let result = pressure(&mut bus, |ms| elapsed += ms);
        assert!(elapsed <= 30 && bus.steps.is_empty());
        result
    }

    #[test]
    fn axis_order_signed_words_and_return_to_idle() {
        let sample = field(&MAG).unwrap();
        assert_eq!(sample.counts, [i16::MIN, -1, i16::MAX]);
        assert_eq!(sample.nanoteslas(), [-4_915_200, -150, 4_915_050]);
        let mut repeat = MAG;
        repeat[1] = Read(0x60, 0x93);
        assert_eq!(field(&repeat), Ok(sample));
    }

    #[test]
    fn pressure_last_signed_temperature_and_rounding() {
        let sample = air(&AIR).unwrap();
        assert_eq!(sample.centi_celsius, -1234);
        assert_eq!(sample.counts, 0x3f5415);
        assert_eq!(sample.pascals(), 101_326);
        let mut repeat = AIR;
        repeat[1] = Read(0x10, 2);
        repeat[2] = Read(0x11, 0);
        repeat[6] = Read(0x1a, 1);
        repeat[7] = Write(0x1a, 1);
        repeat[8] = Read(0x1a, 1);
        repeat[15..].copy_from_slice(&[Read(0x28, 0), Read(0x29, 0), Read(0x2a, 0x80)]);
        assert_eq!(air(&repeat).unwrap().counts, -8_388_608);
    }

    #[test]
    fn reject_wrong_devices_bad_modes_and_unread_samples() {
        assert_eq!(field(&[Read(0x4f, 0)]), Err(Error::Identity(0)));
        assert_eq!(air(&[Read(0x0f, 0xb3)]), Err(Error::Identity(0xb3)));
        let mut mag = MAG;
        mag[3] = Read(0x67, 8);
        assert_eq!(field(&mag[..4]), Err(Error::State));
        let mut p = AIR;
        p[1] = Read(0x10, 0x10);
        assert_eq!(air(&p[..2]), Err(Error::State));
        let mut p = AIR;
        p[8] = Read(0x1a, 2);
        assert_eq!(air(&p[..9]), Err(Error::State));
    }

    #[test]
    fn incomplete_conversions_time_out_and_overruns_fail() {
        let mut mag = MAG;
        mag[8] = Read(0x67, 0);
        assert_eq!(field(&mag[..9]), Err(Error::Timeout));
        mag[8] = Read(0x67, 0x88);
        assert_eq!(field(&mag[..9]), Err(Error::Overrun));
        let mut p = AIR;
        p[12] = Read(0x27, 1);
        assert_eq!(air(&p[..13]), Err(Error::Timeout));
        p[12] = Read(0x27, 0x13);
        assert_eq!(air(&p[..13]), Err(Error::Overrun));
        p[11] = Read(0x11, 1);
        assert_eq!(air(&p[..12]), Err(Error::Timeout));
    }

    #[test]
    fn fail_every_individual_bus_transaction() {
        for i in 0..MAG.len() {
            assert_eq!(field(&MAG[..i]), Err(Error::Bus(())));
        }
        for i in 0..AIR.len() {
            assert_eq!(air(&AIR[..i]), Err(Error::Bus(())));
        }
    }
}
