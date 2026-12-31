//! One hardware-timed select pulse per SPIM2 transaction.
//!
//! The CPU prepares DMA with SCS low. Once started, TIMER3 drives all
//! three edges through PPI, including deselection if SPIM never signals END.
//! The defaults assume private reset-state resources and masked interrupts.
use super::{event, Error, Io, END, GPIOTE, LCD_SCS, PPI, SPIM};

const TIMER: u32 = 0x4001_a000;
const SELECT: u32 = GPIOTE + 0x518;
const COMPARE: u32 = TIMER + 0x140;
const CAPTURE: u32 = TIMER + 0x54c;
const MASK: u32 = 0b1_1110; // Channels 1..4. Leave RTC2 inversion on 0.
const START_US: u32 = 16;
const ROUTES: [(u32, u32); 4] = [
    (COMPARE, GPIOTE + 0x038),       // SET[2]
    (COMPARE + 4, SPIM + 0x010),     // START
    (COMPARE + 8, GPIOTE + 0x068),   // CLR[2]
    (END, TIMER + 0x04c),            // CAPTURE[3]
];

pub(super) fn idle(io: &Io) -> bool {
    io.read(SELECT) == 0 && io.read(PPI + 0x500) & MASK == 0
}

fn routes(io: &mut Io, install: bool) {
    for (n, (event, task)) in (1..=4).zip(ROUTES) {
        io.write(PPI + 0x510 + 8 * n, if install { event } else { 0 });
        io.write(PPI + 0x514 + 8 * n, if install { task } else { 0 });
        io.write(PPI + 0x910 + 4 * n, 0);
    }
}

fn check_routes(io: &Io) -> bool {
    (1..=4).zip(ROUTES).all(|(n, (event, task))| {
        io.read(PPI + 0x510 + 8 * n) == event
            && io.read(PPI + 0x514 + 8 * n) == task
            && io.read(PPI + 0x910 + 4 * n) == 0
    })
}

fn setup(release: u32) -> [(u32, u32); 8] {
    [
        (TIMER + 0x504, 0), // Timer mode
        (TIMER + 0x508, 0), // 16 bits
        (TIMER + 0x510, 4), // PCLK16M / 16
        (TIMER + 0x200, 1 << 10), // COMPARE2_STOP
        (TIMER + 0x540, 4),
        (TIMER + 0x544, START_US),
        (TIMER + 0x548, release),
        (SELECT, 3 | (LCD_SCS.psel() << 8) | (1 << 16)), // task, OUTINIT low
    ]
}

fn configured(io: &Io, release: u32) -> bool {
    setup(release).iter().all(|&(reg, value)| io.read(reg) == value)
        && check_routes(io) && io.read(PPI + 0x500) & MASK == MASK
}

fn halt(io: &mut Io) -> bool {
    io.write(TIMER + 4, 1);
    io.write(PPI + 0x508, MASK);
    // Drain an in-flight PPI task, then redundantly force the low state.
    io.wait_us(3);
    // nRF52840 anomaly 78. STOP alone can leave the timer drawing current.
    io.write(TIMER + 0x010, 1); // SHUTDOWN
    io.write(GPIOTE + 0x068, 1);
    let off = io.read(PPI + 0x500) & MASK == 0;
    routes(io, false);
    off
}

/// Leave no comparison events, stop shortcut or transfer times for an app.
pub(super) fn retire(io: &mut Io) -> Result<(), Error> {
    if !idle(io) {
        return Err(Error::Transfer);
    }
    for offset in [0x200, 0x540, 0x544, 0x548, 0x54c, 0x140, 0x144, 0x148, 0x14c] {
        io.write(TIMER + offset, 0);
        if io.read(TIMER + offset) != 0 {
            return Err(Error::Transfer);
        }
    }
    for n in 1..=4 {
        if io.read(PPI + 0x510 + 8 * n) != 0
            || io.read(PPI + 0x514 + 8 * n) != 0
            || io.read(PPI + 0x910 + 4 * n) != 0
        {
            return Err(Error::Transfer);
        }
    }
    Ok(())
}

pub(super) fn disconnect(io: &mut Io) {
    io.write(SELECT, 0); // Return to the always-low GPIO latch.
}

pub(super) fn run(io: &mut Io, len: usize) -> Result<(), Error> {
    let expected = START_US + 16 * len as u32; // 500 kHz
    let release = expected + 12;
    if !idle(io) {
        return Err(Error::Transfer);
    }
    io.write(TIMER + 4, 1);
    io.wait_us(1);
    io.write(TIMER + 0x00c, 1);
    for (reg, value) in setup(release) {
        io.write(reg, value);
    }
    io.write(CAPTURE, 0xffff);
    for offset in [0, 4, 8] {
        io.write(COMPARE + offset, 0);
    }
    routes(io, true);
    io.write(PPI + 0x504, MASK);
    if !configured(io, release) || io.read(CAPTURE) != 0xffff
        || [0, 4, 8].iter().any(|&k| io.read(COMPARE + k) != 0)
        || io.read(END) != 0
    {
        return if halt(io) { Err(Error::Transfer) } else { Err(Error::Stalled) };
    }

    // The only CPU launch. Never issue START to SPIM directly. No event
    // or software on the SPI completion path is needed to release SCS.
    io.write(TIMER, 1);
    let finished = event(io, COMPARE + 8, 32_000);
    let seen = io.read(CAPTURE);
    let valid = finished && io.read(COMPARE) == 1 && io.read(COMPARE + 4) == 1
        && configured(io, release) && (expected - 1..=release - 4).contains(&seen);
    let off = halt(io);
    if io.read(END) != 1 {
        // STOPPED alone cannot confirm anything if it was already set.
        io.write(SPIM + 0x104, 0);
        let cleared = io.read(SPIM + 0x104) == 0;
        io.write(SPIM + 0x014, 1);
        if !cleared || !event(io, SPIM + 0x104, super::MAX_POLLS) || !off {
            return Err(Error::Stalled);
        }
        return Err(Error::Transfer);
    }
    if !off {
        return Err(Error::Stalled);
    }
    if !valid || io.read(SPIM + 0x54c) != len as u32 {
        return Err(Error::Transfer);
    }
    Ok(())
}
