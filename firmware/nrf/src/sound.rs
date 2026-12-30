//! Short hardware-timed alerts using PWM3 sequence 0.
use super::adapter::{config, event, output, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{pins::BUZZ, sound};

const PWM: u32 = 0x4002_d000;
const STOPPED: u32 = PWM + 0x104;
const STARTED: u32 = PWM + 0x108;
const END: u32 = PWM + 0x110;
const ENABLE: u32 = PWM + 0x500;
const PSEL: u32 = PWM + 0x560;
const TOP: u32 = 16_000_000 / sound::HZ;
const LOW: u16 = 1 << 15; // FallingEdge, compare = 0
const _: () = assert!(BUZZ.psel() == 27);

pub(super) fn samples(levels: &[bool]) -> impl Iterator<Item = u16> + '_ {
    // SEQEND fires when the final sample takes effect. End on a separate
    // low sample so STOP cannot truncate the last millisecond of tone.
    levels
        .iter()
        .map(|&on| if on { LOW | (TOP / 2) as u16 } else { LOW })
        .chain(core::iter::once(LOW))
}

/// The PWM sequence did not complete normally.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum SoundError {
    /// Stale event before start, incomplete sequence or timeout with confirmed stop.
    Transfer,
    /// STOP unconfirmed. The PWM and its DMA buffer are reserved until reset.
    Stalled,
}

/// Exclusive D2 piezo output on PWM3.
pub struct Sounder(pub(super) Driver);

pub(super) struct Driver {
    pub(super) io: Io,
    stalled: bool,
}

impl Sounder {
    /// Claim BUZZ and its waveform generator.
    ///
    /// # Safety
    ///
    /// Call once on a cold nRF52840 D2 after boot GPIO initialization.
    /// Reserve P0.27, reset-state PWM3 and its static DMA buffer exclusively
    /// until reset. No interrupts, PPI or concurrent code may touch them.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Self {
        Self::configure(Io)
    }

    pub(super) fn configure(mut io: Io) -> Self {
        output(&mut io, BUZZ, false);
        io.write(config(BUZZ), 0x303); // H0H1 drive, input disconnected
        Self(Driver { io, stalled: false })
    }

    /// Play a short alert synchronously. See [`sound::play`] for limits.
    pub fn play(&mut self, pattern: &[sound::Step]) -> Result<(), sound::Error<SoundError>> {
        if self.0.stalled {
            return Err(sound::Error::Output(SoundError::Stalled));
        }
        sound::play(&mut self.0, pattern)
    }
}

impl sound::Output for Driver {
    type Error = SoundError;

    fn idle(&mut self) {
        // GPIO OUT stays low for the lifetime of this claim.
        self.io.write(ENABLE, 0);
        self.io.write(PSEL, 1 << 31);
    }

    fn play_ms(&mut self, levels: &[bool]) -> Result<(), SoundError> {
        let io = &mut self.io;
        for address in [STARTED, END, STOPPED] {
            io.write(address, 0);
            if io.read(address) != 0 {
                return Err(SoundError::Transfer);
            }
        }
        let ptr = io.stage_sound(levels);
        io.write(PSEL, BUZZ.psel());
        io.write(PWM + 0x504, 0); // count up
        io.write(PWM + 0x508, TOP);
        io.write(PWM + 0x50c, 0); // 16 MHz
        io.write(PWM + 0x510, 0); // common, automatic refresh
        io.write(PWM + 0x514, 0); // one sequence
        io.write(PWM + 0x520, ptr);
        io.write(PWM + 0x524, levels.len() as u32 + 1); // halfwords
        io.write(PWM + 0x528, sound::HZ / 1000 - 1); // four periods per ms
        io.write(PWM + 0x52c, 0);
        io.write(PWM + 0x200, 1); // SEQEND0 -> STOP
        io.write(ENABLE, 1);
        io.write(PWM + 8, 1); // SEQSTART0

        // At most one poll per CPU cycle at 64 MHz, plus startup and tail.
        let polls = MAX_POLLS * (levels.len() as u32 + 2);
        if !event(io, STOPPED, polls) {
            io.write(PWM + 4, 1);
            if !event(io, STOPPED, MAX_POLLS) {
                self.stalled = true;
                return Err(SoundError::Stalled);
            }
            return Err(SoundError::Transfer);
        }
        if io.read(STARTED) != 1 || io.read(END) != 1 {
            return Err(SoundError::Transfer);
        }
        Ok(())
    }
}
