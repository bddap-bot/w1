//! Provisional D2 wiring from `studies/W1D/electrical/pins.csv`.
//!
//! These values describe connections only. RESET, XL1, XL2 and NFC1/2 have
//! dedicated roles. Never repurpose those signals as application GPIO.

/// One nRF52840 connection on the Raytac module.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
#[non_exhaustive]
pub struct Pin {
    /// Physical module pad number.
    pub pad: u8,
    /// GPIO bank, 0 or 1.
    pub port: u8,
    /// Bit within the GPIO bank.
    pub index: u8,
}

impl Pin {
    /// Connected peripheral pin-select value, including the port bit.
    pub const fn psel(self) -> u32 {
        (self.port as u32) << 5 | self.index as u32
    }

    /// Bit to use with the selected port's IN, OUTSET or OUTCLR register.
    pub const fn mask(self) -> u32 {
        1 << self.index
    }
}

include!(concat!(env!("OUT_DIR"), "/pins.rs"));
