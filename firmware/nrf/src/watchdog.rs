//! One non-renewing trial window. See the nRF52840 PS, WDT and POWER.
use super::adapter::{event, start_lfxo, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;

const WDT: u32 = 0x4001_0000;
const RUNSTATUS: u32 = WDT + 0x400;
const CRV: u32 = WDT + 0x504;
const RREN: u32 = WDT + 0x508;
const CONFIG: u32 = WDT + 0x50c;
const RELOAD: u32 = 4 * 32_768 - 1;

/// The loader must not jump to a trial after any of these errors.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum WatchdogError {
    /// The external 32.768 kHz clock required by the LCD is unavailable.
    Clock,
    /// The timer did not accept the four-second, run-in-sleep configuration.
    Configuration,
    /// START did not produce a running counter within the polling limit.
    Start,
}

/// Exclusive access to an idle watchdog for a single trial dispatch.
pub struct TrialWatchdog(Io);

impl TrialWatchdog {
    /// Check before accessing flash. A soft or lockup reset can leave WDT
    /// running with an unknown remaining time. In that case wait for reset.
    ///
    /// # Safety
    ///
    /// Call once from nRF52840 loader startup, with exclusive WDT
    /// access and no competing tasks, interrupts, PPI triggers or reloads.
    /// Retain that access until the token is consumed or dropped. Reserve
    /// LFCLK startup for `arm` while it runs. Sequential use by recovery
    /// keys or the LCD may leave the same external crystal running.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Option<Self> {
        Self::idle(Io)
    }

    pub(super) fn idle(io: Io) -> Option<Self> {
        (io.read(RUNSTATUS) & 1 == 0).then_some(Self(io))
    }

    /// Arm immediately after spending the trial and before switching VTOR.
    /// WFI keeps counting. The debugger may halt the counter. No feed API.
    pub fn arm(self) -> Result<(), WatchdogError> {
        let Self(mut io) = self;
        start_lfxo(&mut io).map_err(|_| WatchdogError::Clock)?;
        io.write(CRV, RELOAD);
        io.write(RREN, 1);
        io.write(CONFIG, 1);
        if io.read(CRV) != RELOAD || io.read(RREN) != 1 || io.read(CONFIG) != 1 {
            return Err(WatchdogError::Configuration);
        }
        io.write(WDT, 1);
        if !event(&io, RUNSTATUS, MAX_POLLS) {
            return Err(WatchdogError::Start);
        }
        Ok(())
    }
}
