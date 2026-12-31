//! Simulation only. GPIO and RTC1 supply recovery gestures. A fixture replaces BLE.
//! The emulators script RNG output. Only the emulators provide the fixture device ID.
#![no_std]
#![no_main]

use core::ptr::read_volatile;
use w1_bsp::{display::Display, qr};
use w1_device::{input, status, stop, INPUT, MAX_INPUT};
use w1_nvm::LoaderFlash;
use w1_recovery::{
    boot_if, confirm, enroll,
    gatt::{Gate, Receiver},
    request_wipe, Action, Confirmation, Error, Flash, Slot, HEADER,
};

fn write_power() -> bool {
    input(9) == 1
}

fn interactive<F: Flash>(mut rx: Receiver<'_, F>) -> Result<(), Error> {
    // One WFI per acknowledged write. Report the real receiver
    // fields to the host. A staged image needs a separate reset.
    let mut rejected = false;
    loop {
        let state = rx.status();
        for (base, data) in [(3, rx.challenge()), (12, state)] {
            for (i, word) in data.chunks_exact(4).enumerate() {
                status(base + i, u32::from_le_bytes(word.try_into().unwrap()));
            }
        }
        if rejected {
            return Err(Error::Format);
        }
        status(2, 6);
        if state[12] == 1 {
            return Ok(());
        }
        // SAFETY: only the simulator writes this region, while
        // stopped. No packet borrow crosses the next wait.
        unsafe { core::arch::asm!("wfi") }
        let len = input(1) as usize;
        if len > 244 {
            return Err(Error::Length);
        }
        let packet = unsafe { core::slice::from_raw_parts(INPUT as *const u8, len) };
        rejected = rx.write(packet, input(10).into(), write_power()).is_err();
    }
}

fn startup_fault(code: u32, fault: w1_nrf::Error) {
    status(2, code);
    if write_power() {
        // SAFETY: terminal path on simulated D2 only. No live key token,
        // no other LED owner and no application dispatch before reset.
        unsafe { w1_nrf::Controls::claim() }.signal_fault(fault);
    }
}

fn run() -> Result<(), Error> {
    // Decline even to claim NVMC on an unintended target. The fixture ID
    // is only an accident guard, never a security boundary or a secret.
    let device = 0x1000_0060 as *const u32;
    if unsafe { [read_volatile(device), read_volatile(device.add(1))] }
        != [0x5731_5349, 0x4d4f_4e4c]
    {
        return Err(Error::Flash);
    }
    // SAFETY: simulated D2 reset with masked interrupts, exclusive GPIO,
    // reset peripherals and no active DMA. GPIO itself may be retained.
    // Restore idle levels even on early exits and before any flash work.
    unsafe { w1_nrf::reset_pins() };
    // SAFETY: simulator-only cold boot with IRQ delivery masked, no other
    // writer or DMA, and emulated write power. On any failure halt until reset.
    // Consume the command once. A watchdog reset may retain the fixture
    // mailbox, but must boot normally instead of replaying an upload.
    let command = input(0);
    status(0, 0);
    // A prior trial may have requested a soft reset. Its watchdog can
    // still be counting. Do not start an erase or accept a confirmation.
    let watchdog = unsafe { w1_nrf::TrialWatchdog::claim() }.ok_or(Error::Flash)?;
    // Never dispatch an app without a provisioned recovery pin. Write
    // power is still a simulator input, including during the wipe hold.
    // SAFETY: the simulator maps the two nRF52840 UICR selection words.
    let reset_ok = unsafe { w1_nrf::reset_routed() };
    if !reset_ok || !write_power() {
        return Err(Error::Flash);
    }
    // SAFETY: cold reset. The loader alone owns KEY1..3 and RTC1.
    // A physical request takes priority over stale commands or incoming data.
    let keys = unsafe { w1_nrf::RecoveryKeys::sample() };
    let mut flash = unsafe { w1_nvm::claim(write_power)? };
    // A committed wipe also outranks a retained upload or health report.
    // Check keys first so a damaged intent can still be physically replaced.
    let request = if command == 0 || keys.is_some() {
        0
    } else if matches!(command, 2 | 3 | 6) {
        // Do not sample entropy on an unclaimed watch. Let boot_if finish
        // an authorized wipe, dispatch a staged trial or roll it back.
        match w1_recovery::next_slot(&flash) {
            Ok(_) => command,
            Err(Error::Wiping | Error::Pending) => 0,
            Err(e) => return Err(e),
        }
    } else if w1_recovery::wipe_pending(&flash)? {
        0
    } else {
        command
    };
    match request {
        2 | 3 | 6 => {
            // One simulated connection per reset. Never use the mailbox
            // as an entropy source. Enrollment follows a separate boot path.
            // SAFETY: exclusive reset-state RNG, no radio, PPI or interrupt user.
            let random = unsafe { w1_nrf::RandomBlock::generate() }.map_err(|_| Error::Seed)?;
            let challenge = w1_recovery::gatt::challenge(random.as_bytes());
            drop(random);
            if !write_power() {
                return Err(Error::Flash);
            }
            let mut gate = Gate::default();
            let mut rx = gate
                .open(&mut flash, challenge, 0)
                .map_err(|_| Error::Format)?;
            if command == 6 {
                return interactive(rx);
            }
            let len = input(1) as usize;
            if !(HEADER..=MAX_INPUT).contains(&len) {
                return Err(Error::Length);
            }
            let image = unsafe { core::slice::from_raw_parts(INPUT as *const u8, len) };
            let mut packets = image;
            let mut time = 0;
            while let Some((&size, rest)) = packets.split_first() {
                let (packet, tail) = rest.split_at_checked(size as usize).ok_or(Error::Length)?;
                rx.write(packet, time, write_power())
                    .map_err(|_| Error::Format)?;
                time += 1;
                packets = tail;
            }
            if command == 3 {
                assert_eq!(rx.status()[12], 0);
                status(2, 3);
                return Ok(());
            }
            if rx.status()[12] != 1 {
                return Err(Error::Length);
            }
        }
        5 => {
            // Independent simulator observation. Never a radio command.
            let slot = match input(10) {
                a if a == Slot::A.vectors() => Slot::A,
                b if b == Slot::B.vectors() => Slot::B,
                _ => return Err(Error::Slot),
            };
            confirm(&mut flash, slot, input(11))?;
        }
        0 => {}
        _ => return Err(Error::Format),
    }
    // An empty journal is not permission to enroll on incidental power.
    let mut scrub_fault = None;
    match boot_if(&mut flash, keys.is_some(), || {
        // SAFETY: Cold simulated D2, stable rails, no other LCD owner.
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
            status(2, if app.trial { 2 } else { 7 });
            status(6, app.version);
            status(7, app.slot.vectors());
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
                return Ok(());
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
    // SAFETY: cold LCD and exclusive LFCLK after consuming any key token.
    // No dispatch on this path. Keep DMA storage reserved through reset.
    let mut panel = match unsafe { w1_nrf::Lcd::claim() } {
        Ok(panel) => panel,
        Err(fault) => {
            startup_fault(0xea, fault);
            return Ok(());
        }
    };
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
    // Require a completed clear and an inversion tick before committing
    // ownership. RTC2 and PPI keep the blank panel inverting during flash
    // operations. A pending wipe remains pending on startup failure.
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
    loop {
        // SAFETY: terminal enrollment screen. Only the running display
        // owns RTC2. No other enabled IRQ, app dispatch or live key token.
        unsafe { w1_nrf::wait_for_refresh() };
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
