//! D2 clock. Start directly or after the test loader hands off a cold board.
#![no_std]
#![no_main]

#[no_mangle]
extern "C" fn main() -> ! {
    // The simulator loader leaves the board peripherals in reset state.
    unsafe { w1_nrf::run_bench() }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {
        unsafe { core::arch::asm!("wfi") };
    }
}
