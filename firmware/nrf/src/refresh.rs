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
const ICER1: u32 = 0xe000_e184;
const ICPR1: u32 = 0xe000_e284;
const RTC_IRQ: u32 = 1 << (36 - 32);

pub(super) fn elapsed(now: u32, start: u32) -> u32 {
    now.wrapping_sub(start) & MASK
}

/// Return true only when the deadline still lies ahead after arming.
pub(super) fn schedule(io: &mut Io, start: u32, delay: u32) -> bool {
    clear_compare(io);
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

/// Mask only the compare wake. Keep the TICK event and inversion alive.
fn mask_compare(io: &mut Io) {
    io.write(ICER1, RTC_IRQ);
    io.write(RTC + 0x308, 1 << 16); // INTENCLR.COMPARE0
    io.read(RTC + 0x304);
}

fn clear_compare(io: &mut Io) {
    io.write(COMPARE, 0);
    io.read(COMPARE);
    io.write(ICPR1, RTC_IRQ);
}

pub(super) fn retire_compare(io: &mut Io) {
    // The bench can fail before LFCLK or RTC2 registers are available.
    if io.read(ISER1) & RTC_IRQ != 0 {
        mask_compare(io);
        clear_compare(io);
    }
}

/// Stop RTC2 and its compare wake path, retaining the shared LFCLK.
pub(super) fn stop(io: &mut Io) -> bool {
    const ISPR1: u32 = 0xe000_e204;
    let tick = RTC + 0x100;
    mask_compare(io);
    io.write(RTC + 0x348, 1); // EVTENCLR.TICK
    io.write(RTC + 4, 1);
    io.read(COUNTER);
    // STOP crosses to LFCLK in 15..46 us with stable LFXO.
    io.wait_us(64);
    // PRESCALER was 255. Writes are ignored while RTC2 still runs.
    // The display owns RTC2 until reset, so leave it at the reset value.
    io.write(RTC + 0x508, 0);
    let stopped = io.read(RTC + 0x508) == 0;
    io.write(tick, 0);
    clear_compare(io);
    stopped
        && io.read(RTC + 0x304) & (1 << 16) == 0
        && io.read(RTC + 0x344) & 1 == 0
        && io.read(tick) == 0
        && io.read(COMPARE) == 0
        && io.read(ISER1) & RTC_IRQ == 0
        && io.read(ISPR1) & RTC_IRQ == 0
        && io.read(super::adapter::CLOCK + 0x418) & 0x10003 == 0x10001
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
    // A failed QR redraw can park here permanently without another wait.
    retire_compare(&mut io);
}
