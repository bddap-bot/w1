//! Blocking one-shot SAADC for the switched STO divider, nRF52840 PS v1.8 §6.23.
use super::adapter::{config, event, output, MAX_POLLS};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{
    battery,
    pins::{BAT_EN, BAT_SENSE},
};

const ADC: u32 = 0x4000_7000;
const STARTED: u32 = ADC + 0x100;
const END: u32 = ADC + 0x104;
const STOPPED: u32 = ADC + 0x114;
const ENABLE: u32 = ADC + 0x500;
const AMOUNT: u32 = ADC + 0x634;

// PSEL for AIN4 is 5, independent of the GPIO number.
const _: () = assert!(BAT_SENSE.psel() == 28);

/// A complete, fresh ADC sample was unavailable.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum AdcError {
    /// An event failed to clear, START or END timed out, or the count was wrong.
    Transfer,
    /// STOP did not complete. Do not reuse the ADC or its RAM until reset.
    Stalled,
}

/// Owns SAADC and the pair of GPIOs for the battery divider.
pub struct Battery(pub(super) Sampler);

pub(super) struct Sampler {
    pub(super) io: Io,
    stalled: bool,
}

impl Battery {
    /// Claim the one-shot pack measurement hardware.
    ///
    /// # Safety
    ///
    /// Call once on a cold nRF52840 D2. Reserve reset-state SAADC, its
    /// static DMA buffer, P0.28 and BAT_EN exclusively until reset. No PPI,
    /// interrupts or concurrent application code may touch them. Complete
    /// any boot GPIO initialization before taking this claim.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Self {
        Self::configure(Io)
    }

    pub(super) fn configure(mut io: Io) -> Self {
        output(&mut io, BAT_EN, false);
        io.write(config(BAT_SENSE), 2); // input disconnected, pulls off
        Self(Sampler { io, stalled: false })
    }

    /// Read the loaded pack voltage. Blocks for divider settling and DMA.
    /// This uncalibrated estimate is for diagnostics only.
    pub fn millivolts(&mut self) -> Result<u16, battery::Error<AdcError>> {
        if self.0.stalled {
            return Err(battery::Error::Adc(AdcError::Stalled));
        }
        battery::millivolts(&mut self.0)
    }
}

impl battery::Input for Sampler {
    type Error = AdcError;

    fn enable(&mut self, high: bool) {
        output(&mut self.io, BAT_EN, high);
    }

    fn wait_us(&mut self, micros: u16) {
        self.io.wait_us(micros);
    }

    fn sample(&mut self) -> Result<i16, AdcError> {
        let io = &mut self.io;
        io.write(ADC + 0x510, 5); // AIN4
        io.write(ADC + 0x514, 0);
        io.write(ADC + 0x518, (5 << 16) | (5 << 8)); // 40 µs, internal 0.6 V, gain 1
        io.write(ADC + 0x5f0, 2); // 12 bits
        io.write(ADC + 0x5f4, 0); // no oversampling
        io.write(ADC + 0x5f8, 0); // task mode
        // An old END or STOPPED flag is not evidence about a new DMA
        // operation. Refuse before handing the buffer to the peripheral.
        for address in [STARTED, END, STOPPED] {
            io.write(address, 0);
            if io.read(address) != 0 {
                return Err(AdcError::Transfer);
            }
        }
        let ptr = io.stage_adc();
        io.write(ADC + 0x62c, ptr);
        io.write(ADC + 0x630, 1); // 16-bit results, not bytes
        io.write(ENABLE, 1);
        io.write(ADC, 1);
        let complete = if event(io, STARTED, MAX_POLLS) {
            io.write(ADC + 4, 1);
            event(io, END, MAX_POLLS) && io.read(AMOUNT) == 1
        } else {
            false
        };
        io.write(ADC + 8, 1);
        if !event(io, STOPPED, MAX_POLLS) {
            self.stalled = true;
            return Err(AdcError::Stalled);
        }
        io.write(ENABLE, 0);
        if !complete {
            return Err(AdcError::Transfer);
        }
        Ok(io.finish_adc())
    }
}
