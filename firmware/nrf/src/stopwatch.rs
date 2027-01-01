//! Microseconds from one TIMER, as exact as the running HFCLK.
use crate::Io;

pub(crate) struct Stopwatch(u32);

impl Stopwatch {
    pub(crate) fn new(io: &mut Io, base: u32) -> Self {
        io.write(base + 0x504, 0);
        io.write(base + 0x508, 3); // 32 bits
        io.write(base + 0x510, 4); // 1 MHz
        Self(base)
    }

    pub(crate) fn start(&self, io: &mut Io) {
        io.write(self.0 + 0x00c, 1);
        io.write(self.0, 1);
    }

    pub(crate) fn micros(&self, io: &mut Io) -> u32 {
        io.write(self.0 + 0x040, 1);
        io.read(self.0 + 0x540)
    }

    pub(crate) fn stop(&self, io: &mut Io) {
        io.write(self.0 + 0x004, 1);
        // Nordic anomaly 78: STOP alone leaves the timer drawing current.
        io.write(self.0 + 0x010, 1);
    }
}
