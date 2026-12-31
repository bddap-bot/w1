//! Bench-only nRF52840 flash adapter for the W1 D2 loader.
//! See the crate README for ownership, stall and power constraints.
#![no_std]
#![deny(unsafe_op_in_unsafe_fn, missing_docs)]

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod driver;

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use driver::LoaderFlash;

#[cfg(all(target_arch = "arm", target_os = "none"))]
mod hardware;

#[cfg(all(target_arch = "arm", target_os = "none"))]
pub use hardware::claim;
