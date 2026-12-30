//! The same application is linked at both executable slot addresses.
#![no_std]
#![no_main]

use w1_bsp::{display::Display, face};
use w1_device::{status, stop, Capture};

#[no_mangle]
pub extern "C" fn reset() -> ! {
    let mut panel = Capture::default();
    let mut lcd = Display::start(&mut panel).unwrap();
    face::draw(&mut lcd, 10, 8, 31);
    lcd.flush().unwrap();
    face::draw(&mut lcd, 10, 8, 32);
    status(5, lcd.flush().unwrap() as u32);
    status(3, 0x57414354);
    stop()
}
