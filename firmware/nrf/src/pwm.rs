//! A continuous square wave from one PWM peripheral.
use crate::{
    adapter::{event, DISCONNECTED, MAX_POLLS},
    Error, Io,
};
use w1_bsp::pins::Pin;

/// Starts the period high, in place of low.
const HIGH_FIRST: u16 = 1 << 15;

pub(crate) struct Wave {
    base: u32,
    /// Index of the sequence word in static memory.
    slot: usize,
    top: u16,
    running: bool,
    stalled: bool,
}

impl Wave {
    /// The first output is high for half of each period and the second one,
    /// if any, for the other half.
    pub(crate) fn new(io: &mut Io, base: u32, slot: usize, hz: u32, outputs: [Option<Pin>; 2]) -> Self {
        let [first, second] = outputs.map(|pin| pin.map_or(DISCONNECTED, Pin::psel));
        let top = (16_000_000 / hz) as u16;
        for (register, value) in [
            (0x504, 0),
            (0x508, u32::from(top)),
            (0x50c, 0),
            (0x510, 1), // Two channels take each halfword.
            (0x514, 0),
            (0x528, 0),
            (0x52c, 0),
            (0x560, first),
            (0x564, DISCONNECTED),
            (0x568, second),
            (0x56c, DISCONNECTED),
        ] {
            io.write(base + register, value);
        }
        Self { base, slot, top, running: false, stalled: false }
    }

    /// Start or stop. The wave repeats until stopped, and the pins then
    /// return to their low GPIO latches.
    pub(crate) fn set(&mut self, io: &mut Io, on: bool) -> Result<(), Error> {
        let stopped = self.base + 0x104;
        if self.stalled {
            return Err(Error::Stalled);
        }
        if on == self.running {
            return Ok(());
        }
        if on {
            let half = self.top / 2;
            let words = io.stage_wave(self.slot, [half | HIGH_FIRST, half]);
            io.write(self.base + 0x520, words);
            io.write(self.base + 0x524, 2);
            io.write(stopped, 0);
            io.write(self.base + 0x500, 1);
            io.write(self.base + 0x008, 1);
        } else {
            io.write(self.base + 0x004, 1);
            if !event(io, stopped, MAX_POLLS) {
                self.stalled = true;
                return Err(Error::Stalled);
            }
            io.write(self.base + 0x500, 0);
        }
        self.running = on;
        Ok(())
    }
}
