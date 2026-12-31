//! Experimental nRF52840 display and controls for W1 D2. No physical validation.
#![no_std]
#![deny(missing_docs, unsafe_op_in_unsafe_fn)]

#[cfg(test)]
extern crate std;

// Only opt in for an executable linked with image.x. Both entries call
// their own no_mangle main after setting PRIMASK and clearing .bss.
#[cfg(all(
    feature = "startup",
    not(test),
    target_arch = "arm",
    target_os = "none"
))]
core::arch::global_asm!(include_str!("startup.s"));

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod adapter;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod refresh;
#[cfg(all(not(test), target_arch = "arm", target_os = "none"))]
pub use refresh::wait_for_refresh;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod battery;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use battery::{AdcError, Battery};
#[cfg(all(not(test), target_arch = "arm", target_os = "none"))]
mod mmio;
#[cfg(test)]
mod probe;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use adapter::{Controls, Error, Lcd};
#[cfg(all(not(test), target_arch = "arm", target_os = "none"))]
pub use adapter::reset_pins;

/// Shared display and input types, also usable by host previews.
pub use w1_bsp as bsp;

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod twim;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use twim::{BusError, MotionBus, SensorBus, Sensors};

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

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod sound;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use sound::{SoundError, Sounder};

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod watchdog;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use watchdog::{TrialWatchdog, WatchdogError};

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod entropy;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use entropy::{EnrollmentSeed, RngError};

#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
mod recovery;
#[cfg(any(test, all(target_arch = "arm", target_os = "none")))]
pub use recovery::RecoveryKeys;
#[cfg(all(not(test), target_arch = "arm", target_os = "none"))]
pub use recovery::reset_routed;
