//! The parts on the 400 kHz sensor bus, and one-shot compass and pressure
//! readings.
//!
//! The bus is powered whenever the processor is, so the parts outlive a
//! processor reset. Every measurement therefore starts with a software
//! reset, and every one leaves its part in its lowest power state.
//!
//! Register use follows [LIS2MDL](https://www.st.com/resource/en/datasheet/lis2mdl.pdf)
//! and [LPS22HH](https://www.st.com/resource/en/datasheet/lps22hh.pdf).

use crate::{battery, light, I2c};

/// A part on the sensor bus and how to recognize it.
pub struct Part {
    /// Name shown by [`crate::face::draw_sensor_ids`].
    pub name: &'static str,
    /// Seven-bit address.
    pub address: u8,
    id_register: u8,
    /// Identities are bytes, except that the gauge and the light sensor
    /// answer with a word whose telling byte is at this index.
    id_byte: Option<usize>,
    /// Identity, with a mask for bits that count silicon revisions.
    pub id: (u8, u8),
    /// Register and bit of the software reset.
    reset: Option<(u8, u8)>,
}

impl Part {
    /// Whether an observed identity belongs to this part.
    pub fn matches(&self, id: u8) -> bool {
        id & self.id.1 == self.id.0
    }

    /// Read the identity without changing any configuration.
    pub fn read_id<B: I2c>(&self, bus: &mut B) -> Result<u8, B::Error> {
        let mut bytes = [0; 2];
        let length = if self.id_byte.is_some() { 2 } else { 1 };
        bus.write_read(self.address, &[self.id_register], &mut bytes[..length])?;
        Ok(bytes[self.id_byte.unwrap_or(0)])
    }
}

/// LIS2DW12 accelerometer. See [`crate::motion`].
pub const MOTION: Part = Part {
    name: "MOTION",
    address: 0x19,
    id_register: 0x0f,
    id_byte: None,
    id: (0x44, 0xff),
    reset: Some((0x21, 1 << 6)),
};
/// LPS22HH barometer.
pub const PRESSURE: Part = Part {
    name: "AIR",
    address: 0x5c,
    id_register: 0x0f,
    id_byte: None,
    id: (0xb3, 0xff),
    reset: Some((0x11, 1 << 2)),
};
/// LIS2MDL compass.
pub const COMPASS: Part = Part {
    name: "FIELD",
    address: 0x1e,
    id_register: 0x4f,
    id_byte: None,
    id: (0x40, 0xff),
    reset: Some((0x60, 1 << 5)),
};
/// VEML3328 color sensor. See [`crate::light`].
pub const LIGHT: Part = Part {
    name: "LIGHT",
    address: light::ADDRESS,
    id_register: 0x0c,
    id_byte: Some(0),
    id: (0x28, 0xff),
    reset: None,
};
/// MAX17048 gauge. See [`crate::battery`].
pub const GAUGE: Part = Part {
    name: "GAUGE",
    address: battery::ADDRESS,
    id_register: 0x08,
    id_byte: Some(1),
    id: (0x10, 0xf0),
    reset: None,
};

/// Every part on the bus, in the order of the sensor page.
pub const PARTS: [Part; 5] = [GAUGE, MOTION, PRESSURE, COMPASS, LIGHT];

/// Read all identities in [`PARTS`] order. A part that does not answer
/// reads as `None`.
pub fn read_ids<B: I2c>(bus: &mut B) -> [Option<u8>; PARTS.len()] {
    PARTS.each_ref().map(|part| part.read_id(bus).ok())
}

/// Put every sensor in its lowest power state, whatever ran before. Tries
/// all of them and returns the first error. The gauge sleeps by itself.
pub fn park<B: I2c>(bus: &mut B) -> Result<(), Error<B::Error>> {
    let parts = [
        Chip::new(bus, &MOTION).reset(),
        Chip::new(bus, &PRESSURE).reset(),
        Chip::new(bus, &COMPASS).reset(),
        light::shut_down(bus).map_err(Error::Bus),
    ];
    parts.into_iter().collect()
}

/// A failed configuration or measurement.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// I²C transaction failed.
    Bus(E),
    /// Another part answered. Nothing was written to it.
    Identity(u8),
    /// A register did not keep its value.
    Configuration,
    /// No reading arrived in time.
    Timeout,
}

/// Uncalibrated magnetic field along the sensor's own axes.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct MagneticField {
    /// Signed counts of 1.5 milligauss.
    pub counts: [i16; 3],
}

impl MagneticField {
    /// Nominal nT, before board calibration.
    pub fn nanoteslas(self) -> [i32; 3] {
        self.counts.map(|v| i32::from(v) * 150)
    }
}

/// Pressure and sensor die temperature from one acquisition.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Pressure {
    /// Signed 24-bit pressure word, 4096 counts per hPa.
    pub counts: i32,
    /// Die temperature in hundredths of a degree Celsius.
    pub centi_celsius: i16,
}

impl Pressure {
    /// Pressure rounded to the nearest pascal.
    pub fn pascals(self) -> i32 {
        let n = i64::from(self.counts);
        ((n * 100 + n.signum() * 2048) / 4096) as i32
    }
}

pub(crate) struct Chip<'a, B> {
    bus: &'a mut B,
    part: &'static Part,
}

impl<'a, B: I2c> Chip<'a, B> {
    pub(crate) fn new(bus: &'a mut B, part: &'static Part) -> Self {
        Self { bus, part }
    }

    fn fetch(&mut self, register: u8, out: &mut [u8]) -> Result<(), Error<B::Error>> {
        self.bus.write_read(self.part.address, &[register], out).map_err(Error::Bus)
    }

    pub(crate) fn read(&mut self, register: u8) -> Result<u8, Error<B::Error>> {
        let mut byte = [0];
        self.fetch(register, &mut byte)?;
        Ok(byte[0])
    }

    pub(crate) fn axes(&mut self, register: u8) -> Result<[i16; 3], Error<B::Error>> {
        let mut raw = [0; 6];
        self.fetch(register, &mut raw)?;
        Ok(core::array::from_fn(|i| i16::from_le_bytes([raw[2 * i], raw[2 * i + 1]])))
    }

    pub(crate) fn identify(&mut self) -> Result<(), Error<B::Error>> {
        let id = self.part.read_id(self.bus).map_err(Error::Bus)?;
        if self.part.matches(id) {
            Ok(())
        } else {
            Err(Error::Identity(id))
        }
    }

    fn write(&mut self, register: u8, value: u8) -> Result<(), Error<B::Error>> {
        self.bus.write(self.part.address, &[register, value]).map_err(Error::Bus)
    }

    pub(crate) fn configure(&mut self, register: u8, value: u8) -> Result<(), Error<B::Error>> {
        self.write(register, value)?;
        if self.read(register)? != value {
            return Err(Error::Configuration);
        }
        Ok(())
    }

    /// Restore the register defaults, in which every sensor is powered down.
    /// The bit clears itself within microseconds.
    pub(crate) fn reset(&mut self) -> Result<(), Error<B::Error>> {
        let Some((register, bit)) = self.part.reset else {
            return Ok(());
        };
        self.write(register, bit)?;
        for _ in 0..8 {
            if self.read(register)? & bit == 0 {
                return Ok(());
            }
        }
        Err(Error::Timeout)
    }
}

/// Take one temperature-compensated, low-power magnetic reading.
/// Allows two sleeps of 8 ms, against a nominal turn-on of 6.4 ms.
pub fn compass<B: I2c>(
    bus: &mut B,
    mut sleep_ms: impl FnMut(u16),
) -> Result<MagneticField, Error<B::Error>> {
    const INCREMENT: u8 = 0x80;
    const OUT: u8 = INCREMENT | 0x68;
    let mut chip = Chip::new(bus, &COMPASS);
    chip.identify()?;
    chip.reset()?;
    chip.axes(OUT)?; // Drop a reading left by an earlier program.
    chip.configure(0x62, 0x10)?; // BDU
    chip.write(0x60, 0x91)?; // COMP_TEMP_EN | LP | single measurement
    for _ in 0..2 {
        sleep_ms(8);
        if chip.read(0x67)? & 0x08 != 0 {
            return Ok(MagneticField { counts: chip.axes(OUT)? });
        }
    }
    chip.reset()?;
    Err(Error::Timeout)
}

/// Take one low-current pressure and temperature reading.
/// Allows two sleeps of 15 ms.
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
    const OUT: u8 = 0x28;
    const BOTH: u8 = 3;
    let mut chip = Chip::new(bus, &PRESSURE);
    chip.identify()?;
    chip.reset()?;
    let mut raw = [0; 5];
    chip.fetch(OUT, &mut raw)?; // Drop a reading left by an earlier program.
    chip.write(0x11, 0x11)?; // IF_ADD_INC | ONE_SHOT
    for _ in 0..2 {
        sleep_ms(15);
        if chip.read(0x27)? & BOTH == BOTH {
            chip.fetch(OUT, &mut raw)?;
            return Ok(Pressure {
                counts: i32::from_le_bytes([0, raw[0], raw[1], raw[2]]) >> 8,
                centi_celsius: i16::from_le_bytes([raw[3], raw[4]]),
            });
        }
    }
    chip.reset()?;
    Err(Error::Timeout)
}

#[cfg(test)]
pub(crate) mod tests {
    extern crate std;
    use super::*;
    use std::{vec, vec::Vec};

    /// One part: registers, a self-clearing reset and a fault to inject.
    pub(crate) struct Fake {
        address: u8,
        reset: (u8, u8),
        pub regs: [u8; 256],
        pub writes: Vec<(u8, u8)>,
        pub every_read: Option<fn(&mut Fake)>,
        pub extra: i16,
        pub fail_at: Option<usize>,
        count: usize,
    }

    impl Fake {
        pub(crate) fn new(address: u8, id_register: u8, id: u8, reset: (u8, u8)) -> Self {
            let mut regs = [0; 256];
            regs[usize::from(id_register)] = id;
            Self {
                address,
                reset,
                regs,
                writes: vec![],
                every_read: None,
                extra: 0,
                fail_at: None,
                count: 0,
            }
        }

        fn step(&mut self) -> Result<(), usize> {
            self.count += 1;
            if self.fail_at == Some(self.count) {
                return Err(self.count);
            }
            Ok(())
        }
    }

    impl I2c for Fake {
        type Error = usize;

        fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), usize> {
            assert_eq!(address, self.address);
            self.step()?;
            let &[register, value] = bytes else { panic!("{bytes:?}") };
            self.writes.push((register, value));
            let clear = if self.reset.0 == register { self.reset.1 } else { 0 };
            self.regs[usize::from(register)] = value & !clear;
            Ok(())
        }

        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), usize> {
            assert_eq!(address, self.address);
            self.step()?;
            if let Some(hook) = self.every_read {
                hook(self);
            }
            let &[register] = bytes else { panic!("{bytes:?}") };
            // Of these parts only the LIS2MDL takes an increment flag.
            assert!(register & 0x80 == 0 || address == 0x1e && out.len() > 1);
            assert!(address != 0x1e || out.len() == 1 || register & 0x80 != 0);
            let first = usize::from(register & 0x7f);
            out.copy_from_slice(&self.regs[first..first + out.len()]);
            if first == 0x28 || first == 0x68 {
                // Reading a result clears its flags.
                self.regs[first..first + out.len()].fill(0);
                self.regs[if first == 0x28 { 0x27 } else { 0x67 }] = 0;
            }
            Ok(())
        }
    }

    fn mag() -> Fake {
        let mut bus = Fake::new(0x1e, 0x4f, 0x40, (0x60, 1 << 5));
        // Left over from before a processor reset.
        bus.regs[0x67] = 0x0f;
        bus.regs[0x68..0x6e].fill(0xaa);
        bus
    }

    fn air() -> Fake {
        let mut bus = Fake::new(0x5c, 0x0f, 0xb3, (0x11, 1 << 2));
        bus.regs[0x27] = 0x33;
        bus.regs[0x28..0x2d].fill(0xaa);
        bus
    }

    fn measure_mag(bus: &mut Fake) -> Result<MagneticField, Error<usize>> {
        // The sleep cannot reach the bus, so complete on the second poll.
        bus.every_read = Some(|bus| {
            if bus.regs[0x60] == 0x91 {
                bus.extra += 1;
                if bus.extra == 2 {
                    bus.regs[0x60] = 0x93;
                    bus.regs[0x67] = 0x0f;
                    bus.regs[0x68..0x6e].copy_from_slice(&[0, 0x80, 0xff, 0xff, 0xff, 0x7f]);
                }
            }
        });
        bus.extra = 0;
        compass(bus, |ms| assert_eq!(ms, 8))
    }

    fn measure_air(bus: &mut Fake) -> Result<Pressure, Error<usize>> {
        bus.every_read = Some(|bus| {
            if bus.regs[0x11] == 0x11 {
                bus.extra += 1;
                // Temperature first: one flag alone is not a reading.
                bus.regs[0x27] = if bus.extra == 1 { 2 } else { 3 };
                bus.regs[0x28..0x2d].copy_from_slice(&[0x66, 0x55, 0x3f, 0x85, 0xff]);
                if bus.extra == 2 {
                    bus.regs[0x11] = 0x10;
                }
            }
        });
        bus.extra = 0;
        pressure(bus, |ms| assert_eq!(ms, 15))
    }

    #[test]
    fn compass_discards_old_data_and_reads_one_conversion() {
        let mut bus = mag();
        let field = measure_mag(&mut bus).unwrap();
        assert_eq!(field.counts, [i16::MIN, -1, i16::MAX]);
        assert_eq!(field.nanoteslas(), [-4_915_200, -150, 4_915_050]);
        assert_eq!(bus.writes, [(0x60, 0x20), (0x62, 0x10), (0x60, 0x91)]);
    }

    #[test]
    fn pressure_waits_for_both_results() {
        let mut bus = air();
        let air = measure_air(&mut bus).unwrap();
        assert_eq!(air.counts, 0x3f5566);
        assert_eq!(air.centi_celsius, -123);
        assert_eq!(air.pascals(), 101_334);
        assert_eq!(bus.writes, [(0x11, 0x04), (0x11, 0x11)]);
        for (counts, pascals) in [(20, 0), (21, 1), (-21, -1), (4096, 100)] {
            assert_eq!(Pressure { counts, centi_celsius: 0 }.pascals(), pascals);
        }
    }

    #[test]
    fn old_data_never_passes_for_a_reading_and_the_part_ends_idle() {
        let mut bus = mag();
        assert_eq!(compass(&mut bus, |_| {}), Err(Error::Timeout));
        assert_eq!(bus.writes.last(), Some(&(0x60, 0x20)));
        let mut bus = air();
        assert_eq!(pressure(&mut bus, |_| {}), Err(Error::Timeout));
        assert_eq!(bus.writes.last(), Some(&(0x11, 0x04)));
    }

    #[test]
    fn every_bus_error_reaches_the_caller() {
        for (new, run) in [
            (mag as fn() -> Fake, (|b| measure_mag(b).map(drop)) as fn(&mut Fake) -> _),
            (air, |b| measure_air(b).map(drop)),
        ] {
            let mut clean = new();
            run(&mut clean).unwrap();
            for n in 1..=clean.count {
                let mut bus = new();
                bus.fail_at = Some(n);
                assert_eq!(run(&mut bus), Err(Error::Bus(n)));
            }
        }
    }

    #[test]
    fn a_wrong_part_is_never_written() {
        let mut bus = mag();
        bus.regs[0x4f] = 0x41;
        assert_eq!(measure_mag(&mut bus), Err(Error::Identity(0x41)));
        assert!(bus.writes.is_empty());
        let mut bus = air();
        bus.regs[0x0f] = 0xb1; // the similar LPS22HB
        assert_eq!(measure_air(&mut bus), Err(Error::Identity(0xb1)));
        assert!(bus.writes.is_empty());
    }

    /// The whole bus, with an optional missing part.
    struct Bus {
        missing: u8,
        writes: Vec<(u8, Vec<u8>)>,
    }

    impl I2c for Bus {
        type Error = ();

        fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), ()> {
            if address == self.missing {
                return Err(());
            }
            self.writes.push((address, bytes.to_vec()));
            Ok(())
        }

        fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), ()> {
            if address == self.missing {
                return Err(());
            }
            out.fill(0);
            let reply: &[u8] = match (address, bytes) {
                (0x36, [0x08]) => &[0x00, 0x12],
                (0x19, [0x0f]) => &[0x44],
                (0x5c, [0x0f]) => &[0xb3],
                (0x1e, [0x4f]) => &[0x40],
                (0x10, [0x0c]) => &[0x28, 0xa5],
                _ => return Ok(()),
            };
            out.copy_from_slice(reply);
            Ok(())
        }
    }

    #[test]
    fn a_missing_part_hides_no_other() {
        let all = [0x12, 0x44, 0xb3, 0x40, 0x28];
        for (i, part) in PARTS.iter().enumerate() {
            let mut bus = Bus { missing: part.address, writes: vec![] };
            let mut expected = all.map(Some);
            expected[i] = None;
            assert_eq!(read_ids(&mut bus), expected);
            assert!(bus.writes.is_empty());
            assert!(part.matches(all[i]) && !part.matches(!all[i]));
        }
    }

    #[test]
    fn park_reaches_every_sensor_past_a_fault() {
        let off: [(u8, &[u8]); 4] = [
            (0x19, &[0x21, 0x40]),
            (0x5c, &[0x11, 0x04]),
            (0x1e, &[0x60, 0x20]),
            (0x10, &[0x00, 0x01, 0x80]),
        ];
        for missing in [0, 0x19, 0x5c, 0x1e, 0x10] {
            let mut bus = Bus { missing, writes: vec![] };
            assert_eq!(park(&mut bus).is_ok(), missing == 0);
            let expected: Vec<_> = off
                .iter()
                .filter(|w| w.0 != missing)
                .map(|w| (w.0, w.1.to_vec()))
                .collect();
            assert_eq!(bus.writes, expected);
        }
    }
}
