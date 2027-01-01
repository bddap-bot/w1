//! The microphone on PDM, recorded at 16 kHz.
use crate::{
    adapter::{event, set, MAX_POLLS},
    Error, Io,
};
use w1_bsp::pins::{MIC_CLK, MIC_DATA, MIC_EN};

const PDM: u32 = 0x4001_d000;
const STARTED: u32 = PDM + 0x100;
const STOPPED: u32 = PDM + 0x104;
const END: u32 = PDM + 0x108;
const PTR: u32 = PDM + 0x560;

/// Time for the supply of the microphone and its clock buffer to rise.
const SUPPLY_MS: u16 = 1;

/// Samples in a recording, 64 ms.
pub const SAMPLES: usize = 1024;

/// The digital microphone.
pub struct Microphone {
    pub(crate) io: Io,
    stalled: bool,
}

impl Microphone {
    /// Take the microphone, without power.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`]. Owns PDM.
    pub unsafe fn claim() -> Self {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Self {
        for (register, value) in [
            (0x504, 0x0a00_0000), // 1.28 MHz
            (0x520, 1),           // ÷ 80
            // The T3902 drives its SELECT low channel after a falling clock
            // edge, so the rising edge samples it.
            (0x508, 1 << 1 | 1),
            (0x518, 0x28),
            (0x51c, 0x28),
            (0x540, MIC_CLK.psel()),
            (0x544, MIC_DATA.psel()),
            (0x564, SAMPLES as u32),
        ] {
            io.write(PDM + register, value);
        }
        Self { io, stalled: false }
    }

    /// Start recording. The first block covers the microphone's wake-up and
    /// is dropped, so a recording takes 128 ms.
    pub fn start(&mut self) -> Result<(), Error> {
        if self.stalled {
            return Err(Error::Stalled);
        }
        let io = &mut self.io;
        let [warm_up, recording] = io.audio();
        for register in [STARTED, STOPPED, END] {
            io.write(register, 0);
        }
        // A clock before the supply would feed the parts through their inputs.
        set(io, MIC_EN, true);
        io.wait_ms(SUPPLY_MS);
        io.write(PTR, warm_up);
        io.write(PDM + 0x500, 1);
        io.write(PDM, 1);
        if !event(io, STARTED, MAX_POLLS) {
            return self.stop().and(Err(Error::Transfer));
        }
        io.write(PTR, recording);
        Ok(())
    }

    /// Wait for the recording begun by [`Self::start`].
    pub fn finish(&mut self) -> Result<&[i16; SAMPLES], Error> {
        let io = &mut self.io;
        let mut done = true;
        for block in 0..2 {
            done &= event(io, END, 200 * MAX_POLLS);
            io.write(END, 0);
            if block == 0 {
                // The peripheral has moved on to the recording. Send what
                // follows it to the block that is dropped.
                let [warm_up, _] = io.audio();
                io.write(PTR, warm_up);
            }
        }
        self.stop()?;
        if !done {
            return Err(Error::Transfer);
        }
        Ok(self.io.recording())
    }

    fn stop(&mut self) -> Result<(), Error> {
        self.io.write(PDM + 0x004, 1);
        if !event(&self.io, STOPPED, 10 * MAX_POLLS) {
            self.stalled = true;
            return Err(Error::Stalled);
        }
        // The pins return to their low GPIO latches.
        self.io.write(PDM + 0x500, 0);
        set(&mut self.io, MIC_EN, false);
        Ok(())
    }
}
