//! The sensor bus on TWIM0, with polled DMA.
use crate::{
    adapter::{config, event, is_high, set, MAX_POLLS},
    Error, Io,
};
use w1_bsp::{
    pins::{Pin, SCL_MCU, SDA_MCU},
    I2c,
};

const TWIM: u32 = 0x4000_3000;
const STOPPED: u32 = TWIM + 0x104;
const ERROR: u32 = TWIM + 0x124;
const ENABLE: u32 = TWIM + 0x500;
/// Nordic anomaly 219: the 400 kHz setting makes SCL low too short. This one
/// gives 390 kHz.
const FREQUENCY: u32 = 0x0620_0000;
const OPEN_DRAIN: u32 = 6 << 8;
/// Longest write, and longest read.
pub(crate) const CAPACITY: usize = 16;

/// The bus to the accelerometer, compass, barometer, light sensor and gauge.
pub struct SensorBus {
    pub(crate) io: Io,
    stalled: bool,
}

impl SensorBus {
    /// Take the bus and free it from a transfer that a reset cut short.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`]. Owns TWIM0.
    pub unsafe fn claim() -> Self {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Self {
        for pin in [SCL_MCU, SDA_MCU] {
            set(&mut io, pin, true);
            io.write(config(pin), OPEN_DRAIN | 1);
        }
        clear(&mut io);
        for pin in [SCL_MCU, SDA_MCU] {
            io.write(config(pin), OPEN_DRAIN);
        }
        io.write(TWIM + 0x508, SCL_MCU.psel());
        io.write(TWIM + 0x50c, SDA_MCU.psel());
        io.write(TWIM + 0x524, FREQUENCY);
        Self { io, stalled: false }
    }
}

/// Clock a sensor through the byte it was sending, then send STOP.
fn clear(io: &mut Io) {
    let level = |io: &mut Io, pin: Pin, high| {
        set(io, pin, high);
        io.wait_us(5);
    };
    for _ in 0..9 {
        if is_high(io, SDA_MCU) {
            break;
        }
        level(io, SCL_MCU, false);
        level(io, SCL_MCU, true);
    }
    level(io, SCL_MCU, false);
    level(io, SDA_MCU, false);
    level(io, SCL_MCU, true);
    level(io, SDA_MCU, true);
}

impl I2c for SensorBus {
    type Error = Error;

    fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), Error> {
        self.write_read(address, bytes, &mut [])
    }

    fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), Error> {
        const LASTTX_STOP: u32 = 1 << 9;
        const LASTTX_STARTRX: u32 = 1 << 7;
        const LASTRX_STOP: u32 = 1 << 12;
        if self.stalled {
            return Err(Error::Stalled);
        }
        if address > 0x7f || bytes.is_empty() || bytes.len() > CAPACITY || out.len() > CAPACITY {
            return Err(Error::Invalid);
        }
        let io = &mut self.io;
        let (tx, rx) = io.stage_bus(bytes);
        let shorts = if out.is_empty() {
            LASTTX_STOP
        } else {
            LASTTX_STARTRX | LASTRX_STOP
        };
        for (register, value) in [
            (0x500, 6),
            (0x588, address.into()),
            (0x544, tx),
            (0x548, bytes.len() as u32),
            (0x534, rx),
            (0x538, out.len() as u32),
            (0x200, shorts),
            (0x4c4, 7),
            (0x124, 0),
            (0x104, 0),
            (0x008, 1),
        ] {
            io.write(TWIM + register, value);
        }
        // The longest transfer takes under a millisecond.
        let signaled = (0..2 * MAX_POLLS).any(|_| io.read(STOPPED) | io.read(ERROR) != 0);
        let done = signaled && io.read(STOPPED) != 0;
        if !done {
            io.write(TWIM + 0x014, 1);
            if !event(io, STOPPED, MAX_POLLS) {
                self.stalled = true;
                return Err(Error::Stalled);
            }
        }
        let complete = done
            && io.read(ERROR) == 0
            && io.read(TWIM + 0x54c) == bytes.len() as u32
            && (out.is_empty() || io.read(TWIM + 0x53c) == out.len() as u32);
        io.write(ENABLE, 0);
        if !complete {
            return Err(Error::Transfer);
        }
        io.finish_bus(out);
        Ok(())
    }
}
