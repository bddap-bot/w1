//! Experimental nRF52840 display and controls for W1 D2. No physical validation.
#![no_std]
#![deny(missing_docs, unsafe_op_in_unsafe_fn)]

#[cfg(test)]
extern crate std;

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod adapter;
#[cfg(all(not(test), target_arch = "arm", target_os = "none"))]
mod mmio;
#[cfg(test)]
mod probe;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use adapter::{Controls, Error, Lcd};

/// Shared display and input types, also usable by host previews.
pub use w1_bsp as bsp;

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod twim;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use twim::{BusError, MotionBus};

#[cfg(any(
    test,
    all(feature = "bringup", target_arch = "arm", target_os = "none")
))]
mod bench;
#[cfg(all(
    not(test),
    feature = "bringup",
    target_arch = "arm",
    target_os = "none"
))]
pub use bench::run_bench;
