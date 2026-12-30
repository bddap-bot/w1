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

pub mod buttons;
pub mod display;
pub mod face;
pub mod ir;
pub mod motion;
pub mod pins;
pub mod qr;
