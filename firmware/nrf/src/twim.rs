use super::adapter::{config, event, output, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{
    pins::{MIC_CLK, MIC_DATA, MOTION_SCL, MOTION_SDA, SENS_EN, SENS_SCL, SENS_SDA},
    I2c,
};

const LASTTX_STOP: u32 = 1 << 9;
const LASTTX_STARTRX: u32 = 1 << 7;
const LASTRX_STOP: u32 = 1 << 12;
pub(super) const CAPACITY: usize = 16;

/// I²C bus error. The receive buffer is unchanged on failure.
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum BusError {
    /// Invalid address, empty write or a buffer exceeding 16 bytes.
    Invalid,
    /// Busy lines at startup, disabled rail, NACK, overrun, incomplete transfer or timeout.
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
        Bus::Motion.connect(&mut io);
        Self { io, stalled: false }
    }
}

impl I2c for MotionBus {
    type Error = BusError;

    fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), BusError> {
        self.write_read(address, bytes, &mut [])
    }

    fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), BusError> {
        Bus::Motion.transfer(&mut self.io, &mut self.stalled, address, bytes, out)
    }
}

/// Owner of the switched SENS rail. Only a powered [`SensorBus`] implements [`I2c`].
pub struct Sensors {
    pub(super) io: Io,
    stalled: bool,
}

/// One powered session shared by the compass, barometer and light sensor.
/// Dropping the session requests power off, including on an early error return.
#[must_use = "dropping the session switches SENS off"]
pub struct SensorBus<'a>(&'a mut Sensors);

const P0_IN: u32 = 0x5000_0510;
const P1_OUT: u32 = 0x5000_0804;
const _: () = assert!(SENS_SCL.port == 0 && SENS_SDA.port == 0 && SENS_EN.port == 1);

impl Sensors {
    /// Claim the switched sensor bank in its off state.
    ///
    /// # Safety
    ///
    /// Call once on a cold nRF52840 D2 after boot GPIO setup. Reserve
    /// reset-state peripheral ID 4, its static DMA RAM, SENS_EN, SENS_SCL,
    /// SENS_SDA, MIC_CLK and MIC_DATA exclusively until reset. No PPI,
    /// interrupts or concurrent owners may touch these resources.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Self {
        Self::configure(Io)
    }

    pub(super) fn configure(mut io: Io) -> Self {
        output(&mut io, MIC_CLK, false);
        io.write(config(MIC_DATA), 2); // input disconnected, no pulls
        let mut bank = Self { io, stalled: false };
        bank.power_off();
        bank
    }

    fn power_off(&mut self) {
        // Nordic requires STOPPED before disabling TWIM. On a stuck STOP
        // leave the peripheral and its open-drain pins reserved until reset.
        if !self.stalled {
            let base = Bus::Switched as u32;
            self.io.write(base + 0x508, 1 << 31);
            self.io.write(base + 0x50c, 1 << 31);
            for pin in [SENS_SCL, SENS_SDA] {
                self.io.write(config(pin), 2);
            }
        }
        output(&mut self.io, SENS_EN, false);
    }

    /// Power cycle U8, then borrow TWIM1 at 100 kHz. Blocks for at least
    /// 20 ms off and 35 ms on. Verify actual discharge and startup on D2.
    /// Reconfigure sensors after each cycle. This board has no power-good input.
    pub fn power_on(&mut self) -> Result<SensorBus<'_>, BusError> {
        if self.stalled {
            return Err(BusError::Stalled);
        }
        self.power_off();
        self.io.wait_us(20_000);
        output(&mut self.io, SENS_EN, true);
        self.io.wait_us(35_000);
        Bus::Switched.connect(&mut self.io);
        self.io.wait_us(5); // input synchronizer and bus-free interval
        let mask = SENS_SCL.mask() | SENS_SDA.mask();
        if self.io.read(P0_IN) & mask != mask || self.io.read(P1_OUT) & SENS_EN.mask() == 0 {
            self.power_off();
            return Err(BusError::Transfer);
        }
        Ok(SensorBus(self))
    }
}

impl Drop for SensorBus<'_> {
    fn drop(&mut self) {
        self.0.power_off();
    }
}

impl I2c for SensorBus<'_> {
    type Error = BusError;

    fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), BusError> {
        self.write_read(address, bytes, &mut [])
    }

    fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), BusError> {
        let bank = &mut *self.0;
        let result = Bus::Switched.transfer(&mut bank.io, &mut bank.stalled, address, bytes, out);
        if bank.stalled {
            bank.power_off();
        }
        result
    }
}

#[derive(Clone, Copy)]
#[repr(u32)]
pub(super) enum Bus {
    Motion = 0x4000_3000,
    Switched = 0x4000_4000,
}

impl Bus {
    fn connect(self, io: &mut Io) {
        // S0D1 for motion, H0D1 for the heavier switched pull-up load.
        let (scl, sda, drive) = match self {
            Self::Motion => (MOTION_SCL, MOTION_SDA, 6),
            Self::Switched => (SENS_SCL, SENS_SDA, 7),
        };
        let base = self as u32;
        for pin in [scl, sda] {
            io.write(config(pin), drive << 8); // input, external pull-ups only
        }
        io.write(base + 0x508, scl.psel());
        io.write(base + 0x50c, sda.psel());
        io.write(base + 0x524, 0x0198_0000);
    }

    fn transfer(
        self,
        io: &mut Io,
        stalled: &mut bool,
        address: u8,
        bytes: &[u8],
        out: &mut [u8],
    ) -> Result<(), BusError> {
        if *stalled {
            return Err(BusError::Stalled);
        }
        if address > 0x7f || bytes.is_empty() || bytes.len() > CAPACITY || out.len() > CAPACITY {
            return Err(BusError::Invalid);
        }
        if matches!(self, Self::Switched) && io.read(P1_OUT) & SENS_EN.mask() == 0 {
            return Err(BusError::Transfer);
        }
        let base = self as u32;
        let stopped = base + 0x104;
        let error = base + 0x124;
        let enable = base + 0x500;
        let (tx, rx) = io.stage_bus(self, bytes);
        io.write(enable, 6);
        io.write(base + 0x588, address.into());
        io.write(base + 0x544, tx);
        io.write(base + 0x548, bytes.len() as u32);
        io.write(base + 0x534, rx);
        io.write(base + 0x538, out.len() as u32);
        io.write(
            base + 0x200,
            if out.is_empty() {
                LASTTX_STOP
            } else {
                LASTTX_STARTRX | LASTRX_STOP
            },
        );
        io.write(base + 0x4c4, 7);
        io.write(error, 0);
        io.write(stopped, 0);
        if io.read(error) | io.read(stopped) != 0 {
            io.write(enable, 0);
            return Err(BusError::Transfer);
        }
        io.write(base + 0x008, 1);
        // A maximum-length repeated start takes 306 bit times plus framing.
        let signaled = (0..4 * MAX_POLLS).any(|_| io.read(stopped) | io.read(error) != 0);
        let done = signaled && io.read(stopped) != 0;
        if !done {
            io.write(base + 0x014, 1);
            if !event(io, stopped, MAX_POLLS) {
                *stalled = true;
                return Err(BusError::Stalled);
            }
        }
        let complete = done
            && io.read(error) == 0
            && io.read(base + 0x54c) == bytes.len() as u32
            && (out.is_empty() || io.read(base + 0x53c) == out.len() as u32);
        io.write(enable, 0);
        // STOPPED and full counters can outlive a lost enable. Do
        // not publish that transfer, even if the DMA copied a valid ID.
        let lost = matches!(self, Self::Switched) && io.read(P1_OUT) & SENS_EN.mask() == 0;
        if !complete || lost {
            return Err(BusError::Transfer);
        }
        io.finish_bus(self, out);
        Ok(())
    }
}
