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
