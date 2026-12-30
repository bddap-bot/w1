use super::adapter::{config, event, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{
    motion::I2c,
    pins::{MOTION_SCL, MOTION_SDA},
};

const BUS: u32 = 0x4000_3000;
const STOPPED: u32 = BUS + 0x104;
const ERROR: u32 = BUS + 0x124;
const ENABLE: u32 = BUS + 0x500;
const LASTTX_STOP: u32 = 1 << 9;
const LASTTX_STARTRX: u32 = 1 << 7;
const LASTRX_STOP: u32 = 1 << 12;
pub(super) const CAPACITY: usize = 16;

/// Motion-bus error. The receive buffer is unchanged on failure.
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum BusError {
    /// Invalid address, empty write or a buffer exceeding 16 bytes.
    Invalid,
    /// NACK, overrun, incomplete transfer or timeout.
    Transfer,
    /// STOP was not acknowledged. The bus and DMA buffers stay reserved until reset.
    Stalled,
}

/// Dedicated, blocking TWIM0 adapter with fixed RAM staging for both directions.
pub struct MotionBus {
    pub(super) io: Io,
    stalled: bool,
}

impl MotionBus {
    /// Claim the always-on motion bus with external pull-ups at 100 kHz.
    ///
    /// # Safety
    ///
    /// Call once on a cold nRF52840 D2. Reserve peripheral ID 3, the motion
    /// SCL/SDA pins and this adapter's static RAM exclusively until reset.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Self {
        Self::configure(Io)
    }

    pub(super) fn configure(mut io: Io) -> Self {
        for pin in [MOTION_SCL, MOTION_SDA] {
            io.write(config(pin), 6 << 8);
        }
        io.write(BUS + 0x508, MOTION_SCL.psel());
        io.write(BUS + 0x50c, MOTION_SDA.psel());
        io.write(BUS + 0x524, 0x0198_0000);
        Self { io, stalled: false }
    }
}

impl I2c for MotionBus {
    type Error = BusError;

    fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), BusError> {
        self.write_read(address, bytes, &mut [])
    }

    fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), BusError> {
        if self.stalled {
            return Err(BusError::Stalled);
        }
        if address > 0x7f || bytes.is_empty() || bytes.len() > CAPACITY || out.len() > CAPACITY {
            return Err(BusError::Invalid);
        }
        let io = &mut self.io;
        let (tx, rx) = io.stage_bus(bytes);
        io.write(ENABLE, 6);
        io.write(BUS + 0x588, address.into());
        io.write(BUS + 0x544, tx);
        io.write(BUS + 0x548, bytes.len() as u32);
        io.write(BUS + 0x534, rx);
        io.write(BUS + 0x538, out.len() as u32);
        io.write(
            BUS + 0x200,
            if out.is_empty() {
                LASTTX_STOP
            } else {
                LASTTX_STARTRX | LASTRX_STOP
            },
        );
        io.write(BUS + 0x4c4, 7);
        io.write(ERROR, 0);
        io.write(STOPPED, 0);
        io.write(BUS + 0x008, 1);
        let stopped =
            (0..MAX_POLLS).any(|_| io.read(STOPPED) | io.read(ERROR) != 0) && io.read(STOPPED) != 0;
        if !stopped {
            io.write(BUS + 0x014, 1);
            if !event(io, STOPPED, MAX_POLLS) {
                self.stalled = true;
                return Err(BusError::Stalled);
            }
        }
        let complete = stopped
            && io.read(ERROR) == 0
            && io.read(BUS + 0x54c) == bytes.len() as u32
            && (out.is_empty() || io.read(BUS + 0x53c) == out.len() as u32);
        io.write(ENABLE, 0);
        if !complete {
            return Err(BusError::Transfer);
        }
        io.finish_bus(out);
        Ok(())
    }
}
