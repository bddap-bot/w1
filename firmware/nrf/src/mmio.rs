use core::{arch::asm, ptr};

use super::adapter::MAX_WRITE;
use super::twim::{Bus, CAPACITY};

// A failed STOP must never leave DMA reading an expired stack frame.
static mut TX: [u8; MAX_WRITE] = [0; MAX_WRITE];
// One signed halfword in aligned, permanently allocated EasyDMA RAM.
static mut ADC_RESULT: u32 = 0;
// Word-aligned halfwords, one per millisecond and a low terminator.
const SOUND_WORDS: usize = (w1_bsp::sound::MAX_MS + 1).div_ceil(2);
static mut SOUND: [u32; SOUND_WORDS] = [0; SOUND_WORDS];

// Each controller owns a permanent TX half and RX half, even if STOP fails.
static mut MOTION_DMA: [u8; 2 * CAPACITY] = [0; 2 * CAPACITY];
static mut SENS_DMA: [u8; 2 * CAPACITY] = [0; 2 * CAPACITY];

fn bus_ram(bus: Bus) -> *mut u8 {
    match bus {
        Bus::Motion => ptr::addr_of_mut!(MOTION_DMA).cast::<u8>(),
        Bus::Switched => ptr::addr_of_mut!(SENS_DMA).cast::<u8>(),
    }
}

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

    pub fn stage_sound(&mut self, levels: &[bool]) -> u32 {
        assert!(levels.len() <= w1_bsp::sound::MAX_MS);
        let dst = ptr::addr_of_mut!(SOUND).cast::<u16>();
        // Only the exclusive Sounder stages, never after an unconfirmed stop.
        unsafe {
            for (index, value) in super::sound::samples(levels).enumerate() {
                ptr::write_volatile(dst.add(index), value);
            }
            asm!("dmb", options(nostack, preserves_flags));
        }
        dst as u32
    }

    pub fn stage_adc(&mut self) -> u32 {
        let dst = ptr::addr_of_mut!(ADC_RESULT);
        // The exclusive Battery claim stages only with the ADC stopped.
        unsafe {
            ptr::write_volatile(dst, 0);
            asm!("dmb", options(nostack, preserves_flags));
        }
        dst as u32
    }

    pub fn finish_adc(&mut self) -> i16 {
        // The caller requires END, one result and STOPPED before reading.
        unsafe {
            asm!("dmb", options(nostack, preserves_flags));
            ptr::read_volatile(ptr::addr_of!(ADC_RESULT).cast::<i16>())
        }
    }

    pub fn stage_bus(&mut self, bus: Bus, bytes: &[u8]) -> (u32, u32) {
        assert!(bytes.len() <= CAPACITY);
        let tx = bus_ram(bus);
        // Each exclusive owner stages only while its own TWIM is stopped.
        unsafe {
            ptr::copy_nonoverlapping(bytes.as_ptr(), tx, bytes.len());
            asm!("dmb", options(nostack, preserves_flags));
        }
        (tx as u32, tx.wrapping_add(CAPACITY) as u32)
    }

    pub fn finish_bus(&mut self, bus: Bus, out: &mut [u8]) {
        assert!(out.len() <= CAPACITY);
        // The caller checked STOPPED and both byte counts before reading EasyDMA RAM.
        unsafe {
            asm!("dmb", options(nostack, preserves_flags));
            ptr::copy_nonoverlapping(bus_ram(bus).add(CAPACITY), out.as_mut_ptr(), out.len());
        }
    }

    #[cfg(feature = "bringup")]
    pub fn sleep(&mut self) {
        unsafe { asm!("dsb", "wfi", "isb", options(nostack, preserves_flags)) };
    }
}
