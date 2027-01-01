//! Emulator-only LCD shutdown exercise. No physical power control.
#![no_std]
#![no_main]

use w1_nrf::{
    bsp::display::{Color, Display},
    Error, Lcd,
};

fn exercise() -> Result<(), Error> {
    // The test starts with exclusive resources and masked interrupts.
    unsafe { w1_nrf::reset_pins() };
    let mut panel = unsafe { Lcd::claim()? };
    let mut screen = Display::start(&mut panel)?;
    screen.pixel(0, 0, Color::Black);
    screen.flush()?;
    // Wake once, then exercise shutdown with the compare already masked.
    unsafe { w1_nrf::wait_for_refresh() };
    unsafe { panel.prepare_power_off() }
}

fn finish(status: u32) -> ! {
    loop {
        // The emulator reads r0 at WFI. No success indicator on a pin.
        unsafe { core::arch::asm!("wfi", in("r0") status, options(nostack)) };
    }
}

#[no_mangle]
extern "C" fn main() -> ! {
    finish(match exercise() {
        Ok(()) => 0x600d,
        Err(Error::Tick) => 0xdead,
        Err(Error::Transfer) => 0xbad,
        Err(Error::Stalled) => 0xdead_0001,
        Err(Error::Clock) => 0xc10c,
        Err(Error::Mode) => 0xb00f,
    })
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    finish(0xeeee)
}
