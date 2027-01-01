//! Pins, clocks and the error type shared by every driver.
use crate::Io;
use w1_bsp::{battery::Charger, pins::*};

pub(crate) const CLOCK: u32 = 0x4000_0000;
/// Polls that outlast any register or bus handshake of a millisecond. One
/// takes at least one cycle of the 64 MHz processor.
pub(crate) const MAX_POLLS: u32 = 64_000;
pub(crate) const DISCONNECTED: u32 = 1 << 31;

/// Why a driver gave up.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    /// The crystal clock is unavailable or another source owns LFCLK.
    Clock,
    /// A timer does not count.
    Tick,
    /// A transfer failed. It can be retried.
    Transfer,
    /// A transfer did not stop. Its memory stays reserved until reset.
    Stalled,
    /// The request exceeds the buffer or the address range.
    Invalid,
}

pub(crate) fn port(pin: Pin) -> u32 {
    0x5000_0000 + 0x300 * u32::from(pin.port)
}
pub(crate) fn config(pin: Pin) -> u32 {
    port(pin) + 0x700 + 4 * u32::from(pin.index)
}
pub(crate) fn set(io: &mut Io, pin: Pin, high: bool) {
    io.write(port(pin) + if high { 0x508 } else { 0x50c }, pin.mask());
}
pub(crate) fn is_high(io: &Io, pin: Pin) -> bool {
    io.read(port(pin) + 0x510) & pin.mask() != 0
}

pub(crate) const FLOATING: u32 = 2;
pub(crate) const INPUT: u32 = 0;
pub(crate) const PULL_UP: u32 = 3 << 2;
const OUTPUT: u32 = 3;
const HIGH_DRIVE: u32 = 3 << 8;

/// Pins that idle low. IR_EN powers the infrared receiver and BUZZ_A and
/// BUZZ_B charge the sounder, so those three use high drive.
const OUTPUTS: [(Pin, u32); 13] = [
    (LCD_SCS, OUTPUT),
    (LCD_DISP, OUTPUT),
    (LCD_SCLK, OUTPUT),
    (LCD_SI, OUTPUT),
    (MIC_CLK, OUTPUT),
    (IR_TX, OUTPUT),
    (FLASH, OUTPUT),
    (RGB_R, OUTPUT),
    (RGB_G, OUTPUT),
    (RGB_B, OUTPUT),
    (BUZZ_A, OUTPUT | HIGH_DRIVE),
    (BUZZ_B, OUTPUT | HIGH_DRIVE),
    (IR_EN, OUTPUT | HIGH_DRIVE),
];
const RELEASED: [Pin; 9] = [
    SDA_MCU, SCL_MCU, MIC_DATA, IR_RX, MOTION_INT, AUX1, AUX2, AUX3, AUX4,
];
/// Switches to ground, open-drain charger outputs and the USB detector.
pub(crate) const PULLED_UP: [Pin; 6] = [KEY1, KEY2, KEY3, USB_N, STAT1, STAT2];

/// Put every pin in its idle state, because GPIO settings outlive a wake
/// from System OFF, and let the pull-ups charge their lines.
///
/// # Safety
///
/// Call at startup on a W1, before claiming any peripheral.
pub unsafe fn reset_pins() {
    restore_pins(&mut Io::default());
}

pub(crate) fn restore_pins(io: &mut Io) {
    for (pin, mode) in OUTPUTS {
        set(io, pin, false);
        io.write(config(pin), mode);
    }
    for pin in RELEASED {
        io.write(config(pin), FLOATING);
    }
    for pin in PULLED_UP {
        io.write(config(pin), PULL_UP);
    }
    io.wait_us(100);
}

pub(crate) fn event(io: &Io, register: u32, polls: u32) -> bool {
    (0..polls).any(|_| io.read(register) & 1 != 0)
}

// Starting the watchdog first would force the RC source, so the loader and
// the apps all start LFCLK here.
pub(crate) fn start_lfxo(io: &mut Io) -> Result<(), Error> {
    if io.read(CLOCK + 0x418) & (1 << 16) == 0 {
        if io.read(CLOCK + 0x414) & 1 != 0 {
            return Err(Error::Clock);
        }
        io.write(CLOCK + 0x104, 0);
        io.write(CLOCK + 0x518, 1);
        io.write(CLOCK + 0x008, 1);
        if !event(io, CLOCK + 0x104, 32_000_000) {
            return Err(Error::Clock);
        }
    }
    if on_crystal(io) {
        Ok(())
    } else {
        Err(Error::Clock)
    }
}

/// Whether the 32.768 kHz crystal drives LFCLK.
pub(crate) fn on_crystal(io: &Io) -> bool {
    io.read(CLOCK + 0x418) & 0x10003 == 0x10001
}

// Nordic anomaly 20. Once LFCLK runs, wake the power domain of each RTC
// before relying on its registers. A zero write triggers no STOP.
pub(crate) fn prepare_rtc(io: &mut Io, base: u32) -> Result<(), Error> {
    start_lfxo(io)?;
    io.write(base + 4, 0);
    Ok(())
}

/// Start the 32 MHz crystal, which the radio and exact timing need.
pub(crate) fn start_hfxo(io: &mut Io) -> Result<(), Error> {
    let running = |io: &Io| io.read(CLOCK + 0x40c) & 0x10001 == 0x10001;
    if running(io) {
        return Ok(());
    }
    io.write(CLOCK + 0x100, 0);
    io.write(CLOCK, 1);
    if event(io, CLOCK + 0x100, 640_000) && running(io) {
        Ok(())
    } else {
        Err(Error::Clock)
    }
}

/// End the program. Masked interrupts stay masked, and no longer end WFI.
pub(crate) fn park(io: &mut Io) -> ! {
    for register in [0xe000_e180, 0xe000_e184] {
        io.write(register, u32::MAX);
    }
    loop {
        io.sleep();
    }
}

/// Wait at least this long, for the sleep argument of the sensor drivers.
pub fn wait_ms(ms: u16) {
    Io::default().wait_ms(ms);
}

/// Keys, charger status and visible lights.
pub struct Controls(pub(crate) Io);

pub(crate) fn key_levels(io: &Io) -> [bool; 3] {
    let low = [0, 1].map(|bank| !io.read(0x5000_0510 + 0x300 * bank));
    [KEY1, KEY2, KEY3].map(|pin| low[usize::from(pin.port)] & pin.mask() != 0)
}

impl Controls {
    /// Take the keys, the charger pins and the lights.
    ///
    /// # Safety
    ///
    /// Call once, after [`reset_pins`].
    pub unsafe fn claim() -> Self {
        Self(Io::default())
    }

    /// Pressed keys in the order expected by `w1_bsp::buttons::Buttons`.
    pub fn pressed(&self) -> [bool; 3] {
        key_levels(&self.0)
    }

    /// State of the charger and of USB power.
    pub fn charger(&self) -> Charger {
        Charger::from_pins(
            is_high(&self.0, USB_N),
            is_high(&self.0, STAT1),
            is_high(&self.0, STAT2),
        )
    }

    /// Set the white light.
    pub fn flashlight(&mut self, on: bool) {
        set(&mut self.0, FLASH, on);
    }

    /// Set the red, green and blue channels.
    pub fn rgb(&mut self, red: bool, green: bool, blue: bool) {
        for (pin, on) in [(RGB_R, red), (RGB_G, green), (RGB_B, blue)] {
            set(&mut self.0, pin, on);
        }
    }

    /// Blink red for a fault that ends the program: twice for a clock, three
    /// times for the display. Works without either of them.
    pub fn signal_fault(&mut self, fault: Error) {
        let count = match fault {
            Error::Clock | Error::Tick => 2,
            Error::Transfer | Error::Stalled | Error::Invalid => 3,
        };
        self.rgb(false, false, false);
        for _ in 0..count {
            self.rgb(true, false, false);
            self.0.wait_ms(150);
            self.rgb(false, false, false);
            self.0.wait_ms(150);
        }
    }
}
