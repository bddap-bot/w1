//! Board test. Runs each function alone, then all of them at once.
//!
//! Each result appears on the display and in a [`Report`] at the start of
//! RAM, which a debug probe can read while the test runs.
use crate::{
    adapter::{config, is_high, set, shed_loads_on_power_fail, start_hfxo, supply_failed, supply_recovered, FLOATING, INPUT, PULL_UP},
    stopwatch::Stopwatch,
    ticker::{elapsed, HZ},
    Beacon, Controls, Error, Infrared, Io, Lcd, Microphone, SensorBus, Sounder, Ticker,
};
use w1_bsp::{
    battery::{self, Charger, CUTOFF_MV},
    display::{Color, Display},
    face, font,
    ir::Command,
    light::{self, Integration},
    motion, pins::*,
    sensors::{self, PARTS},
    sound::Output as _,
};

const PASS: u32 = 1;
const FAIL: u32 = 2;
const PULL_DOWN: u32 = 1 << 2;

/// Names of the tests, in the order of the report.
const NAMES: [&str; COUNT] = [
    "DISPLAY", "KEYS", "GAUGE", "MOTION", "AIR", "FIELD", "LIGHT", "MOT INT", "CRYSTAL", "AUX",
    "SOUND", "MIC", "INFRARED", "FLASH", "RGB", "RADIO", "USB", "ALL",
];
const COUNT: usize = 18;

#[derive(Clone, Copy)]
#[repr(usize)]
enum Test {
    Display,
    Keys,
    /// The five parts of [`PARTS`], in order.
    Gauge,
    Motion,
    Air,
    Field,
    Light,
    MotionInterrupt,
    Crystal,
    Aux,
    Sound,
    Microphone,
    Infrared,
    Flash,
    Rgb,
    Radio,
    Usb,
    All,
}

const MAGIC: u32 = u32::from_le_bytes(*b"W1T1");
const ALL_AT_ONCE: u32 = 1;
const DONE: u32 = 2;

/// Results for a debug probe.
#[repr(C)]
struct Report {
    magic: u32,
    /// 0 for single tests, 1 during the combined test, 2 at the end.
    phase: u32,
    /// 0 pending, 1 pass, 2 fail.
    outcomes: [u32; COUNT],
    /// What each test measured. See the README.
    values: [i32; COUNT],
}

#[link_section = ".report"]
static mut REPORT: Report = Report {
    magic: 0,
    phase: 0,
    outcomes: [0; COUNT],
    values: [0; COUNT],
};

/// How long a question waits before it counts as a failure, in seconds.
const PATIENCE: u32 = 60;
/// Frames of the combined test. Each lasts as long as one recording.
const FRAMES: u32 = 100;
const CODE: Command = Command { address: 0x5a, command: 0x31 };

/// Strength of a 4 kHz tone in a 16 kHz recording, in counts of amplitude.
/// Four samples make one period, so its two phases are plain differences.
fn tone_level(samples: &[i16]) -> i32 {
    let (mut even, mut odd) = (0i64, 0i64);
    for s in samples.chunks_exact(4) {
        even += i64::from(s[0]) - i64::from(s[2]);
        odd += i64::from(s[1]) - i64::from(s[3]);
    }
    let pairs = samples.len() as i64 / 2;
    ((even * even + odd * odd) / (pairs * pairs)).isqrt() as i32
}

/// Least amplitude of the sounder in a recording.
const AUDIBLE: i32 = 30;

/// A tone must stand out from the same recording without it.
fn heard(quiet: i32, tone: i32) -> bool {
    tone >= AUDIBLE && tone >= 4 * quiet
}

/// Microseconds counted in 32 ticks of 1/128 s may be 0.1% off.
fn crystals_agree(micros: u32) -> bool {
    micros.abs_diff(250_000) <= 250
}

/// The panel's limit is 65 Hz, and ten frames a second need 50 Hz.
fn com_fits(micros: u32) -> bool {
    (1_000_000 / 65..=20_000).contains(&micros)
}

struct Bench<'a> {
    report: &'a mut Report,
    lcd: Display<'a, Lcd>,
    controls: Controls,
    ticker: Ticker,
    bus: SensorBus,
    sounder: Sounder,
    mic: Microphone,
    infrared: Infrared,
    /// The supply has failed since this was last cleared.
    dipped: bool,
}

impl Bench<'_> {
    fn record(&mut self, test: Test, passed: bool, value: i32) {
        let outcome = if passed { PASS } else { FAIL };
        // A debug probe reads the report behind the compiler's back.
        unsafe {
            core::ptr::write_volatile(&mut self.report.values[test as usize], value);
            core::ptr::write_volatile(&mut self.report.outcomes[test as usize], outcome);
        }
    }

    fn phase(&mut self, phase: u32) {
        unsafe { core::ptr::write_volatile(&mut self.report.phase, phase) };
    }

    /// Draw the display again after a dip, which may have spoiled it.
    fn recover(&mut self) -> Result<(), Error> {
        if supply_failed(&self.controls.io) {
            self.dipped = true;
            if supply_recovered(&mut self.controls.io) {
                self.lcd.refresh()?;
            }
        }
        Ok(())
    }

    /// Show up to six lines of ten characters.
    fn show(&mut self, lines: &[&str]) -> Result<(), Error> {
        self.recover()?;
        self.lcd.fill(Color::White);
        for (i, line) in lines.iter().enumerate() {
            font::text(&mut self.lcd, 4, 4 + 21 * i as i16, 2, line);
        }
        self.lcd.flush().map(drop)
    }

    fn seconds_since(&self, start: u32) -> u32 {
        elapsed(self.ticker.now(), start) / HZ
    }

    /// Wait for a condition. False once the operator's patience runs out.
    fn until(&mut self, mut met: impl FnMut(&mut Self) -> bool) -> bool {
        let start = self.ticker.now();
        loop {
            if met(self) {
                return true;
            }
            if self.seconds_since(start) >= PATIENCE {
                return false;
            }
            crate::wait_ms(20);
            // The next page reports a display that stays away.
            let _ = self.recover();
        }
    }

    /// Ask for KEY1, yes, or KEY3, no, while `busy` runs every 20 ms.
    fn ask(&mut self, lines: &[&str], busy: impl FnMut(&mut Self, u32)) -> Result<bool, Error> {
        let mut page = ["", "", "", "", "KEY1 = YES", "KEY3 = NO"];
        page[..lines.len()].copy_from_slice(lines);
        self.show(&page)?;
        Ok(self.answer(busy))
    }

    /// Wait for an answer while `busy` runs every 20 ms.
    fn answer(&mut self, mut busy: impl FnMut(&mut Self, u32)) -> bool {
        self.until(|b| b.controls.pressed() == [false; 3]);
        let mut yes = false;
        let mut turn = 0;
        self.until(|b| {
            busy(b, turn);
            turn += 1;
            match b.controls.pressed() {
                [true, false, false] => yes = true,
                [false, false, true] => {}
                _ => return false,
            }
            true
        });
        yes
    }

    fn display(&mut self) -> Result<(), Error> {
        let black = |phase: u32, x: i16, y: i16| match phase {
            0 => true,
            1 => (x + y) % 2 == 0,
            2 => (x + y) % 2 != 0,
            _ => false,
        };
        for phase in 0..4 {
            face::pattern(&mut self.lcd, |x, y| black(phase, x, y));
            self.lcd.refresh()?;
            crate::wait_ms(1000);
        }
        let seen = self.ask(&["BLACK,", "2 X GRAY,", "WHITE", "SHOWN?"], |_, _| {})?;
        let period = self.com_period();
        let good = seen && period.is_some_and(com_fits);
        self.record(Test::Display, good, period.map_or(-1, |micros| micros as i32));
        Ok(())
    }

    /// Microseconds between two rises of COM, without which the glass decays.
    fn com_period(&mut self) -> Option<u32> {
        let io = &mut self.controls.io;
        start_hfxo(io).ok()?;
        let watch = Stopwatch::new(io, 0x4000_a000);
        watch.start(io);
        let (mut before, mut first, mut period) = (true, None, None);
        while period.is_none() && watch.micros(io) < 60_000 {
            let high = is_high(io, COM_SENSE);
            if high && !before {
                let now = watch.micros(io);
                period = first.replace(now).map(|first| now - first);
            }
            before = high;
        }
        watch.stop(io);
        period
    }

    fn keys(&mut self) -> Result<(), Error> {
        let mut working = 0;
        for (i, name) in ["PRESS KEY1", "PRESS KEY2", "PRESS KEY3"].into_iter().enumerate() {
            self.show(&["W1 TEST", "", name])?;
            let mut alone = [false; 3];
            alone[i] = true;
            if self.until(|b| b.controls.pressed() == alone)
                && self.until(|b| b.controls.pressed() == [false; 3])
            {
                working |= 1 << i;
            }
        }
        self.record(Test::Keys, working == 7, working);
        Ok(())
    }

    /// Measure with one part. Returns what it read, or `None`.
    fn measure(&mut self, test: Test) -> Option<i32> {
        let bus = &mut self.bus;
        match test {
            Test::Gauge => {
                let mv = battery::read(bus).ok()?.millivolts;
                (CUTOFF_MV..=4250).contains(&mv).then_some(mv.into())
            }
            Test::Motion => {
                let shift = motion::self_test(bus, crate::wait_ms).ok()?;
                let least = shift.0.into_iter().min().unwrap_or(0);
                shift.passed().then_some(least.into())
            }
            Test::Air => {
                let pascals = sensors::pressure(bus, crate::wait_ms).ok()?.pascals();
                (26_000..=126_000).contains(&pascals).then_some(pascals)
            }
            Test::Field => {
                let field = sensors::compass(bus, crate::wait_ms).ok()?;
                let nt = field.nanoteslas().map(i32::abs);
                let most = nt.into_iter().max().unwrap_or(0);
                (1_000..4_915_050).contains(&most).then_some(most)
            }
            Test::Light => {
                let light = light::measure(bus, Integration::Ms50, crate::wait_ms).ok()?;
                Some(light.clear.into())
            }
            _ => None,
        }
    }

    fn sensors(&mut self) -> Result<(), Error> {
        self.show(&["LAY THE", "WATCH DOWN", "", "DO NOT", "TOUCH IT"])?;
        crate::wait_ms(3000);
        let ids = sensors::read_ids(&mut self.bus);
        face::draw_sensor_ids(&mut self.lcd, ids);
        self.lcd.flush()?;
        let tests = [Test::Gauge, Test::Motion, Test::Air, Test::Field, Test::Light];
        for (i, test) in tests.into_iter().enumerate() {
            let known = ids[i].is_some_and(|id| PARTS[i].matches(id));
            let value = if known { self.measure(test) } else { None };
            self.record(test, value.is_some(), value.unwrap_or(-1));
        }
        // Unread data holds the interrupt pin high. Reading releases it.
        self.controls.io.write(config(MOTION_INT), INPUT);
        let wired = (|| {
            motion::run(&mut self.bus, motion::Rate::Hz12)?;
            motion::announce_data(&mut self.bus)?;
            crate::wait_ms(200);
            let raised = is_high(&self.controls.io, MOTION_INT);
            motion::sample(&mut self.bus)?;
            let released = !is_high(&self.controls.io, MOTION_INT);
            motion::stop(&mut self.bus)?;
            Ok::<_, sensors::Error<Error>>(raised && released)
        })();
        self.record(Test::MotionInterrupt, wired == Ok(true), 0);
        self.controls.io.write(config(MOTION_INT), FLOATING);
        Ok(())
    }

    fn crystal(&mut self) {
        let io = &mut self.controls.io;
        let timed = start_hfxo(io).is_ok();
        let watch = Stopwatch::new(io, 0x4000_a000);
        let first = self.ticker.now();
        while self.ticker.now() == first {}
        let start = self.ticker.now();
        watch.start(io);
        while elapsed(self.ticker.now(), start) < 32 {}
        let micros = watch.micros(io);
        watch.stop(io);
        let good = timed && crystals_agree(micros) && self.ticker.on_crystal();
        self.record(Test::Crystal, good, micros as i32);
    }

    /// Pull each spare pin both ways, then look for a short to the others.
    fn aux(&mut self) {
        const PINS: [Pin; 4] = [AUX1, AUX2, AUX3, AUX4];
        let io = &mut self.controls.io;
        let mut bad = 0;
        for (i, pin) in PINS.into_iter().enumerate() {
            for (pull, level) in [(PULL_UP, true), (PULL_DOWN, false)] {
                io.write(config(pin), pull);
                io.wait_us(100);
                if is_high(io, pin) != level {
                    bad |= 1 << i;
                }
            }
        }
        for (i, pin) in PINS.into_iter().enumerate() {
            set(io, pin, true);
            io.write(config(pin), 1);
            io.wait_us(100);
            if PINS.into_iter().any(|other| other != pin && is_high(io, other)) {
                bad |= 1 << i;
            }
            set(io, pin, false);
            io.write(config(pin), PULL_DOWN);
        }
        for pin in PINS {
            io.write(config(pin), FLOATING);
        }
        self.record(Test::Aux, bad == 0, bad);
    }

    fn listen(&mut self) -> Result<i32, Error> {
        self.mic.start()?;
        Ok(tone_level(self.mic.finish()?))
    }

    fn sound(&mut self) -> Result<(), Error> {
        self.show(&["SOUND AND", "MIC", "", "QUIET", "PLEASE"])?;
        let levels = self.listen().and_then(|quiet| {
            self.sounder.tone(true)?;
            let tone = self.listen();
            self.sounder.tone(false)?;
            Ok((quiet, tone?))
        });
        let ok = levels.is_ok_and(|(quiet, tone)| heard(quiet, tone));
        // Only when the microphone heard nothing must a person say which of
        // the two is at fault.
        let sound = ok
            || self.ask(&["CAN YOU", "HEAR THE", "BEEPS?"], |b, turn| {
                // Errors show up as silence.
                let _ = b.sounder.tone(turn / 10 % 2 == 0);
            })?;
        let sound = self.sounder.tone(false).is_ok() && sound;
        self.record(Test::Sound, sound, 0);
        self.record(Test::Microphone, ok, levels.map_or(-1, |(_, tone)| tone));
        Ok(())
    }

    fn infrared(&mut self) -> Result<(), Error> {
        self.infrared.receiver(true);
        let mut tries = 0;
        let passed = loop {
            if self.infrared.echo(CODE) == Ok(Some(CODE)) {
                break true;
            }
            tries += 1;
            let page = ["HOLD WHITE", "PAPER 5 CM", "ABOVE 12", "OCLOCK"];
            if tries == 4 || !self.ask(&page, |_, _| {})? {
                break false;
            }
        };
        self.infrared.receiver(false);
        self.record(Test::Infrared, passed, tries);
        Ok(())
    }

    fn lights(&mut self) -> Result<(), Error> {
        self.controls.flashlight(true);
        let seen = self.ask(&["2 WHITE", "LIGHTS", "ON?"], |_, _| {})?;
        self.controls.flashlight(false);
        self.record(Test::Flash, seen, 0);
        let seen = self.ask(&["RED, GREEN", "THEN BLUE?"], |b, turn| {
            let color = turn / 25 % 3;
            b.controls.rgb(color == 0, color == 1, color == 2);
        })?;
        self.controls.rgb(false, false, false);
        self.record(Test::Rgb, seen, 0);
        Ok(())
    }

    fn radio(&mut self, beacon: &mut Result<Beacon, Error>) -> Result<(), Error> {
        let mut sent = beacon.is_ok();
        let seen = match beacon {
            Ok(beacon) => self.ask(&["PHONE SCAN", "LISTS", "W1 TEST?"], |_, _| {
                sent &= beacon.advertise().is_ok();
            })?,
            Err(_) => false,
        };
        self.record(Test::Radio, seen && sent, sent.into());
        Ok(())
    }

    fn usb(&mut self) -> Result<(), Error> {
        let mut passed = true;
        for (line, wanted) in [("UNPLUG USB", false), ("PLUG IN", true)] {
            self.show(&["CHARGER", "", line, if wanted { "USB" } else { "" }])?;
            passed &= self.until(|b| match b.controls.charger() {
                Charger::Unplugged => !wanted,
                Charger::Idle | Charger::Charging => wanted,
                Charger::Fault => false,
            });
        }
        self.record(Test::Usb, passed, 0);
        Ok(())
    }

    /// Turn every load off.
    fn quiet(&mut self) -> Result<(), Error> {
        self.controls.flashlight(false);
        self.controls.rgb(false, false, false);
        self.infrared.receiver(false);
        self.sounder.tone(false).and(self.infrared.carrier(false))
    }

    /// Run everything together on the pack, with full-screen animation.
    fn all(&mut self, beacon: &mut Result<Beacon, Error>) -> Result<(), Error> {
        self.show(&["ALL AT", "ONCE", "", "UNPLUG USB", "THEN KEY1"])?;
        let mut good = self.answer(|_, _| {})
            && self.controls.charger() == Charger::Unplugged
            && beacon.is_ok();
        self.phase(ALL_AT_ONCE);
        self.recover()?;
        self.dipped = false;
        self.controls.flashlight(true);
        self.controls.rgb(true, true, true);
        self.infrared.receiver(true);
        good &= self.infrared.carrier(true).is_ok();
        good &= self.sounder.tone(true).is_ok();
        let mut least = None;
        for frame in 0..FRAMES {
            if supply_failed(&self.controls.io) {
                break; // the loads are off
            }
            good &= self.mic.start().is_ok();
            face::pattern(&mut self.lcd, |x, y| (x / 8 + y / 8 + frame as i16) % 2 == 0);
            self.lcd.refresh()?;
            if let Ok(beacon) = beacon {
                good &= beacon.advertise().is_ok();
            }
            let ids = sensors::read_ids(&mut self.bus);
            good &= PARTS.iter().zip(ids).all(|(part, id)| id.is_some_and(|id| part.matches(id)));
            good &= self.mic.finish().is_ok_and(|samples| tone_level(samples) >= AUDIBLE);
            if let Ok(reading) = battery::read(&mut self.bus) {
                let mv = i32::from(reading.millivolts);
                least = Some(least.map_or(mv, |least: i32| least.min(mv)));
                // Kept for the next start in case the supply collapses.
                let kept = &mut self.report.values[Test::All as usize];
                unsafe { core::ptr::write_volatile(kept, least.unwrap_or(mv)) };
            }
        }
        good &= self.quiet().is_ok();
        self.recover()?;
        good &= !self.dipped;
        let seen = self.ask(&["SQUARES", "MOVED AND", "LIGHTS", "STAYED ON?"], |_, _| {})?;
        self.record(Test::All, good && seen, least.unwrap_or(-1));
        Ok(())
    }

    fn summary(&mut self) -> Result<(), Error> {
        self.lcd.fill(Color::White);
        let failed = self.report.outcomes.iter().filter(|&&o| o != PASS).count();
        font::text(&mut self.lcd, 4, 2, 2, if failed == 0 { "PASSED" } else { "FAILED" });
        font::number(&mut self.lcd, 88, 2, 2, 2, failed as u32);
        for (i, name) in NAMES.into_iter().enumerate() {
            let (left, top) = (2 + 64 * (i / 9) as i16, 22 + 10 * (i % 9) as i16);
            let passed = self.report.outcomes[i] == PASS;
            font::glyph(&mut self.lcd, left, top, 1, if passed { font::PASS } else { font::FAIL });
            font::text(&mut self.lcd, left + 8, top, 1, name);
        }
        font::text(&mut self.lcd, 2, 116, 1, "RECOVERY RESTARTS IT");
        self.lcd.refresh()?;
        self.phase(DONE);
        Ok(())
    }

    fn run(&mut self) -> Result<(), Error> {
        self.keys()?;
        self.display()?;
        self.sensors()?;
        self.crystal();
        self.aux();
        self.sound()?;
        self.infrared()?;
        self.lights()?;
        let mut beacon = Beacon::configure(Io::default());
        self.radio(&mut beacon)?;
        self.usb()?;
        self.all(&mut beacon)?;
        self.summary()
    }
}

/// Run every test, then stay on the summary.
///
/// # Safety
///
/// Only the reset handler's `main` may call this, with every peripheral in
/// its reset state.
pub unsafe fn run_selftest() -> ! {
    unsafe { crate::reset_pins() };
    let mut io = Io::default();
    // Memory can outlast a supply that collapsed for a few milliseconds.
    let report = unsafe { &mut *core::ptr::addr_of_mut!(REPORT) };
    let collapsed =
        report.magic == MAGIC && report.phase == ALL_AT_ONCE && crate::power::lost_supply(&io);
    let least = report.values[Test::All as usize];
    *report = Report { magic: MAGIC, phase: 0, outcomes: [0; COUNT], values: [0; COUNT] };
    crate::power::efficient(&mut io);
    shed_loads_on_power_fail(&mut io);
    let fault = (|| {
        let ticker = Ticker::configure(Io::default())?;
        let mut panel = Lcd::configure(Io::default());
        let lcd = Display::start(&mut panel)?;
        let mut bench = Bench {
            report,
            lcd,
            controls: Controls::configure(Io::default()),
            ticker,
            bus: SensorBus::configure(Io::default()),
            sounder: Sounder::configure(Io::default()),
            mic: Microphone::configure(Io::default()),
            infrared: Infrared::configure(Io::default()),
            dipped: false,
        };
        if collapsed {
            bench.record(Test::All, false, least);
            bench.phase(DONE);
            return bench.show(&["SUPPLY", "FAILED", "UNDER LOAD"]);
        }
        let result = bench.run();
        result.and(bench.quiet())
    })();
    if let Err(fault) = fault {
        Controls::configure(Io::default()).signal_fault(fault);
    }
    crate::adapter::park(&mut io)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::{f64::consts::TAU, vec::Vec};

    fn wave(hz: f64, amplitude: f64, phase: f64) -> Vec<i16> {
        (0..1024)
            .map(|n| (amplitude * (TAU * hz * f64::from(n) / 16_000.0 + phase).sin()) as i16)
            .collect()
    }

    #[test]
    fn only_the_sounder_pitch_counts_as_heard() {
        for phase in [0.0, 0.7, 1.9] {
            let level = tone_level(&wave(4000.0, 1000.0, phase));
            assert!((990..=1001).contains(&level), "{level}");
        }
        for other in [0.0, 50.0, 1000.0, 2000.0, 5000.0, 7000.0] {
            assert!(tone_level(&wave(other, 10_000.0, 0.3)) < 10, "{other} Hz");
        }
        assert!(tone_level(&[i16::MIN; 1024]) == 0);
        assert!(heard(0, 30) && !heard(0, 29) && heard(100, 400) && !heard(100, 399));
    }

    #[test]
    fn crystals_may_differ_by_a_thousandth() {
        for (micros, good) in [(249_749, false), (249_750, true), (250_250, true), (250_251, false)] {
            assert_eq!(crystals_agree(micros), good);
        }
    }

    #[test]
    fn com_stays_within_the_limits_of_the_panel() {
        for (micros, good) in [(15_383, false), (15_384, true), (20_000, true), (20_001, false)] {
            assert_eq!(com_fits(micros), good);
        }
    }

    #[test]
    fn every_test_has_a_name_that_fits_its_column() {
        assert_eq!(Test::All as usize + 1, COUNT);
        assert!(NAMES.iter().all(|name| name.len() <= 9));
    }
}
