//! The board test. Runs alone from address zero.
#![no_std]
#![no_main]

#[no_mangle]
extern "C" fn main() -> ! {
    // SAFETY: the reset handler calls this once.
    unsafe { w1_nrf::run_selftest() }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {
        unsafe { core::arch::asm!("wfi") };
    }
}
