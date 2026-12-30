//! Standalone cold-boot bench image. Never use this as a loader slot.
#![no_std]
#![no_main]

use core::arch::global_asm;

global_asm!(
    r#"
    .section .vectors, "a"
    .word 0x20040000
    .word reset
    .rept 62
    .word trap
    .endr

    .text
    .global reset
    .thumb_func
reset:
    cpsid i
    ldr r0, =__bss_start
    ldr r1, =__bss_end
    movs r2, #0
1:
    cmp r0, r1
    bhs main
    str r2, [r0], #4
    b 1b

    .thumb_func
trap:
    cpsid i
    wfi
    b trap
    "#
);

#[no_mangle]
extern "C" fn main() -> ! {
    // This image is the sole owner of all peripherals from cold reset.
    unsafe { w1_nrf::run_bench() }
}

#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {
        unsafe { core::arch::asm!("wfi") };
    }
}
