//! Reset-time recovery entry, local first activation and a separate factory wipe.
use super::adapter::{key_inputs, key_levels, prepare_rtc, Error, CLOCK, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{buttons::DEBOUNCE_MS, pins::RESET};

const RTC1: u32 = 0x4001_1000;
const COUNTER: u32 = RTC1 + 0x504;
const PRESCALER: u32 = RTC1 + 0x508;
const HZ: u32 = 1024;
const DIVIDER: u32 = 32768 / HZ - 1;
// The first tick may follow a GPIO transition almost immediately.
const QUIET: u32 = (DEBOUNCE_MS * HZ).div_ceil(1000) + 1;
const CENTER: [bool; 3] = [false, true, false];
const OUTER: [bool; 3] = [true, false, true];
const UP: [bool; 3] = [false; 3];

/// Check that both UICR reset selections route the D2 reset switch.
///
/// # Safety
///
/// Use only on an nRF52840 with readable UICR and no concurrent writes.
#[cfg(not(test))]
pub unsafe fn reset_routed() -> bool {
    routed(&Io)
}

pub(super) fn routed(io: &Io) -> bool {
    let reset = io.read(0x1000_1200);
    reset == io.read(0x1000_1204) && reset & 0x8000_003f == RESET.psel()
}

/// A center-key request to bypass the app. Never sufficient to erase it.
pub struct RecoveryKeys(Io);

impl RecoveryKeys {
    /// Latch KEY2 alone at reset. The presence of this token requests recovery.
    ///
    /// # Safety
    ///
    /// Call once on a cold nRF52840 D2, before starting an app or radio.
    /// Reserve the three key pins and reset-state RTC1 until this token is
    /// consumed or dropped. Own LFCLK startup while measuring either gesture. Keep
    /// interrupts masked and exclude other tasks and PPI triggers throughout.
    #[cfg(not(test))]
    pub unsafe fn sample() -> Option<Self> {
        Self::latch(Io)
    }

    pub(super) fn latch(mut io: Io) -> Option<Self> {
        key_inputs(&mut io);
        io.wait_us(2);
        (key_levels(&io) == CENTER).then_some(Self(io))
    }

    /// Unowned watches require a fresh center press for a full second
    /// after stable release. This gesture can never produce a wipe duration.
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
    Entry,
    Release,
    Ready,
    Pair(u32),
    Holding(u32),
    Finish(u32),
}

fn poll(io: &Io, gesture: Gesture) -> Result<Option<u32>, Error> {
    use Stage::*;
    let (target, hold) = match gesture {
        Gesture::Activate => (CENTER, HZ),
        Gesture::Wipe => (OUTER, 5 * HZ),
    };
    let start = io.read(COUNTER);
    let mut last = start;
    let mut remaining = MAX_POLLS;
    let mut keys = CENTER;
    let mut changed = start;
    let mut stage = Entry;
    loop {
        let now = io.read(COUNTER);
        if io.read(CLOCK + 0x418) & 0x10003 != 0x10001 {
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
        let forbidden = if target == CENTER {
            keys[0] || keys[2]
        } else {
            keys[1]
        };
        stage = match stage {
            Entry if keys != CENTER => return Ok(None),
            Entry if quiet => Release,
            Release if keys == UP && quiet => Ready,
            Release if keys != CENTER && keys != UP => return Ok(None),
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
