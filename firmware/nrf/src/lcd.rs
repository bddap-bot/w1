//! The display on SPIM2, with SCS and DISP as plain outputs.
use crate::{
    adapter::{event, is_high, set, DISCONNECTED, MAX_POLLS},
    Error, Io,
};
use w1_bsp::{
    display::{clear_memory, Panel, MAX_WRITE, SCLK_HZ},
    pins::*,
};

const SPIM: u32 = 0x4002_3000;
const START: u32 = SPIM + 0x010;
const STOP: u32 = SPIM + 0x014;
const STOPPED: u32 = SPIM + 0x104;
const END: u32 = SPIM + 0x118;
const ENABLE: u32 = SPIM + 0x500;
const SENT: u32 = SPIM + 0x54c;
/// SPIM2 knows 125 kHz steps in powers of two.
const FREQUENCY: u32 = 0x0200_0000 * (SCLK_HZ / 125_000);
const _: () = assert!(SCLK_HZ == 500_000);
/// U18 on the board holds the display's inputs low for up to 270 ms after V3
/// rises, and would swallow a clear.
const SETTLE_MS: u16 = 300;
const COM_POLL_US: u16 = 20;
/// No COM that runs on keeps a wait this long: its longest period is 18.5 ms,
/// and U18 holds the display off for at least 130 ms.
const COM_STOPPED_US: u32 = 30_000;
/// COM and DISP can rise together when U18 lets go. Sharp asks for this long
/// from either to SCS.
const LEAD_US: u16 = 30;
/// More than two of the longest COM periods, 18.5 ms.
const COM_TIMEOUT_US: u32 = 40_000;
/// COM that was running and stops means that a dip of V3 made U18 hold the
/// display off. Outlast that.
const HELD_US: u32 = 320_000;

/// The display transport. Draw through `w1_bsp::display::Display`.
pub struct Lcd {
    pub(crate) io: Io,
    stalled: bool,
    /// The last wait saw COM rise, or there was none yet.
    com: bool,
}

impl Lcd {
    /// Hold the display lines low until the supply has settled.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`]. Owns SPIM2.
    pub unsafe fn claim() -> Self {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Self {
        io.wait_ms(SETTLE_MS);
        for (register, value) in [
            (0x508, LCD_SCLK.psel()),
            (0x50c, LCD_SI.psel()),
            (0x510, DISCONNECTED),
            (0x524, FREQUENCY),
            (0x554, 0), // mode 0, MSB first
            (0x538, 0), // receive nothing
        ] {
            io.write(SPIM + register, value);
        }
        Self { io, stalled: false, com: true }
    }

    /// Clear the pixels an earlier program left, then release SPIM2.
    ///
    /// # Safety
    ///
    /// As for [`Self::claim`], which an app may then call again.
    pub unsafe fn clear_before_handoff() -> Result<(), Error> {
        Self::configure(Io::default()).scrub().map(drop)
    }

    pub(crate) fn scrub(mut self) -> Result<Self, Error> {
        clear_memory(&mut self)?;
        for register in [0x508, 0x50c] {
            self.io.write(SPIM + register, DISCONNECTED);
        }
        for register in [END, STOPPED, SPIM + 0x544, SPIM + 0x548] {
            self.io.write(register, 0);
        }
        Ok(self)
    }
}

impl Panel for Lcd {
    type Error = Error;

    fn select(&mut self, high: bool) {
        set(&mut self.io, LCD_SCS, high);
    }

    fn display(&mut self, on: bool) {
        set(&mut self.io, LCD_DISP, on);
    }

    fn await_com_rise(&mut self) -> bool {
        let timeout = if self.com { HELD_US } else { COM_TIMEOUT_US };
        let mut before = true;
        for poll in 0..timeout / u32::from(COM_POLL_US) {
            let now = is_high(&self.io, COM_SENSE);
            if now && !before {
                let ran = self.com && poll < COM_STOPPED_US / u32::from(COM_POLL_US);
                self.com = true;
                self.io.wait_us(LEAD_US);
                return ran;
            }
            before = now;
            self.io.wait_us(COM_POLL_US);
        }
        self.com = false;
        true
    }

    fn com(&mut self) -> bool {
        is_high(&self.io, COM_SENSE)
    }

    fn delay_us(&mut self, micros: u16) {
        self.io.wait_us(micros);
    }

    fn write(&mut self, bytes: &[u8]) -> Result<(), Error> {
        if self.stalled {
            return Err(Error::Stalled);
        }
        if bytes.len() > MAX_WRITE {
            return Err(Error::Invalid);
        }
        let io = &mut self.io;
        let address = io.stage_lcd(bytes);
        io.write(SPIM + 0x544, address);
        io.write(SPIM + 0x548, bytes.len() as u32);
        io.write(END, 0);
        io.write(STOPPED, 0);
        io.write(ENABLE, 7);
        io.write(START, 1);
        let done = event(io, END, 10 * MAX_POLLS);
        if !done {
            io.write(STOP, 1);
            if !event(io, STOPPED, MAX_POLLS) {
                self.stalled = true;
                return Err(Error::Stalled);
            }
        }
        io.write(ENABLE, 0);
        if !done || io.read(SENT) != bytes.len() as u32 {
            return Err(Error::Transfer);
        }
        Ok(())
    }
}
