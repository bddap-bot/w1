//! Short, fixed-pitch alerts on the piezo, driven by two complementary pins.
//!
//! ```
//! use w1_bsp::sound::{play, Error, Output, Step::*};
//!
//! fn alert<O: Output>(out: &mut O) -> Result<(), Error<O::Error>> {
//!     play(out, &[Tone(40), Rest(30), Tone(40)])
//! }
//! ```

/// Nominal square-wave frequency, the resonance of the PKMCS0909E.
pub const HZ: u32 = 4_000;
/// Maximum duration of one blocking request, including rests.
pub const MAX_MS: u16 = 250;

/// One interval in milliseconds.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Step {
    /// Drive the piezo at [`HZ`].
    Tone(u16),
    /// Hold both pins low.
    Rest(u16),
}

/// Driver for the sounder.
pub trait Output {
    /// Hardware or timeout failure.
    type Error;
    /// Start the [`HZ`] square wave, or return both pins to low.
    fn tone(&mut self, on: bool) -> Result<(), Self::Error>;
    /// Wait at least this long.
    fn wait_ms(&mut self, ms: u16);
}

/// A pattern was rejected or playback failed.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// Zero-length interval or a total duration over [`MAX_MS`].
    Duration,
    /// Driver failed during playback.
    Output(E),
}

/// Play a pattern after checking all of it. Ends silent, also on an error.
pub fn play<O: Output>(out: &mut O, pattern: &[Step]) -> Result<(), Error<O::Error>> {
    let mut total = 0;
    for step in pattern {
        let (Step::Tone(ms) | Step::Rest(ms)) = *step;
        if ms == 0 || ms > MAX_MS - total {
            return Err(Error::Duration);
        }
        total += ms;
    }
    let result = pattern.iter().try_for_each(|step| {
        let (on, ms) = match *step {
            Step::Tone(ms) => (true, ms),
            Step::Rest(ms) => (false, ms),
        };
        out.tone(on)?;
        out.wait_ms(ms);
        Ok(())
    });
    let silent = out.tone(false);
    result.and(silent).map_err(Error::Output)
}

#[cfg(test)]
mod tests {
    extern crate std;
    use super::{Step::*, *};
    use std::{vec, vec::Vec};

    #[derive(Default)]
    struct Probe {
        played: Vec<(bool, u16)>,
        fail: bool,
    }

    impl Output for Probe {
        type Error = ();

        fn tone(&mut self, on: bool) -> Result<(), ()> {
            self.played.push((on, 0));
            if self.fail && on { Err(()) } else { Ok(()) }
        }

        fn wait_ms(&mut self, ms: u16) {
            self.played.last_mut().unwrap().1 += ms;
        }
    }

    #[test]
    fn a_bad_pattern_makes_no_sound() {
        for last in [Rest(0), Tone(0), Rest(250), Tone(u16::MAX)] {
            let mut probe = Probe::default();
            assert_eq!(play(&mut probe, &[Tone(1), last]), Err(Error::Duration));
            assert_eq!(probe.played, []);
        }
    }

    #[test]
    fn a_pattern_ends_silent_even_after_an_error() {
        let mut probe = Probe::default();
        assert_eq!(play(&mut probe, &[Tone(200), Rest(30), Tone(20)]), Ok(()));
        assert_eq!(probe.played, [(true, 200), (false, 30), (true, 20), (false, 0)]);
        let mut probe = Probe { fail: true, ..Probe::default() };
        assert_eq!(play(&mut probe, &[Tone(5)]), Err(Error::Output(())));
        assert_eq!(probe.played, vec![(true, 0), (false, 0)]);
    }
}
