//! Short, fixed-pitch alerts on the D2 piezo.
//!
//! ```
//! use w1_bsp::sound::{play, Error, Output, Step::*};
//!
//! fn alert<O: Output>(out: &mut O) -> Result<(), Error<O::Error>> {
//!     play(out, &[Tone(40), Rest(30), Tone(40)])
//! }
//! ```

/// Nominal square-wave frequency at 50% duty for BZ1.
pub const HZ: u32 = 4_000;
/// Maximum duration of one blocking request, including rests.
pub const MAX_MS: usize = 250;

/// One interval in milliseconds.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Step {
    /// Drive the piezo at [`HZ`].
    Tone(u16),
    /// Hold BUZZ low.
    Rest(u16),
}

/// Exclusive, blocking driver for BUZZ.
pub trait Output {
    /// Hardware or timeout failure.
    type Error;
    /// Stop driving any waveform and return BUZZ to low.
    fn idle(&mut self);
    /// Play one millisecond per entry. True means a [`HZ`] square wave at
    /// 50% duty, false means low. Bound the wait even on hardware failure.
    fn play_ms(&mut self, levels: &[bool]) -> Result<(), Self::Error>;
}

/// A pattern was rejected or playback failed.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Error<E> {
    /// Zero-length interval or a total duration over [`MAX_MS`].
    Duration,
    /// Driver failed during playback.
    Output(E),
}

/// Validate the entire pattern before starting a tone. Request low idle on
/// every return path. An empty slice just requests idle.
pub fn play<O: Output>(out: &mut O, pattern: &[Step]) -> Result<(), Error<O::Error>> {
    out.idle();
    if pattern.is_empty() {
        return Ok(());
    }
    let mut levels = [false; MAX_MS];
    let mut len = 0;
    for &step in pattern {
        let (ms, on) = match step {
            Step::Tone(ms) => (usize::from(ms), true),
            Step::Rest(ms) => (usize::from(ms), false),
        };
        if ms == 0 || ms > MAX_MS - len {
            return Err(Error::Duration);
        }
        levels[len..len + ms].fill(on);
        len += ms;
    }
    let result = out.play_ms(&levels[..len]);
    out.idle();
    result.map_err(Error::Output)
}

#[cfg(test)]
mod tests {
    use super::{Step::*, *};

    #[derive(Default)]
    struct Probe {
        low: bool,
        fail: bool,
        count: usize,
    }

    impl Output for Probe {
        type Error = ();

        fn idle(&mut self) {
            self.low = true;
        }

        fn play_ms(&mut self, levels: &[bool]) -> Result<(), ()> {
            assert!(self.low);
            self.low = false;
            self.count += 1;
            assert_eq!(levels, [true; MAX_MS]);
            if self.fail {
                Err(())
            } else {
                Ok(())
            }
        }
    }

    #[test]
    fn invalid_suffix_never_starts_a_tone() {
        let mut probe = Probe::default();
        for last in [Rest(0), Tone(0), Rest(250), Tone(u16::MAX)] {
            probe.low = false;
            assert_eq!(play(&mut probe, &[Tone(1), last]), Err(Error::Duration));
            assert!(probe.low);
        }
        probe.low = false;
        assert_eq!(play(&mut probe, &[]), Ok(()));
        assert!(probe.low);
        assert_eq!(probe.count, 0);
    }

    #[test]
    fn full_duration_returns_to_idle_even_on_error() {
        let mut probe = Probe::default();
        let pattern = [Tone(249), Tone(1)];
        assert_eq!(play(&mut probe, &pattern), Ok(()));
        assert!(probe.low);
        probe.fail = true;
        assert_eq!(play(&mut probe, &pattern), Err(Error::Output(())));
        assert!(probe.low);
        assert_eq!(probe.count, 2);
    }
}
