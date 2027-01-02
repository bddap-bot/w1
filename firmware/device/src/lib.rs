//! What the loader takes from its surroundings: the simulators or the board.
#![no_std]
#![cfg(all(any(feature = "sim", feature = "board"), target_arch = "arm"))]

#[cfg(feature = "sim")]
#[path = "sim.rs"]
mod host;
#[cfg(not(feature = "sim"))]
#[path = "board.rs"]
mod host;

#[cfg(not(feature = "sim"))]
pub use host::listen;
pub use host::{command, permitted, serve, status, write_power};

/// Wait for a reset.
pub fn stop() -> ! {
    loop {
        unsafe { core::arch::asm!("wfi") }
    }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    status(2, 0xdead);
    stop()
}
