//! Renode test harness. The emulator supplies flags and reads results in RAM.
//! Never flash this program to a physical board.

#![no_std]
#![no_main]
use core::ptr::{read_volatile as rd, write_volatile as wr};
mod radio;
use w1_check::*;
core::arch::global_asm!(
    ".section .vectors,\"a\"",
    ".word 0x20040000",
    ".word reset",
    ".text"
);
#[panic_handler]
fn panic(_: &core::panic::PanicInfo) -> ! {
    loop {
        core::hint::spin_loop()
    }
}
#[no_mangle]
pub unsafe extern "C" fn reset() -> ! {
    let flags = rd(0x20000000 as *const u32);
    if flags & 96 != 0 {
        radio::test(flags)
    }
    let owner = &*(0x38000 as *const [u8; 32]);
    let image = core::slice::from_raw_parts(BASE as *const u8, MAX + HEADER);
    let action = decide(image, owner, 7, flags);
    wr(0x20000004 as *mut u32, action as u32);
    if action == Action::Boot {
        let sp = rd((BASE + 128) as *const u32);
        let pc = rd((BASE + 132) as *const u32);
        core::arch::asm!("msr msp, {sp}","bx {pc}",sp=in(reg)sp,pc=in(reg)pc,options(noreturn))
    }
    loop {
        core::arch::asm!("wfi")
    }
}
