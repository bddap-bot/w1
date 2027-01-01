//! Recovery entry, first activation and the separate factory wipe.
//!
//! The recessed recovery button cuts the processor's power, which no app can
//! prevent. Releasing it with KEY1 held asks for recovery.
use crate::{
    adapter::{key_levels, on_crystal, prepare_rtc, MAX_POLLS},
    power::lost_supply,
    Error, Io,
};
use w1_bsp::buttons::DEBOUNCE_MS;

const RTC1: u32 = 0x4001_1000;
const COUNTER: u32 = RTC1 + 0x504;
const PRESCALER: u32 = RTC1 + 0x508;
const HZ: u32 = 1024;
const DIVIDER: u32 = 32768 / HZ - 1;
// The first tick may follow a GPIO transition almost immediately.
const QUIET: u32 = (DEBOUNCE_MS * HZ).div_ceil(1000) + 1;
const ENTRY: [bool; 3] = [true, false, false];
const CHORD: [bool; 3] = [true, false, true];
const UP: [bool; 3] = [false; 3];
/// How long KEY1 must stay down after power-up. A flat pack can also cut the
/// supply while someone taps that key.
const HOLD_MS: u16 = 1000;

/// A request to bypass the app. Never sufficient to erase it.
pub struct RecoveryKeys(Io);

impl RecoveryKeys {
    /// Accept a power-up with KEY1 alone held for a second. Any other reset,
    /// and any power-up without the key, is an ordinary boot.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`] and before anything else has
    /// written RESETREAS. Owns RTC1.
    pub unsafe fn sample() -> Option<Self> {
        Self::latch(Io::default())
    }

    pub(super) fn latch(mut io: Io) -> Option<Self> {
        let held = lost_supply(&io)
            && (0..HOLD_MS / 10).all(|_| {
                let down = key_levels(&io) == ENTRY;
                io.wait_ms(10);
                down
            });
        held.then_some(Self(io))
    }

    /// A watch without an owner needs a fresh press of KEY1 for a full
    /// second after a stable release. This gesture can never produce a wipe duration.
    pub fn wait_for_activation(mut self) -> Result<bool, Error> {
        Self::measure(&mut self.0, Gesture::Activate).map(|held| held.is_some())
    }

    /// Only after entering recovery, wait up to 15 nominal seconds for a
    /// new wipe gesture. Return measured milliseconds for the recovery
    /// policy only after final release. Stay in recovery on None or error.
    pub fn wait_for_wipe(mut self) -> Result<Option<u32>, Error> {
        Self::measure(&mut self.0, Gesture::Wipe)
    }

    pub(super) fn measure(io: &mut Io, gesture: Gesture) -> Result<Option<u32>, Error> {
        prepare_rtc(io, RTC1)?;
        io.write(PRESCALER, DIVIDER);
        if io.read(PRESCALER) != DIVIDER {
            return Err(Error::Tick);
        }
        io.write(RTC1, 1);
        let result = poll(io, gesture);
        io.write(RTC1 + 4, 1);
        result
    }
}

pub(super) enum Gesture {
    Activate,
    Wipe,
}

enum Stage {
    Release,
    Ready,
    Pair(u32),
    Holding(u32),
    Finish(u32),
}

fn poll(io: &Io, gesture: Gesture) -> Result<Option<u32>, Error> {
    use Stage::*;
    let (target, hold) = match gesture {
        Gesture::Activate => (ENTRY, HZ),
        Gesture::Wipe => (CHORD, 5 * HZ),
    };
    let start = io.read(COUNTER);
    let mut last = start;
    let mut remaining = MAX_POLLS;
    let mut keys = ENTRY;
    let mut changed = start;
    let mut stage = Release;
    loop {
        let now = io.read(COUNTER);
        if !on_crystal(io) {
            return Err(Error::Clock);
        }
        // A fresh 24-bit RTC cannot wrap in this window. Reject lost
        // samples and stopped clocks instead of crediting unseen time.
        if now >= 1 << 24 || now < last || now - last > 4 || remaining == 0 {
            return Err(Error::Tick);
        }
        if now - start >= 15 * HZ {
            return Ok(None);
        }
        if now != last {
            remaining = MAX_POLLS;
            last = now;
        }
        remaining -= 1;

        let raw = key_levels(io);
        if raw != keys {
            keys = raw;
            changed = now;
        }
        let quiet = now - changed >= QUIET;
        let forbidden = keys[1] || keys[2] && target == ENTRY;
        stage = match stage {
            Release if keys == UP && quiet => Ready,
            Release if keys != ENTRY && keys != UP => return Ok(None),
            Ready | Pair(_) | Holding(_) | Finish(_) if forbidden => return Ok(None),
            Ready if keys != UP => Pair(now),
            Pair(first) if now - first > HZ / 2 => return Ok(None),
            Pair(_) if keys == target && quiet => Holding(now),
            // Do not debounce away a break in the measured hold.
            Holding(_) if keys != target => return Ok(None),
            Holding(since) if now - since > hold => Finish((now - since - 1) * 1000 / HZ),
            Finish(ms) if keys == UP && quiet => return Ok(Some(ms)),
            _ => continue,
        };
    }
}
