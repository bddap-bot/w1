//! The sounder between BUZZ_A and BUZZ_B, driven in opposition by PWM3.
use crate::{
    pwm::{high, Wave, CLOCK_HZ},
    Error, Io,
};
use w1_bsp::{
    pins::{BUZZ_A, BUZZ_B},
    sound::{self, Output, Step, HZ},
};

/// One cycle of the tone in steps of 31.25 µs. One step per cycle would take
/// 250 µs to fall silent when the supply fails.
pub(crate) const STEPS: usize = 8;
const TOP: u16 = (CLOCK_HZ / HZ / STEPS as u32) as u16;
const A: [u16; 2] = [high(TOP), high(0)];
const B: [u16; 2] = [high(0), high(TOP)];
const CYCLE: [[u16; 2]; STEPS] = [A, A, A, A, B, B, B, B];

/// The piezo sounder. A tone falls silent by itself after 32 s.
pub struct Sounder {
    pub(crate) io: Io,
    wave: Wave,
}

impl Sounder {
    /// Take the sounder, silent.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`]. Owns PWM3.
    pub unsafe fn claim() -> Self {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Self {
        let wave = Wave::new(&mut io, 0x4002_d000, 0, TOP, &CYCLE, [Some(BUZZ_A), Some(BUZZ_B)]);
        Self { io, wave }
    }

    /// Play a short alert. See [`sound::play`] for its limits.
    pub fn play(&mut self, pattern: &[Step]) -> Result<(), sound::Error<Error>> {
        sound::play(self, pattern)
    }
}

impl Output for Sounder {
    type Error = Error;

    fn tone(&mut self, on: bool) -> Result<(), Error> {
        self.wave.set(&mut self.io, on)
    }

    fn wait_ms(&mut self, ms: u16) {
        self.io.wait_ms(ms);
    }
}
