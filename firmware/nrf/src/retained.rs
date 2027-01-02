//! The loader and slot clock share four words across powered resets.
//! Only the tagged time is re-created after the SRAM scrub at dispatch.
use crate::{
    ticker::{elapsed, HZ},
    Io, Ticker,
};

const TIME: u32 = 0x2002_fff0;
const VERSION: u32 = TIME + 4;
const VECTORS: u32 = TIME + 8;
const HEALTH: u32 = TIME + 12;
const OK: u32 = 0x5741_5443;
const TAG: u32 = 0x5700_0000;
const DAY: u32 = 86400 * HZ;
const CAUSE: u32 = 0x4000_0400;

/// Take a report only on a watchdog reset. Call after checking recovery keys.
/// Returns the application's vector address and signed version.
///
/// # Safety
/// Exclusive loader startup with the image.x reservation and an idle watchdog.
pub unsafe fn resume() -> Option<(u32, u32)> {
    let mut io = Io::default();
    let cause = io.read(CAUSE);
    io.write(CAUSE, cause);
    let healthy = io.read(HEALTH) == OK;
    io.write(HEALTH, 0);
    // A soft reset or lockup may leave WDT running. Its later reset
    // adds DOG to the first cause. Keep time but distrust the report.
    if cause == 0 || cause & !0xe != 0 {
        io.write(TIME, 0);
    }
    (cause == 2 && healthy).then(|| (io.read(VECTORS), io.read(VERSION)))
}

/// Sanitized input to handoff.s. Return zero for unset or corrupt time.
///
/// # Safety
/// Requires exclusive use of the image.x reservation.
pub unsafe fn handoff() -> u32 {
    let word = Io::default().read(TIME);
    if (TAG..TAG + DAY).contains(&word) {
        word
    } else {
        0
    }
}

pub(crate) fn save(day: u32) {
    Io::default().write(TIME, TAG + day % DAY);
}

/// Carry wall time through discovery, flash stalls and reconnects.
pub struct UploadClock {
    previous: u32,
}

impl UploadClock {
    /// Start accounting from the start of RTC2.
    ///
    /// # Safety
    /// Reserve the image.x words exclusively for this clock until dropped.
    pub unsafe fn start() -> Self {
        Self { previous: 0 }
    }

    /// Sample at least once per RTC2 wrap. A signed setting takes effect now.
    pub fn sample(&mut self, ticker: &Ticker, setting: Option<u32>) {
        let now = ticker.now();
        if let Some(seconds) = setting {
            save(seconds % 86400 * HZ);
        } else if let Some(day) = unsafe { handoff() }.checked_sub(TAG) {
            save(day + elapsed(now, self.previous));
        }
        self.previous = now;
    }
}

#[cfg(any(test, feature = "clock"))]
pub(crate) fn day() -> u32 {
    unsafe { handoff() }.saturating_sub(TAG)
}

/// Publish last, after observing the app's progress under its trial watchdog.
/// The loader checks both fields against flash and re-verifies the image.
#[cfg(any(test, feature = "clock"))]
pub(crate) fn healthy(vectors: u32) {
    if matches!(vectors, 0x40200 | 0x90200) {
        let mut io = Io::default();
        let version = io.read(vectors - 512 + 76);
        io.write(VERSION, version);
        io.write(VECTORS, vectors);
        io.write(HEALTH, OK);
    }
}
