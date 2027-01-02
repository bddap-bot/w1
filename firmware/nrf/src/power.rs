//! Regulator and reset cause.
use crate::{
    adapter::{config, park, restore_pins, PULL_UP},
    Io,
};
use w1_bsp::pins::USB_N;

const POWER: u32 = 0x4000_0000;

/// Use the switching regulator, whose inductor is inside the module.
#[cfg_attr(not(any(feature = "clock", feature = "selftest")), allow(dead_code))]
pub(crate) fn efficient(io: &mut Io) {
    io.write(POWER + 0x578, 1);
}

/// Close the debug port until the next reset. While it is open, an app could
/// erase UICR and with it the settings that protect the loader.
pub fn close_debug_port() {
    Io::default().write(POWER + 0x550, 0);
}

/// Turn everything off until USB power arrives, which resets the processor.
pub fn off_until_usb() -> ! {
    const SENSE_LOW: u32 = 3 << 16;
    let mut io = Io::default();
    restore_pins(&mut io);
    io.write(config(USB_N), PULL_UP | SENSE_LOW);
    io.write(POWER + 0x500, 1);
    park(&mut io)
}

/// Whether the processor lost its supply, as the recovery button makes it
/// do. Any other reset leaves its cause in the register.
pub(crate) fn lost_supply(io: &Io) -> bool {
    io.read(POWER + 0x400) == 0
}

const GPREGRET: u32 = POWER + 0x51c;
const UPDATE: u32 = 0xb1;

/// Ask the resident loader for a radio session. This grants no authorization.
/// The caller must finish peripheral transfers and leave outputs safe first.
pub fn request_upload() -> ! {
    Io::default().write(GPREGRET, UPDATE);
    restart()
}

/// Consume a one-shot hint on a software reset. This must never stand in
/// for a physical gesture, a signature or an application health report.
pub fn upload_requested() -> bool {
    let mut io = Io::default();
    let hint = io.read(GPREGRET);
    io.write(GPREGRET, 0);
    hint == UPDATE && io.read(POWER + 0x400) & (1 << 2) != 0
}

/// Request a system reset after completing persistent writes.
pub fn restart() -> ! {
    let mut io = Io::default();
    #[cfg(not(test))]
    unsafe {
        core::arch::asm!("dsb");
    }
    io.write(0xe000_ed0c, 0x05fa_0004);
    park(&mut io)
}
