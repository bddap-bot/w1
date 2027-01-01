//! The sounder between BUZZ_A and BUZZ_B, driven in opposition by PWM3.
use crate::{pwm::Wave, Error, Io};
use w1_bsp::{
    pins::{BUZZ_A, BUZZ_B},
    sound::{self, Output, Step, HZ},
};

/// The piezo sounder.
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
        let wave = Wave::new(&mut io, 0x4002_d000, 0, HZ, 50, [Some(BUZZ_A), Some(BUZZ_B)]);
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
