//! RAM mailbox and LCD capture for the Renode machine only.
#![no_std]
#![cfg(all(feature = "renode", target_arch = "arm"))]

use core::ptr::{read_volatile, write_volatile};
use w1_bsp::display::Panel;

pub const BASE: usize = 0x2000_0000;
pub const INPUT: usize = BASE + 0x4000;
pub const MAX_INPUT: usize = 0x20000;
const SPI: usize = BASE + 0x1000;

core::arch::global_asm!(
    ".section .vectors,\"a\"",
    ".word 0x20040000",
    ".word reset",
    ".text"
);

pub fn status(index: usize, value: u32) {
    assert!(index < 16);
    unsafe { write_volatile((BASE as *mut u32).add(index), value) }
}

pub fn input(index: usize) -> u32 {
    assert!(index < 16);
    unsafe { read_volatile((BASE as *const u32).add(index)) }
}

pub fn stop() -> ! {
    loop {
        unsafe { core::arch::asm!("wfi") }
    }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    status(2, 0xdead);
    stop()
}

#[derive(Default)]
pub struct Capture {
    used: usize,
    selected: bool,
}

impl Panel for Capture {
    type Error = core::convert::Infallible;

    fn select(&mut self, high: bool) {
        assert_ne!(self.selected, high);
        self.selected = high;
    }
    fn delay_us(&mut self, _: u16) {}
    fn enable(&mut self, hz: u16) -> Result<(), Self::Error> {
        assert_eq!(hz, 64);
        Ok(())
    }
    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        assert!(self.selected && self.used + bytes.len() <= 0x3000);
        for &byte in bytes {
            unsafe { write_volatile((SPI + self.used) as *mut u8, byte) }
            self.used += 1;
        }
        status(4, self.used as u32);
        Ok(())
    }
}
