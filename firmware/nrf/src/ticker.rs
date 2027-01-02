//! The 128 Hz wall clock on RTC2 and its wake-up.
use crate::{
    adapter::{self, prepare_rtc},
    Error, Io,
};

const RTC: u32 = 0x4002_4000;
const COUNTER: u32 = RTC + 0x504;
const PRESCALER: u32 = RTC + 0x508;
const COMPARE: u32 = RTC + 0x140;
const ISER1: u32 = 0xe000_e104;
const ICPR1: u32 = 0xe000_e284;
const IRQ: u32 = 1 << (36 - 32);

/// Ticks per second.
pub(crate) const HZ: u32 = 128;
/// Sharp LD-26X06A asks for new data at least every two hours.
pub(crate) const REWRITE: u32 = 60 * 60 * HZ;
pub(crate) const MASK: u32 = 0xff_ffff;

pub(crate) fn elapsed(now: u32, start: u32) -> u32 {
    now.wrapping_sub(start) & MASK
}

/// A running 32.768 kHz crystal, counted in 1/128 s.
pub struct Ticker(pub(crate) Io);

impl Ticker {
    /// Start the crystal and wait for the first tick.
    ///
    /// # Safety
    ///
    /// Call once. Owns RTC2 and its interrupt line, which only wakes the
    /// processor.
    pub unsafe fn claim() -> Result<Self, Error> {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Result<Self, Error> {
        prepare_rtc(&mut io, RTC)?;
        io.write(PRESCALER, 32_768 / HZ - 1);
        io.write(RTC, 1);
        let first = io.read(COUNTER);
        if (0..2_000_000).all(|_| io.read(COUNTER) == first) {
            return Err(Error::Tick);
        }
        Ok(Self(io))
    }

    /// Ticks since start, modulo 2²⁴.
    pub fn now(&self) -> u32 {
        self.0.read(COUNTER)
    }

    /// Whether the crystal still drives the counter.
    #[cfg_attr(not(any(feature = "clock", feature = "selftest")), allow(dead_code))]
    pub(crate) fn on_crystal(&self) -> bool {
        adapter::on_crystal(&self.0)
    }

    /// Arm a wake-up `delay` ticks after `start`. False if it has passed.
    pub(crate) fn arm(&mut self, start: u32, delay: u32) -> bool {
        let io = &mut self.0;
        io.write(COMPARE, 0);
        io.read(COMPARE);
        io.write(ICPR1, IRQ);
        io.write(ISER1, IRQ);
        io.write(RTC + 0x304, 1 << 16);
        let spent = elapsed(io.read(COUNTER), start);
        if spent >= delay {
            return false;
        }
        // A compare value one tick ahead may never match.
        let target = delay.max(spent + 3);
        io.write(RTC + 0x540, (start + target) & MASK);
        elapsed(io.read(COUNTER), start) < target
    }

    /// Sleep for a short delay in 1/128 s ticks.
    pub fn wait_ticks(&mut self, ticks: u16) {
        let start = self.now();
        while self.arm(start, ticks.into()) { self.0.sleep(); }
    }

    /// Sleep until a still image is due for rewriting.
    pub fn wait_for_rewrite(&mut self) {
        let start = self.now();
        while self.arm(start, REWRITE) {
            self.0.sleep();
        }
    }
}
