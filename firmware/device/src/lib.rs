//! Emulator-only, command registers outside the nRF52840 memory map.
#![no_std]
#![cfg(all(feature = "sim", target_arch = "arm"))]

use core::ptr::{read_volatile, write_volatile};

const BASE: usize = 0x6000_0000;
pub const INPUT: usize = 0x2000_4000;
pub const MAX_INPUT: usize = 0x20000;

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
