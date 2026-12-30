use core::{arch::asm, ptr};

use super::adapter::MAX_WRITE;

// A failed STOP must never leave DMA reading an expired stack frame.
static mut TX: [u8; MAX_WRITE] = [0; MAX_WRITE];

pub(super) struct Io;

impl Io {
    pub fn read(&self, address: u32) -> u32 {
        // Only the adapter constructs register addresses, under the claim contracts.
        unsafe { ptr::read_volatile(address as *const u32) }
    }

    pub fn write(&mut self, address: u32, value: u32) {
        unsafe { ptr::write_volatile(address as *mut u32, value) }
    }

    pub fn stage(&mut self, bytes: &[u8]) -> u32 {
        let dst = ptr::addr_of_mut!(TX).cast::<u8>();
        assert!(bytes.len() <= MAX_WRITE);
        // The exclusive LCD claim only stages when idle. EasyDMA reads RAM only.
        unsafe {
            ptr::copy_nonoverlapping(bytes.as_ptr(), dst, bytes.len());
            asm!("dmb", options(nostack, preserves_flags));
        }
        dst as u32
    }

    pub fn wait_us(&mut self, micros: u16) {
        if micros != 0 {
            // At most one dependent decrement per 64 MHz CPU clock.
            unsafe {
                asm!("2:", "subs {n}, #1", "bne 2b",
                    n = inout(reg) u32::from(micros) * 64 => _,
                    options(nostack));
            }
        }
    }
}
