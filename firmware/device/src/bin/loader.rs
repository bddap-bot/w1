//! The resident loader: recovery gestures, enrollment, trial boots and wipes.
//! Built for the simulators with a fixture in place of Bluetooth, or for a
//! board with a polling BLE peripheral.
#![no_std]
#![no_main]

use w1_bsp::{display::Display, qr};
use w1_device::{command, permitted, serve, status, stop, write_power};
use w1_nvm::LoaderFlash;
use w1_recovery::{boot_if, enroll, request_wipe, Action, Confirmation, Error};

fn startup_fault(code: u32, fault: w1_nrf::Error) {
    status(2, code);
    if write_power() {
        // SAFETY: terminal path. No live key token, no other LED owner and
        // no application dispatch before reset.
        unsafe { w1_nrf::Controls::claim() }.signal_fault(fault);
    }
}

fn run() -> Result<(), Error> {
    if !permitted() {
        return Err(Error::Flash);
    }
    // SAFETY: processor reset with masked interrupts, exclusive GPIO,
    // reset peripherals and no active DMA. GPIO itself may be retained.
    // Restore idle levels even on early exits and before any flash work.
    unsafe { w1_nrf::reset_pins() };
    // Consume the command once. A watchdog reset may retain the simulator's
    // mailbox, but must boot normally instead of replaying an upload.
    let command = command();
    // A prior trial may have requested a soft reset. Its watchdog can
    // still be counting. Do not start an erase or accept a confirmation.
    let watchdog = unsafe { w1_nrf::TrialWatchdog::claim() }.ok_or(Error::Flash)?;
    if !write_power() {
        return Err(Error::Flash);
    }
    // SAFETY: cold reset. The loader alone owns KEY1..3 and RTC1.
    // A physical request takes priority over stale commands or incoming data.
    let keys = unsafe { w1_nrf::RecoveryKeys::sample() };
    // SAFETY: keys have read RESETREAS. The watchdog is idle and
    // startup has preserved the reserved words outside .bss.
    #[cfg(not(feature = "sim"))]
    let report = unsafe { w1_nrf::retained::resume() };
    let mut flash = unsafe { w1_nvm::claim(write_power)? };
    // A committed wipe also outranks a retained upload or health report.
    // Check keys first so a damaged intent can still be physically replaced.
    if keys.is_none() {
        #[cfg(not(feature = "sim"))]
        if let Some((vectors, version)) = report {
            use w1_recovery::Slot;
            if let Some(slot) = [Slot::A, Slot::B]
                .into_iter()
                .find(|s| s.vectors() == vectors)
            {
                // Invalid reports or bad images fall through to rollback.
                if w1_recovery::confirm(&mut flash, slot, version) == Err(Error::Flash) {
                    return Err(Error::Flash);
                }
            }
        }
        #[cfg(feature = "sim")]
        let served = serve(&mut flash, command)?;
        // SAFETY: exclusive startup before dispatch, no DMA, RTC2, radio,
        // TIMER0, PPI or RNG user. Interrupts remain masked.
        #[cfg(not(feature = "sim"))]
        let served = unsafe { serve(&mut flash, command)? };
        if served {
            return Ok(());
        }
    }
    // An empty journal is not permission to enroll on incidental power.
    let mut scrub_fault = None;
    match boot_if(&mut flash, keys.is_some(), || {
        // SAFETY: cold boot, stable rails, no other LCD owner.
        // A failed transfer blocks dispatch until reset, preserving DMA RAM.
        scrub_fault = unsafe { w1_nrf::Lcd::clear_before_handoff() }.err();
        scrub_fault.is_none()
    })? {
        Action::Boot(app) => {
            if keys.is_some() {
                return Err(Error::Format);
            }
            // All loader writes, including the trial marker, have finished.
            // Discard the adapter and verify protection before arming the WDT.
            if flash.protect_for_app().is_err() {
                status(2, 0xeb);
                return Ok(());
            }
            if !write_power() {
                return Err(Error::Flash);
            }
            if app.trial {
                if let Err(error) = watchdog.arm() {
                    if error == w1_nrf::WatchdogError::Clock {
                        startup_fault(0xef, w1_nrf::Error::Clock);
                    } else {
                        status(2, 0xef);
                    }
                    return Ok(());
                }
            }
            if !write_power() {
                return Err(Error::Flash);
            }
            w1_nrf::close_debug_port();
            status(2, if app.trial { 2 } else { 7 });
            status(6, app.version);
            status(7, app.slot.vectors());
            #[cfg(feature = "sim")]
            let time = 0;
            #[cfg(not(feature = "sim"))]
            // SAFETY: this path has exclusive use of the reservation.
            let time = unsafe { w1_nrf::retained::handoff() };
            // SAFETY: boot validated the vectors. IRQs remain masked, no
            // DMA or other bus master touches SRAM, and the simulator has
            // no NMI source. The last block destroys its own stack and
            // never returns. Nothing may run from RAM during this transfer.
            unsafe {
                core::arch::asm!(
                    include_str!("../handoff.s"),
                    in("r0") app.sp,
                    in("r1") app.pc,
                    in("r2") app.slot.vectors(),
                    in("r12") time,
                    options(noreturn)
                )
            }
        }
        Action::Recover => {
            let Some(keys) = keys else {
                if let Some(fault) = scrub_fault {
                    startup_fault(1, fault);
                } else {
                    status(2, 1);
                    #[cfg(not(feature = "sim"))]
                    {
                        // SAFETY: owned watch without a bootable app. No RTC2,
                        // radio, TIMER0, PPI or RNG user before dispatch.
                        let ticker =
                            unsafe { w1_nrf::Ticker::claim() }.map_err(|_| Error::Flash)?;
                        return unsafe { w1_device::listen(&mut flash, ticker, false) };
                    }
                }
                return Ok(());
            };
            drop(watchdog);
            let held = match keys.wait_for_wipe() {
                Ok(held) => held,
                Err(fault) => {
                    startup_fault(0xec, fault);
                    return Ok(());
                }
            };
            let Some(token) = held.and_then(|ms| Confirmation::from_hold(true, ms)) else {
                status(2, 1);
                #[cfg(feature = "sim")]
                return Ok(());
                #[cfg(not(feature = "sim"))]
                {
                    // SAFETY: keys used RTC1. No other RTC2 or radio owner.
                    let ticker = unsafe { w1_nrf::Ticker::claim() }.map_err(|_| Error::Flash)?;
                    // SAFETY: exclusive loader path, no concurrent DMA or RNG user.
                    return unsafe { w1_device::listen(&mut flash, ticker, false) };
                }
            };
            if !write_power() {
                return Err(Error::Flash);
            }
            request_wipe(&mut flash, token)?;
        }
        Action::Enroll => {
            drop(watchdog);
            // Using the keys consumes the reset-time sample. No saved
            // command, timer alone or held key can approve first use.
            let Some(keys) = keys else {
                status(2, 8);
                return Ok(());
            };
            match keys.wait_for_activation() {
                Ok(true) => {}
                Ok(false) => {
                    status(2, 8);
                    return Ok(());
                }
                Err(fault) => {
                    startup_fault(0xec, fault);
                    return Ok(());
                }
            }
        }
        // Physical authorization was committed before erasing either slot.
        Action::ResumeWipe => drop(watchdog),
    }
    // Power admission at reset may be stale after a human gesture.
    if !write_power() {
        return Err(Error::Flash);
    }
    // A resumed wipe may be the first code to need LFCLK on this boot.
    // SAFETY: exclusive LFCLK and RTC2 after consuming any key token.
    let mut ticker = match unsafe { w1_nrf::Ticker::claim() } {
        Ok(ticker) => ticker,
        Err(fault) => {
            startup_fault(0xea, fault);
            return Ok(());
        }
    };
    // SAFETY: cold LCD. No dispatch on this path. Keep DMA storage
    // reserved through reset.
    let mut panel = unsafe { w1_nrf::Lcd::claim() };
    if !write_power() {
        return Err(Error::Flash);
    }
    // SAFETY: exclusive RNG after reset. No radio stack, PPI or IRQs.
    // Even a resumed wipe needs fresh bytes. Leave the durable intent
    // intact on failure and never fall back to a default credential.
    let seed = unsafe { w1_nrf::RandomBlock::generate() }.map_err(|_| Error::Seed)?;
    if !write_power() {
        return Err(Error::Flash);
    }
    // Require a completed clear and a running clock before committing
    // ownership. A pending wipe remains pending on startup failure.
    let mut lcd = match Display::start(&mut panel) {
        Ok(lcd) => lcd,
        Err(fault) => {
            drop(seed);
            startup_fault(0xea, fault);
            return Ok(());
        }
    };
    if !write_power() {
        return Err(Error::Flash);
    }
    enroll(&mut flash, seed.as_bytes())?;
    // Never send even one credential line until the new owner is durable.
    qr::draw(&mut lcd, seed.as_bytes());
    drop(seed);
    if !write_power() {
        return Err(Error::Flash);
    }
    if let Err(fault) = lcd.flush() {
        startup_fault(0xed, fault);
        return Ok(());
    }
    status(2, 4);
    #[cfg(not(feature = "sim"))]
    {
        // Hide the secret before a peer can hold the connection open.
        // SAFETY: the key gesture has finished. No other controls owner.
        let keys = unsafe { w1_nrf::Controls::claim() };
        let shown = ticker.now();
        loop {
            ticker.wait_ticks(8);
            if !write_power() {
                return Err(Error::Flash);
            }
            if keys.pressed()[2] || ticker.now().wrapping_sub(shown) & 0xffffff >= 120 * 128 {
                lcd.power_off().map_err(|_| Error::Flash)?;
                break;
            }
        }
        // SAFETY: enrollment stopped the RNG, LCD DMA has completed and
        // only this loader owns the radio.
        return unsafe { w1_device::listen(&mut flash, ticker, false) };
    }
    #[cfg(feature = "sim")]
    loop {
        ticker.wait_for_rewrite();
        if !write_power() {
            return Err(Error::Flash);
        }
        if let Err(fault) = lcd.refresh() {
            startup_fault(0xed, fault);
            return Ok(());
        }
    }
}

#[no_mangle]
pub extern "C" fn main() -> ! {
    if run().is_err() {
        status(2, 0xee);
    }
    stop()
}
