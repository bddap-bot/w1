#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use w1_bsp::{
    display::{Panel, VCOM_HZ},
    pins::*,
};

pub(super) const CLOCK: u32 = 0x4000_0000;
pub(super) const GPIOTE: u32 = 0x4000_6000;
const PPI: u32 = 0x4001_f000;
const SPIM: u32 = 0x4002_3000;
pub(super) const RTC: u32 = 0x4002_4000;
const TICK: u32 = RTC + 0x100;
const END: u32 = SPIM + 0x118;
const STOPPED: u32 = SPIM + 0x104;
const ENABLE: u32 = SPIM + 0x500;
pub(super) const MAX_POLLS: u32 = 64_000;
pub(super) const MAX_WRITE: usize = 20;
const K500: u32 = 0x0800_0000;

fn port(pin: Pin) -> u32 {
    0x5000_0000 + 0x300 * u32::from(pin.port)
}
pub(super) fn config(pin: Pin) -> u32 {
    port(pin) + 0x700 + 4 * u32::from(pin.index)
}
fn set(io: &mut Io, pin: Pin, high: bool) {
    io.write(port(pin) + if high { 0x508 } else { 0x50c }, pin.mask());
}
pub(super) fn output(io: &mut Io, pin: Pin, high: bool) {
    set(io, pin, high);
    drive_output(io, pin);
}

fn drive_output(io: &mut Io, pin: Pin) {
    let drive = match pin {
        LCD_DISP => 3 << 8,
        RGB_R | RGB_G | RGB_B => 1 << 8, // H0S1: high drive only when sinking
        _ => 0,
    };
    io.write(config(pin), drive | 3);
}

/// Restore D2 pin idle states before checking power or taking a boot path.
/// GPIO configuration can survive a System OFF wake. This does not clear
/// retained LCD pixels or provide a controlled power-down sequence.
///
/// # Safety
///
/// Call at startup only on D2 with masked interrupts, exclusive GPIO
/// ownership, reset peripherals, no live DMA, and no competing pin routes.
/// Run before claiming any peripheral or handing control to another image.
#[cfg(not(test))]
pub unsafe fn reset_pins() {
    restore_pins(&mut Io);
}

pub(super) fn restore_pins(io: &mut Io) {
    // Clear all retained high drive on each bank together. Preload the
    // latch before changing direction. Keep clocks low before cutting SENS.
    let low0 = [LCD_DISP, LCD_SCS, LCD_SCLK, LCD_SI, MIC_CLK, IR_TX, FLASH, BUZZ];
    let low1 = [LCD_VCOM, SENS_EN, IR_EN, BAT_EN];
    let clear = |io: &mut Io, pins: &[Pin]| {
        let bank = port(pins[0]);
        let mut mask = 0;
        for &pin in pins {
            assert_eq!(port(pin), bank);
            mask |= pin.mask();
        }
        io.write(bank + 0x50c, mask);
        for &pin in pins {
            drive_output(io, pin);
        }
    };
    clear(io, &low0);
    // Remove pulls, SENSE and any output drive, including on exposed
    // auxiliary contacts. Leave RESET, crystal, NFCT and NC alone.
    for pin in [
        SENS_SCL, SENS_SDA, MIC_DATA, IR_RX, BAT_SENSE, MOTION_INT, MOTION_SCL,
        MOTION_SDA, AUX1, AUX2, AUX3, AUX4, AUX5, AUX6,
    ] {
        io.write(config(pin), 2);
    }
    clear(io, &low1);
    control_defaults(io);
    // The clock uses direct GPIO DETECT, never the latched aggregate.
    for bank in [port(LCD_DISP), port(KEY1)] {
        io.write(bank + 0x524, 0);
    }
}

pub(super) fn event(io: &Io, register: u32, polls: u32) -> bool {
    (0..polls).any(|_| io.read(register) & 1 != 0)
}

/// Hardware conditions that keep the LCD from operating normally.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error {
    /// The 32.768 kHz crystal clock is unavailable or another source owns LFCLK.
    Clock,
    /// Unexpected inversion rate or a second request to start the LCD.
    Mode,
    /// Invalid inversion route, missing RTC2 tick or unreliable recovery RTC1.
    /// Reset before retrying.
    Tick,
    /// SPIM2 configuration, completion or transfer length check failed.
    Transfer,
    /// SPIM2 did not stop or SCS stayed asserted. Reset before reuse.
    Stalled,
}

// The trial loader and the standalone LCD must agree on LFCLK ownership.
// Starting WDT first can force the RC source and prevent LCD initialization.
pub(super) fn start_lfxo(io: &mut Io) -> Result<(), Error> {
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
    if io.read(CLOCK + 0x418) & 0x10003 != 0x10001 {
        return Err(Error::Clock);
    }
    Ok(())
}

// Nordic anomaly 20. Once LFCLK is running, prime the power domain
// of each RTC before relying on configuration readback. A zero write
// does not trigger STOP. Do this even when inheriting the trial LFXO.
pub(super) fn prepare_rtc(io: &mut Io, base: u32) -> Result<(), Error> {
    start_lfxo(io)?;
    io.write(base + 4, 0);
    Ok(())
}

#[derive(PartialEq, Eq)]
enum Phase {
    Idle,
    Failed,
    Running,
}

/// Dedicated display adapter. Dropping it leaves the inversion clock running.
pub struct Lcd {
    pub(super) io: Io,
    phase: Phase,
    stalled: bool,
}

impl Lcd {
    /// Reserve the display resources and start the low-frequency crystal.
    ///
    /// # Safety
    ///
    /// Call on D2 with stable LCD power and reset-state RTC2, GPIOTE 0/1,
    /// PPI 0 and SPIM2. LCD GPIOs may be reset or restored to idle by
    /// reset_pins. SPIM2 and LCD pins may also be idle after a loader clear. Reserve those resources
    /// exclusively, including from interrupts. Own LFCLK startup if stopped.
    /// No conflicting PPI endpoints, BLE stack, RAM reclamation or second claim.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Result<Self, Error> {
        Self::configure(Io)
    }

    /// Request a clear of retained panel pixels before entering an app.
    /// Successful SPI completion cannot establish the physical pixel state.
    ///
    /// # Safety
    ///
    /// Only on D2 with stable LCD power, reset-state SPIM2 and reset or
    /// idle LCD pins, exclusive ownership and no conflicting tasks or interrupts.
    /// On error keep DMA memory reserved and do not launch until reset.
    #[cfg(not(test))]
    pub unsafe fn clear_before_handoff() -> Result<(), Error> {
        Self::transport(Io)?.scrub()
    }

    pub(super) fn configure(io: Io) -> Result<Self, Error> {
        let mut panel = Self::transport(io)?;
        prepare_rtc(&mut panel.io, RTC)?;
        Ok(panel)
    }

    pub(super) fn transport(mut io: Io) -> Result<Self, Error> {
        for pin in [LCD_SCS, LCD_SI, LCD_SCLK, LCD_VCOM, LCD_DISP] {
            output(&mut io, pin, false);
        }
        io.write(SPIM + 0x508, LCD_SCLK.psel());
        io.write(SPIM + 0x50c, LCD_SI.psel());
        io.write(SPIM + 0x510, 1 << 31);
        // Sharp Table 6-3-1 requires 525 ns of SI hold on each bit.
        io.write(SPIM + 0x524, K500);
        io.write(SPIM + 0x554, 0);
        io.write(SPIM + 0x538, 0);
        Self::check_spi(&io)?;
        Ok(Self {
            io,
            phase: Phase::Idle,
            stalled: false,
        })
    }

    fn check_spi(io: &Io) -> Result<(), Error> {
        if io.read(ENABLE) != 0
            || io.read(SPIM + 0x200) != 0 // no END -> START shortcut
            || io.read(SPIM + 0x524) != K500
            || io.read(SPIM + 0x538) != 0
            || io.read(SPIM + 0x554) != 0
            || io.read(SPIM + 0x508) & 0x8000_003f != LCD_SCLK.psel()
            || io.read(SPIM + 0x50c) & 0x8000_003f != LCD_SI.psel()
            || io.read(SPIM + 0x510) & (1 << 31) == 0 // MISO must remain disconnected
        {
            return Err(Error::Transfer);
        }
        Ok(())
    }

    fn route() -> [(u32, u32); 6] {
        let toggle = 3 | (LCD_VCOM.psel() << 8) | (3 << 16);
        let disp = 3 | (LCD_DISP.psel() << 8) | (1 << 16);
        [
            (GPIOTE + 0x510, toggle),
            (GPIOTE + 0x514, disp),
            (PPI + 0x510, TICK),
            (PPI + 0x514, GPIOTE),
            (PPI + 0x910, GPIOTE + 0x034),
            (RTC + 0x508, 32768 / (2 * u32::from(VCOM_HZ)) - 1),
        ]
    }

    fn armed(io: &Io) -> bool {
        Self::route().iter().all(|&(reg, value)| io.read(reg) == value)
            && io.read(PPI + 0x504) & 1 != 0
            && io.read(RTC + 0x344) & 1 != 0
            && io.read(CLOCK + 0x418) & 0x10003 == 0x10001
    }

    fn idle_latches(io: &Io) -> bool {
        [LCD_SCS, LCD_SI, LCD_SCLK, LCD_VCOM, LCD_DISP]
            .into_iter()
            .all(|pin| {
                let output = if pin == LCD_DISP { 0x303 } else { 3 };
                io.read(config(pin)) == output && io.read(port(pin) + 0x504) & pin.mask() == 0
            })
    }

    fn check_idle_path(&self) -> Result<(), Error> {
        Self::check_spi(&self.io)?;
        if !Self::idle_latches(&self.io) {
            return Err(Error::Transfer);
        }
        if self.phase == Phase::Running && !Self::armed(&self.io) {
            return Err(Error::Tick);
        }
        Ok(())
    }

    /// Finish a planned shutdown on stable supplies. Consumes the display.
    /// This checks registers, never the actual glass or power rails. It does
    /// not remove power. On any error withhold shutdown and require reset.
    ///
    /// # Safety
    ///
    /// With no transfers in progress, PRIMASK
    /// set, stable power and the claim contract still in force. Also reserve
    /// IRQ 36 exclusively. Keep the resources reserved until reset and both
    /// supplies stable throughout. Never rely on this for sudden power loss.
    pub unsafe fn prepare_power_off(mut self) -> Result<(), Error> {
        if self.stalled {
            return Err(Error::Stalled);
        }
        if self.phase != Phase::Running {
            return Err(Error::Mode);
        }
        self.check_idle_path()?;
        let io = &mut self.io;
        let before = io.read(super::refresh::COUNTER);
        // Clear a stale TICK. Allow a genuine tick at the first write.
        let cleared = (0..2).any(|_| {
            io.write(TICK, 0);
            io.read(TICK) == 0
        });
        if !cleared || !event(io, TICK, 1_000_000) {
            return Err(Error::Tick);
        }
        // The event alone cannot distinguish a running RTC from a stuck
        // flag. One increment may have raced the clear, including at wrap.
        let ticks = super::refresh::elapsed(io.read(super::refresh::COUNTER), before);
        if !(1..=2).contains(&ticks) {
            return Err(Error::Tick);
        }

        // T5 with DISP high and inversion active. clear_memory also
        // waits past T7 (one SCLK) after SCS falls. Keep the autonomous
        // route intact on any clear, DMA or disconnect failure.
        self.scrub()?;
        let io = &mut self.io;
        if !Self::armed(io) || !Self::idle_latches(io) {
            return Err(Error::Tick);
        }
        io.write(PPI + 0x508, 1); // CHENCLR, channel 0 only
        if io.read(PPI + 0x504) & 1 != 0 {
            return Err(Error::Tick);
        }

        // Retain GPIOTE ownership while RTC2 stops and a last PPI task
        // drains. Even a final high EXTCOMIN pulse must last >= 2 us.
        let stopped = super::refresh::stop(io);
        io.write(GPIOTE + 0x510, 0); // EXTCOMIN back to its low GPIO latch
        io.read(GPIOTE + 0x510);
        io.write(GPIOTE + 0x514, 0); // then DISP
        let released = io.read(GPIOTE + 0x514) == 0
            && io.read(GPIOTE + 0x510) == 0
            && io.read(PPI + 0x504) & 1 == 0
            && Self::idle_latches(io);
        // T6 begins only after the last control has been driven low.
        io.wait_us(35);
        if !stopped || !released {
            return Err(Error::Tick);
        }
        Ok(())
    }

    pub(super) fn scrub(&mut self) -> Result<(), Error> {
        // Settings can change during the tick wait. Check again before T5,
        // then before disconnecting pins would hide a bad assignment.
        self.check_idle_path()?;
        w1_bsp::display::clear_memory(self)?;
        self.check_idle_path()?;
        let io = &mut self.io;
        // Disconnect SCK and MOSI to their idle low GPIO latches.
        // Discard ENDRX, END, ENDTX and STARTED.
        for offset in [0x548, 0x544, 0x110, 0x118, 0x120, 0x14c] {
            io.write(SPIM + offset, 0);
            if io.read(SPIM + offset) != 0 {
                return Err(Error::Transfer);
            }
        }
        for offset in [0x508, 0x50c] {
            io.write(SPIM + offset, 1 << 31);
            if io.read(SPIM + offset) & (1 << 31) == 0 {
                return Err(Error::Transfer);
            }
        }
        Ok(())
    }

    fn send(&mut self, chunk: &[u8]) -> Result<(), Error> {
        let io = &mut self.io;
        let address = io.stage(chunk);
        io.write(SPIM + 0x544, address);
        io.write(SPIM + 0x548, chunk.len() as u32);
        io.write(END, 0);
        if io.read(END) != 0
            || io.read(ENABLE) != 7
            || io.read(port(LCD_SCS) + 0x504) & LCD_SCS.mask() == 0
            || io.read(SPIM + 0x544) != address
            || io.read(SPIM + 0x548) != chunk.len() as u32
        {
            return Err(Error::Transfer);
        }
        io.write(SPIM + 0x010, 1);
        // At least 500 us of polling at 64 MHz for up to 320 us on the wire.
        if !event(io, END, 32_000) {
            io.write(STOPPED, 0);
            let cleared = io.read(STOPPED) == 0;
            io.write(SPIM + 0x014, 1);
            // Release SCS before waiting for STOPPED so an unresponsive
            // peripheral cannot also delay COM inversion through that wait.
            io.wait_us(3);
            set(io, LCD_SCS, false);
            if !cleared || !event(io, STOPPED, MAX_POLLS) {
                self.stalled = true;
                return Err(Error::Stalled);
            }
            return Err(Error::Transfer);
        }
        if io.read(SPIM + 0x54c) != chunk.len() as u32 {
            return Err(Error::Transfer);
        }
        Ok(())
    }
}

impl Panel for Lcd {
    type Error = Error;

    fn select(&mut self, high: bool) -> Result<(), Error> {
        let asserted = |io: &Io| io.read(port(LCD_SCS) + 0x504) & LCD_SCS.mask() != 0;
        if self.stalled {
            if !high {
                set(&mut self.io, LCD_SCS, false);
            }
            return Err(Error::Stalled);
        }
        if high {
            if self.phase == Phase::Failed {
                return Err(Error::Mode);
            }
            self.check_idle_path()?;
            self.io.write(ENABLE, 7);
            set(&mut self.io, LCD_SCS, true);
            return if asserted(&self.io) && self.io.read(ENABLE) == 7 {
                Ok(())
            } else {
                Err(Error::Transfer)
            };
        }

        // Bound the retry to deassertion. A missed low interval can
        // concatenate two lines, so even a successful retry invalidates
        // the transaction. A persistent failure blocks further transfers.
        for attempt in 0..2 {
            set(&mut self.io, LCD_SCS, false);
            self.io.write(ENABLE, 0);
            if !asserted(&self.io) && self.io.read(ENABLE) == 0 {
                if attempt != 0 {
                    return Err(Error::Transfer);
                }
                return self.check_idle_path();
            }
        }
        self.stalled = true;
        Err(Error::Stalled)
    }

    fn write(&mut self, bytes: &[u8]) -> Result<(), Error> {
        if self.stalled {
            return Err(Error::Stalled);
        }
        for chunk in bytes.chunks(MAX_WRITE) {
            self.send(chunk)?;
        }
        Ok(())
    }

    fn delay_us(&mut self, micros: u16) {
        self.io.wait_us(micros);
    }

    fn enable(&mut self, vcom_hz: u16) -> Result<(), Error> {
        if self.stalled {
            return Err(Error::Stalled);
        }
        if vcom_hz != VCOM_HZ || self.phase != Phase::Idle {
            return Err(Error::Mode);
        }
        self.phase = Phase::Failed;
        let io = &mut self.io;
        if !Self::idle_latches(io) || io.read(ENABLE) != 0 {
            return Err(Error::Transfer);
        }
        // The first tick raises both pins together. Repeated SET keeps DISP high.
        for (register, value) in Self::route() {
            io.write(register, value);
        }
        io.write(PPI + 0x504, 1);
        io.write(TICK, 0);
        io.write(RTC + 0x344, 1);
        // Don't let a stale TICK or a missing toggle path enable DISP.
        let armed = Self::armed(io) && io.read(TICK) == 0;
        if armed {
            io.write(RTC, 1);
        }
        // An event on its own does not confirm that both output paths
        // survived the wait for the first edge.
        if !armed || !event(io, TICK, 1_000_000) || !Self::armed(io) || !Self::idle_latches(io) {
            io.write(PPI + 0x508, 1);
            io.write(RTC + 0x004, 1);
            io.write(GPIOTE + 0x514, 0);
            io.write(GPIOTE + 0x510, 0);
            return Err(Error::Tick);
        }
        self.phase = Phase::Running;
        Ok(())
    }
}

/// Physical controls independent of the display, including when its clock fails.
pub struct Controls(pub(super) Io);

pub(super) fn key_inputs(io: &mut Io) {
    for key in [KEY1, KEY2, KEY3] {
        io.write(config(key), 0);
    }
}

pub(super) fn key_levels(io: &Io) -> [bool; 3] {
    // One snapshot so a transition between reads cannot synthesize a chord.
    const _: () = assert!(KEY1.port == KEY2.port && KEY2.port == KEY3.port);
    let high = io.read(port(KEY1) + 0x510);
    [KEY1, KEY2, KEY3].map(|pin| high & pin.mask() == 0)
}

fn control_defaults(io: &mut Io) {
    key_inputs(io);
    for pin in [RGB_R, RGB_G, RGB_B] {
        output(io, pin, true);
    }
}

impl Controls {
    /// Configure the three keys and set all four visible LED channels off.
    ///
    /// # Safety
    ///
    /// Call once on D2. Reserve the three key GPIOs, FLASH and RGB pins
    /// exclusively. These outputs require independent hardware current limits.
    #[cfg(not(test))]
    pub unsafe fn claim() -> Self {
        Self::configure(Io)
    }

    pub(super) fn configure(mut io: Io) -> Self {
        output(&mut io, FLASH, false);
        control_defaults(&mut io);
        Self(io)
    }

    /// Logical pressed states in the order expected by `w1_bsp::buttons::Buttons`.
    pub fn pressed(&self) -> [bool; 3] {
        key_levels(&self.0)
    }

    /// Set the top-facing white LED.
    pub fn flashlight(&mut self, on: bool) {
        set(&mut self.0, FLASH, on);
    }

    /// Indicate a terminal fault once, even without LFCLK or LCD.
    ///
    /// Two red pulses mean clock or timer trouble. Three mean LCD mode
    /// or transport failure. Durations are lower bounds from the CPU loop.
    /// Use only on a powered board before parking for reset.
    pub fn signal_fault(&mut self, fault: Error) {
        let count = match fault {
            Error::Clock | Error::Tick => 2,
            Error::Mode | Error::Transfer | Error::Stalled => 3,
        };
        self.rgb(false, false, false);
        for _ in 0..count {
            self.rgb(true, false, false);
            self.0.wait_us(40_000);
            self.rgb(false, false, false);
            self.0.wait_us(40_000);
        }
    }

    /// Set the individual red, green and blue channels.
    pub fn rgb(&mut self, red: bool, green: bool, blue: bool) {
        for (pin, on) in [(RGB_R, red), (RGB_G, green), (RGB_B, blue)] {
            set(&mut self.0, pin, !on);
        }
    }
}
