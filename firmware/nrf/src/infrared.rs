//! Infrared remote codes: the carrier from PWM0 and the demodulating
//! receiver, timed by TIMER1.
use crate::{
    adapter::{config, is_high, set, FLOATING, INPUT},
    pwm::{high, Wave, CLOCK_HZ},
    stopwatch::Stopwatch,
    Error, Io,
};
use w1_bsp::{
    ir::{Command, Pulses, CARRIER_HZ},
    pins::{IR_EN, IR_RX, IR_TX},
};

const PERIOD: u16 = (CLOCK_HZ / CARRIER_HZ) as u16;
/// On for a quarter of each period.
const CARRIER: [[u16; 2]; 1] = [[high(PERIOD / 4), high(0)]];
/// Time the receiver needs after its supply comes up.
const SETTLE_MS: u16 = 10;
/// A gap longer than any inside a frame, in microseconds.
const IDLE: u32 = 12_000;

/// The infrared emitter and receiver.
pub struct Infrared {
    pub(crate) io: Io,
    carrier: Wave,
    watch: Stopwatch,
}

/// Lengths of alternating marks and spaces, starting at the first mark.
struct Trace {
    pulses: Pulses,
    edges: usize,
    last: u32,
    mark: bool,
}

impl Trace {
    fn sample(&mut self, now: u32, mark: bool) {
        if mark == self.mark {
            return;
        }
        if let Some(pulse) = self.edges.checked_sub(1).and_then(|i| self.pulses.get_mut(i)) {
            *pulse = now.wrapping_sub(self.last).min(0xffff) as u16;
        }
        self.edges += 1;
        self.last = now;
        self.mark = mark;
    }

    fn ended(&self, now: u32) -> bool {
        self.edges > 0 && !self.mark && now.wrapping_sub(self.last) > IDLE
    }

    fn command(&self) -> Option<Command> {
        (self.edges == self.pulses.len() + 1)
            .then(|| Command::decode(&self.pulses))
            .flatten()
    }
}

impl Infrared {
    /// Take the emitter and receiver, both off.
    ///
    /// # Safety
    ///
    /// Call once, after [`crate::reset_pins`]. Owns PWM0 and TIMER1.
    pub unsafe fn claim() -> Self {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Self {
        let carrier = Wave::new(&mut io, 0x4001_c000, 1, PERIOD, &CARRIER, [Some(IR_TX), None]);
        let watch = Stopwatch::new(&mut io, 0x4000_9000);
        Self { io, carrier, watch }
    }

    /// Switch the unmodulated 38 kHz carrier.
    pub fn carrier(&mut self, on: bool) -> Result<(), Error> {
        self.carrier.set(&mut self.io, on)
    }

    /// Power the receiver. Returns once it has settled.
    pub fn receiver(&mut self, on: bool) {
        self.io.write(config(IR_RX), if on { INPUT } else { FLOATING });
        set(&mut self.io, IR_EN, on);
        if on {
            self.io.wait_ms(SETTLE_MS);
        }
    }

    /// Send a code.
    pub fn send(&mut self, command: Command) -> Result<(), Error> {
        self.exchange(&command.encode(), 0).map(drop)
    }

    /// Wait up to `timeout_us` for the start of a code. Power the receiver
    /// first.
    pub fn receive(&mut self, timeout_us: u32) -> Result<Option<Command>, Error> {
        self.exchange(&[], timeout_us)
    }

    /// Send a code and return what the receiver heard meanwhile. Power the
    /// receiver first.
    pub fn echo(&mut self, command: Command) -> Result<Option<Command>, Error> {
        self.exchange(&command.encode(), 2 * IDLE)
    }

    fn now(&mut self) -> u32 {
        self.watch.micros(&mut self.io)
    }

    fn exchange(&mut self, send: &[u16], listen_us: u32) -> Result<Option<Command>, Error> {
        let mut trace = Trace { pulses: [0; 67], edges: 0, last: 0, mark: false };
        self.watch.start(&mut self.io);
        let mut deadline = self.now();
        for (i, &length) in send.iter().enumerate() {
            self.carrier(i % 2 == 0)?;
            deadline = deadline.wrapping_add(length.into());
            while deadline.wrapping_sub(self.now()) as i32 > 0 {
                let (now, mark) = (self.now(), !is_high(&self.io, IR_RX));
                trace.sample(now, mark);
            }
        }
        self.carrier(false)?;
        deadline = deadline.wrapping_add(listen_us);
        loop {
            let (now, mark) = (self.now(), !is_high(&self.io, IR_RX));
            trace.sample(now, mark);
            let late = deadline.wrapping_sub(now) as i32 <= 0;
            if trace.ended(now) || late && (trace.edges == 0 || listen_us == 0) {
                break;
            }
            // A stuck receiver must not hold the caller.
            if now.wrapping_sub(deadline) as i32 > 100_000 {
                break;
            }
        }
        self.watch.stop(&mut self.io);
        Ok(trace.command())
    }
}
