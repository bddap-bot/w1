//! A repeating pattern from one PWM peripheral.
use crate::{
    adapter::{event, DISCONNECTED, MAX_POLLS},
    Error, Io,
};
use w1_bsp::pins::Pin;

pub(crate) const CLOCK_HZ: u32 = 16_000_000;

/// High for this many ticks from the start of a period, then low.
pub(crate) const fn high(ticks: u16) -> u16 {
    1 << 15 | ticks
}

/// The levels of both outputs in each period of the pattern.
pub(crate) type Steps = &'static [[u16; 2]];

pub(crate) struct Wave {
    base: u32,
    /// Index of the pattern in static memory.
    slot: usize,
    steps: Steps,
    running: bool,
    stalled: bool,
}

impl Wave {
    /// Play `steps` of `top` ticks each. Stopping waits for the end of a step
    /// and then returns the pins to their low GPIO latches, so the length of
    /// a step bounds how long a failing supply still carries the load.
    pub(crate) fn new(
        io: &mut Io,
        base: u32,
        slot: usize,
        top: u16,
        steps: Steps,
        outputs: [Option<Pin>; 2],
    ) -> Self {
        let [first, second] = outputs.map(|pin| pin.map_or(DISCONNECTED, Pin::psel));
        for (register, value) in [
            (0x504, 0),
            (0x508, u32::from(top)),
            (0x50c, 0),
            (0x510, 1),      // Two channels take each halfword.
            (0x514, 0xffff), // Alternate between both sequences.
            (0x528, 0),
            (0x52c, 0),
            (0x548, 0),
            (0x54c, 0),
            (0x560, first),
            (0x564, DISCONNECTED),
            (0x568, second),
            (0x56c, DISCONNECTED),
        ] {
            io.write(base + register, value);
        }
        Self { base, slot, steps, running: false, stalled: false }
    }

    /// Start or stop. After 131,070 repeats the last step stays.
    pub(crate) fn set(&mut self, io: &mut Io, on: bool) -> Result<(), Error> {
        let stopped = self.base + 0x104;
        if self.stalled {
            return Err(Error::Stalled);
        }
        if on == self.running {
            return Ok(());
        }
        if on {
            let steps = io.stage_wave(self.slot, self.steps);
            for sequence in [0x520, 0x540] {
                io.write(self.base + sequence, steps);
                io.write(self.base + sequence + 4, 2 * self.steps.len() as u32);
            }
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
