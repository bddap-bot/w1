//! nRF52840 PS, RNG. One stopped, bias-corrected byte per START.
use super::adapter::event;
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use core::sync::atomic::{compiler_fence, Ordering};

const RNG: u32 = 0x4000_d000;
const START: u32 = RNG;
const STOP: u32 = RNG + 4;
const VALRDY: u32 = RNG + 0x100;
const SHORTS: u32 = RNG + 0x200;
const INTENSET: u32 = RNG + 0x304;
const INTENCLR: u32 = RNG + 0x308;
const CONFIG: u32 = RNG + 0x504;
const VALUE: u32 = RNG + 0x508;
const BYTE_POLLS: u32 = 640_000;

/// Enrollment must stop before committing an owner if any check fails.
#[derive(Debug, PartialEq, Eq)]
pub enum RngError {
    /// Interrupts, bias correction or automatic stop did not read back.
    Configuration,
    /// VALRDY was still asserted before requesting a new byte.
    Stale,
    /// A byte did not arrive within the software polling limit.
    Timeout,
    /// Every byte had the same value. This detects only a stuck source.
    Constant,
}

/// Short-lived owner credential. No formatting or implicit copies.
/// Drop wipes this buffer, but cannot erase copies, moves or the LCD.
pub struct EnrollmentSeed([u8; 32]);

impl EnrollmentSeed {
    /// Sample a fresh seed. Never supply a fallback on failure.
    ///
    /// # Safety
    ///
    /// Call only in a trusted nRF52840 loader with exclusive access to
    /// a reset-state RNG, masked interrupts, and no PPI, radio stack or
    /// other RNG user. Protect the stack and clear RAM before handoff.
    #[cfg(not(test))]
    pub unsafe fn generate() -> Result<Self, RngError> {
        Self::collect(&mut Io)
    }

    /// Borrow the secret only for local enrollment and QR rendering.
    pub fn as_bytes(&self) -> &[u8; 32] {
        &self.0
    }

    pub(super) fn collect(io: &mut Io) -> Result<Self, RngError> {
        io.write(STOP, 1);
        io.write(INTENCLR, 1);
        io.write(SHORTS, 1); // VALRDY_STOP
        io.write(CONFIG, 1); // DERCEN
        let mut seed = Self([0; 32]);
        let result = seed.fill(io);
        // A timeout can leave the peripheral running despite the shortcut.
        io.write(STOP, 1);
        io.write(SHORTS, 0);
        io.write(VALRDY, 0);
        result?;
        Ok(seed)
    }

    fn fill(&mut self, io: &mut Io) -> Result<(), RngError> {
        if io.read(INTENSET) & 1 != 0 || io.read(SHORTS) != 1 || io.read(CONFIG) != 1 {
            return Err(RngError::Configuration);
        }
        for byte in &mut self.0 {
            io.write(VALRDY, 0);
            if io.read(VALRDY) != 0 {
                return Err(RngError::Stale);
            }
            io.write(START, 1);
            if !event(io, VALRDY, BYTE_POLLS) {
                return Err(RngError::Timeout);
            }
            *byte = io.read(VALUE) as u8;
        }
        if self.0.iter().all(|&b| b == self.0[0]) {
            return Err(RngError::Constant);
        }
        Ok(())
    }
}

impl Drop for EnrollmentSeed {
    fn drop(&mut self) {
        for byte in &mut self.0 {
            // SAFETY: unique, live byte inside this seed. Keep each overwrite.
            unsafe { core::ptr::write_volatile(byte, 0) };
        }
        compiler_fence(Ordering::SeqCst);
    }
}
