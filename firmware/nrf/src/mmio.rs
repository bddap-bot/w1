//! Registers, static DMA memory and busy waits on the real processor.
//!
//! DMA memory is static so that a transfer that never stops cannot write to
//! an expired stack frame.
use crate::{mic::SAMPLES, radio::PACKET, sound::STEPS, twim::CAPACITY};
use core::{arch::asm, ptr};
use w1_bsp::display::MAX_WRITE;

static mut LCD: [u8; MAX_WRITE] = [0; MAX_WRITE];
static mut BUS: [u8; 2 * CAPACITY] = [0; 2 * CAPACITY];
static mut WAVES: [[[u16; 2]; STEPS]; 2] = [[[0; 2]; STEPS]; 2];
static mut RADIO: [u8; PACKET] = [0; PACKET];
static mut AUDIO: [[i16; SAMPLES]; 2] = [[0; SAMPLES]; 2];

/// Order memory accesses against the start or end of a transfer.
fn fence() {
    unsafe { asm!("dmb", options(nostack, preserves_flags)) };
}

/// # Safety
///
/// `dst` must be static memory of at least `bytes.len()` whose transfer has
/// stopped.
unsafe fn stage(dst: *mut u8, bytes: &[u8]) -> u32 {
    unsafe { ptr::copy_nonoverlapping(bytes.as_ptr(), dst, bytes.len()) };
    fence();
    dst as u32
}

#[derive(Clone, Copy, Default)]
pub(crate) struct Io;

impl Io {
    pub fn read(&self, address: u32) -> u32 {
        // Only the drivers build register addresses, under their claims.
        unsafe { ptr::read_volatile(address as *const u32) }
    }

    pub fn write(&mut self, address: u32, value: u32) {
        unsafe { ptr::write_volatile(address as *mut u32, value) }
    }

    pub fn wait_us(&mut self, micros: u16) {
        if micros != 0 {
            // At least three cycles a turn: one to subtract, two to branch.
            unsafe {
                asm!("2:", "subs {n}, #1", "bne 2b",
                    n = inout(reg) u32::from(micros) * 22 => _,
                    options(nostack));
            }
        }
    }

    pub fn wait_ms(&mut self, ms: u16) {
        for _ in 0..ms {
            self.wait_us(1000);
        }
    }

    pub fn sleep(&mut self) {
        unsafe { asm!("dsb", "wfi", "isb", options(nostack, preserves_flags)) };
    }

    pub fn stage_lcd(&mut self, bytes: &[u8]) -> u32 {
        assert!(bytes.len() <= MAX_WRITE);
        unsafe { stage(ptr::addr_of_mut!(LCD).cast(), bytes) }
    }

    pub fn stage_bus(&mut self, bytes: &[u8]) -> (u32, u32) {
        assert!(bytes.len() <= CAPACITY);
        let tx = unsafe { stage(ptr::addr_of_mut!(BUS).cast(), bytes) };
        (tx, tx + CAPACITY as u32)
    }

    pub fn finish_bus(&mut self, out: &mut [u8]) {
        assert!(out.len() <= CAPACITY);
        fence();
        let rx = ptr::addr_of!(BUS).cast::<u8>().wrapping_add(CAPACITY);
        unsafe { ptr::copy_nonoverlapping(rx, out.as_mut_ptr(), out.len()) };
    }

    pub fn stage_wave(&mut self, slot: usize, steps: &[[u16; 2]]) -> u32 {
        assert!(slot < 2 && steps.len() <= STEPS);
        let dst = ptr::addr_of_mut!(WAVES).cast::<[[u16; 2]; STEPS]>().wrapping_add(slot);
        unsafe { ptr::copy_nonoverlapping(steps.as_ptr(), dst.cast(), steps.len()) };
        fence();
        dst as u32
    }

    pub fn stage_radio(&mut self, packet: &[u8; PACKET]) -> u32 {
        unsafe { stage(ptr::addr_of_mut!(RADIO).cast(), packet) }
    }

    /// Addresses of the two recording blocks.
    pub fn audio(&mut self) -> [u32; 2] {
        let first = ptr::addr_of_mut!(AUDIO) as u32;
        [first, first + 2 * SAMPLES as u32]
    }

    /// The second block, once the recording has stopped.
    pub fn recording(&self) -> &[i16; SAMPLES] {
        fence();
        unsafe { &*ptr::addr_of!(AUDIO).cast::<[i16; SAMPLES]>().wrapping_add(1) }
    }
}
