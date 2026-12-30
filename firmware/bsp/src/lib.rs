//! Drivers and input handling for the unbuilt W1 D2.
//!
//! Applications draw in watch coordinates. The board adapter supplies SPI,
//! pins and a sleep-safe inversion clock through [`display::Panel`]. Clock
//! policy, BLE, recovery and charging do not belong to the application.
//!
//! ```
//! use w1_bsp::{display::{Color, Display, Panel}, face};
//!
//! fn show<P: Panel>(panel: &mut P) -> Result<(), P::Error> {
//!     let mut screen = Display::start(panel)?;
//!     face::draw(&mut screen, 10, 8, 32);
//!     screen.pixel(120, 7, Color::Black);
//!     screen.flush()?;
//!     Ok(())
//! }
//! ```
#![no_std]
#![forbid(unsafe_code)]
#![deny(missing_docs)]

pub mod battery;
pub mod buttons;
pub mod display;
pub mod face;
pub mod ir;
pub mod light;
pub mod motion;
pub mod pins;
pub mod qr;
pub mod sensors;
pub mod sound;

/// Blocking I²C transactions. A DMA adapter must copy flash-backed input
/// bytes into RAM first if its peripheral requires RAM buffers.
pub trait I2c {
    /// Bus-specific timeout or transfer error.
    type Error;
    /// Send a complete write at a seven-bit address.
    fn write(&mut self, address: u8, bytes: &[u8]) -> Result<(), Self::Error>;
    /// Write the subaddress, issue a repeated start, then read the whole buffer.
    fn write_read(&mut self, address: u8, bytes: &[u8], out: &mut [u8]) -> Result<(), Self::Error>;
}
