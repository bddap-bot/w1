//! RTC2 compare scheduling shared by the clock and the enrollment screen.
use super::adapter::RTC;
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;

pub(super) const HZ: u32 = w1_bsp::display::VCOM_HZ as u32 * 2;
pub(super) const REFRESH_TICKS: u32 = 60 * 60 * HZ;
pub(super) const MASK: u32 = 0xff_ffff;
pub(super) const COUNTER: u32 = RTC + 0x504;
const COMPARE: u32 = RTC + 0x140;
const ISER1: u32 = 0xe000_e104;
const ICPR1: u32 = 0xe000_e284;
const RTC_IRQ: u32 = 1 << (36 - 32);

pub(super) fn elapsed(now: u32, start: u32) -> u32 {
    now.wrapping_sub(start) & MASK
}

/// Return true only when the deadline still lies ahead after arming.
pub(super) fn schedule(io: &mut Io, start: u32, delay: u32) -> bool {
    io.write(COMPARE, 0);
    io.read(COMPARE);
    io.write(ICPR1, RTC_IRQ);
    io.write(ISER1, RTC_IRQ);
    io.write(RTC + 0x304, 1 << 16);
    let spent = elapsed(io.read(COUNTER), start);
    if spent >= delay {
        return false;
    }
    // CC written at N+1 may never fire. Give it three ticks and recheck.
    let target = delay.max(spent + 3);
    io.write(RTC + 0x540, (start + target) & MASK);
    elapsed(io.read(COUNTER), start) < target
}

/// Sleep for one hour between complete rewrites of a static screen.
/// The display inversion path stays armed independently. An early wake
/// keeps the original deadline. Clock failure requires an external reset.
///
/// # Safety
///
/// Only after starting a D2 display. Reserve RTC2 compare 0 and IRQ 36
/// exclusively, with PRIMASK set, the 128 Hz counter running and no other
/// tasks or interrupts. Keep the reservation until the next reset.
#[cfg(not(test))]
pub unsafe fn wait_for_refresh() {
    let mut io = Io;
    let start = io.read(COUNTER);
    while schedule(&mut io, start, REFRESH_TICKS) {
        io.sleep();
    }
}
