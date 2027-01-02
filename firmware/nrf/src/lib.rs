//! nRF52840 adapter for the W1: display, controls, sensors, sound, infrared,
//! microphone, clocks and the recovery gestures.
//!
//! Every `claim` returns the only owner of its peripheral. Its caller runs
//! with interrupts masked, before any other code has used that peripheral
//! since reset, and never claims it twice.
#![no_std]
#![deny(missing_docs, unsafe_op_in_unsafe_fn)]
#![cfg(any(test, all(target_arch = "arm", target_os = "none")))]

#[cfg(test)]
extern crate std;

// For executables linked with image.x. It masks interrupts, clears .bss and
// calls their `main`.
#[cfg(all(feature = "startup", not(test)))]
core::arch::global_asm!(include_str!("startup.s"));

/// Shared drivers and display types.
pub use w1_bsp as bsp;

mod adapter;
pub mod ble;
#[cfg(any(test, feature = "clock"))]
#[cfg_attr(test, allow(dead_code))]
mod clock;
mod entropy;
mod infrared;
mod lcd;
mod mic;
#[cfg(not(test))]
mod mmio;
mod power;
#[cfg(test)]
mod probe;
mod pwm;
mod radio;
mod recovery;
pub mod retained;
#[cfg(any(test, feature = "selftest"))]
#[cfg_attr(test, allow(dead_code))]
mod selftest;
mod sound;
mod stopwatch;
mod ticker;
mod twim;
mod watchdog;

#[cfg(not(test))]
pub(crate) use mmio::Io;
#[cfg(test)]
pub(crate) use probe::Io;

pub use adapter::{reset_pins, usb_power, wait_ms, Controls, Error};
#[cfg(feature = "clock")]
pub use clock::run_clock;
pub use entropy::{RandomBlock, RngError};
pub use infrared::Infrared;
pub use lcd::Lcd;
pub use mic::Microphone;
pub use power::{close_debug_port, off_until_usb, request_upload, restart, upload_requested};
pub use radio::Beacon;
pub use recovery::RecoveryKeys;
#[cfg(feature = "selftest")]
pub use selftest::run_selftest;
pub use sound::Sounder;
pub use ticker::Ticker;
pub use twim::SensorBus;
pub use watchdog::{TrialWatchdog, WatchdogError};
