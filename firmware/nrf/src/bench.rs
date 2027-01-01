use super::adapter::{config, event, restore_pins, CLOCK, GPIOTE};
use super::refresh::{elapsed, schedule, HZ, REFRESH_TICKS};
#[cfg(not(test))]
use super::refresh::COUNTER;
#[cfg(test)]
use super::refresh::MASK;
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use super::{Controls, MotionBus};
use w1_bsp::{
    buttons::{Buttons, Key},
    display::{Color, Display, Panel, SIDE},
    face,
    motion::{Motion, Rate, SelfTest},
    pins::*,
};

const MINUTE: u32 = 60 * HZ;
const DAY: u32 = 1440 * MINUTE;
const PORT: u32 = GPIOTE + 0x17c;
const PORT_IRQ: u32 = 1 << 31;
const ISER0: u32 = 0xe000_e100;
const ICER0: u32 = 0xe000_e180;
const ICPR0: u32 = 0xe000_e280;
const GPIO_IRQ: u32 = 1 << 6;

pub(super) fn initialize(io: &mut Io) -> [bool; 2] {
    restore_pins(io);
    let routed = super::recovery::routed(io);
    io.write(CLOCK + 0x100, 0);
    io.write(CLOCK, 1);
    let started = event(io, CLOCK + 0x100, 640_000);
    io.wait_us(1000);
    let crystal = started && io.read(CLOCK + 0x40c) & 0x10001 == 0x10001;
    io.write(CLOCK + 4, 1);
    [routed, crystal]
}

pub(super) fn check_motion(bus: &mut MotionBus) -> bool {
    Motion::start(bus, Rate::Hz1)
        .and_then(Motion::power_down)
        .is_ok()
}

fn configure_wake(io: &mut Io, levels: Option<[bool; 3]>) {
    io.write(GPIOTE + 0x308, PORT_IRQ);
    io.read(GPIOTE + 0x304);
    for (index, pin) in [KEY1, KEY2, KEY3].into_iter().enumerate() {
        let sense = match levels {
            Some(keys) if keys[index] => 2, // active low, wake on release
            Some(_) => 3,                   // wake on press
            None => 0,
        };
        io.write(config(pin), sense << 16);
    }
    io.write(PORT, 0);
    io.read(PORT);
    io.write(ICPR0, GPIO_IRQ);
}

pub(super) fn wait(controls: &mut Controls, raw: [bool; 3], start: u32, delay: u32) {
    let io = &mut controls.0;
    // Nordic GPIOTE "Port event". Mask before changing SENSE. DETECT
    // may set PORT as soon as the new level is configured.
    configure_wake(io, Some(raw));
    io.write(ISER0, GPIO_IRQ);
    io.write(GPIOTE + 0x304, PORT_IRQ);
    // Resample every key in case we cleared a real transition. A later
    // pending interrupt can wake WFI even with PRIMASK set.
    if schedule(io, start, delay) && controls.pressed() == raw {
        controls.0.sleep();
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Mode {
    #[default]
    Seconds,
    Minutes,
    Diagnostic,
    White,
    Black,
    Checker,
    Inverse,
    Sensors,
    Still,
    Motion,
}

#[derive(Default)]
struct Watch {
    day: u32,
    uptime: u64,
    last: u32,
    buttons: Buttons,
    repeat: [Option<u64>; 2],
    mode: Mode,
    shown: Option<(Mode, u32)>,
    pack_mv: Option<u16>,
    rgb_start: Option<u32>,
    ids: [Option<u8>; 3],
    settle_until: Option<u64>,
    motion_test: Option<SelfTest>,
}

impl Watch {
    // Use the original RTC deadline even after late or spurious wakes.
    // A page change turns D4 off before any fallible display transfer.
    fn rgb(&mut self, start: bool, set: impl FnOnce(bool, bool, bool)) -> Option<u32> {
        const SLOT: u32 = HZ / 4;
        let white = self.mode == Mode::White && self.shown == Some((Mode::White, 0));
        if white && start && self.rgb_start.is_none() {
            self.rgb_start = Some(self.last);
        }
        let age = elapsed(self.last, self.rgb_start?);
        if !white || age >= 3 * SLOT {
            self.rgb_start = None;
            set(false, false, false);
            return None;
        }
        let channel = age / SLOT;
        set(channel == 0, channel == 1, channel == 2);
        Some(SLOT - age % SLOT)
    }

    fn step<P: Panel>(
        &mut self,
        lcd: &mut Display<P>,
        counter: u32,
        down: [bool; 3],
        checks: [bool; 3],
        read_pack: impl FnOnce() -> Option<u16>,
        set_rgb: impl FnOnce(bool, bool, bool),
        scan: impl FnOnce() -> [Option<u8>; 3],
        measure_motion: impl FnOnce() -> Option<SelfTest>,
    ) -> Result<u32, P::Error> {
        let delta = elapsed(counter, self.last);
        self.last = counter;
        self.day = (self.day + delta) % DAY;
        // Key edits and midnight never defer the maintenance rewrite.
        let period = u64::from(REFRESH_TICKS);
        let previous_hour = self.uptime / period;
        self.uptime += u64::from(delta);
        // Startup just cleared the panel, even with a nonzero RTC epoch.
        let rewrite = self.shown.is_some() && self.uptime / period != previous_hour;
        let now_ms = (self.uptime * 1000 / u64::from(HZ)) as u32;
        let changed = self.buttons.sample(now_ms, down);
        let previous_mode = self.mode;
        let center = changed.pressed(Key::Two);
        let refresh = self.mode == Mode::Diagnostic && changed.pressed(Key::One);
        if center {
            self.mode = match self.mode {
                Mode::Seconds => Mode::Minutes,
                Mode::Minutes => Mode::Diagnostic,
                _ => Mode::Seconds,
            };
        } else if changed.pressed(Key::Three) {
            self.mode = match self.mode {
                Mode::Diagnostic => Mode::White,
                Mode::White => Mode::Black,
                Mode::Black | Mode::Sensors => Mode::Checker,
                Mode::Checker | Mode::Still | Mode::Motion => Mode::Inverse,
                Mode::Inverse => Mode::Diagnostic,
                clock => clock,
            };
        }
        let held = [Key::One, Key::Two, Key::Three].map(|key| self.buttons.held(key));
        let trigger = changed.pressed(Key::One) && held == [true, false, false] && held == down;
        let next_rgb = self.rgb(trigger, set_rgb);
        // Enter only from a settled black page. A chord or a held key on
        // entry cannot turn on U8. Retry only on a new upper press.
        if trigger
            && matches!(self.mode, Mode::Black | Mode::Sensors)
            && self.shown == Some((self.mode, 0))
        {
            self.ids = scan();
            self.mode = Mode::Sensors;
            self.shown = None;
        }
        // Let go of the board before comparing gravity with self-test.
        // Any raw button activity restarts the quiet period. Leaving the
        // page cancels it, including a key edge exactly at the deadline.
        if trigger
            && matches!(self.mode, Mode::Checker | Mode::Motion)
            && self.shown == Some((self.mode, 0))
        {
            self.motion_test = None;
            self.mode = Mode::Still;
        }
        if self.mode != Mode::Still || held != [false; 3] || down != held {
            self.settle_until = None;
        } else {
            let deadline = *self.settle_until.get_or_insert(self.uptime + u64::from(HZ));
            if self.uptime >= deadline {
                self.settle_until = None;
                self.motion_test = measure_motion();
                self.mode = Mode::Motion;
            }
        }
        // Keep the snapshot while inspecting the display. The divider only
        // runs on entry from the clock or a fresh upper press on the overview.
        if self.mode == Mode::Diagnostic && (center || refresh) {
            self.pack_mv = read_pack();
        }
        let clock = matches!(self.mode, Mode::Seconds | Mode::Minutes);
        for (key, repeat) in [Key::One, Key::Three].into_iter().zip(&mut self.repeat) {
            if !clock || center || !self.buttons.held(key) {
                *repeat = None;
                continue;
            }
            if changed.pressed(key) {
                *repeat = Some(self.uptime + u64::from(3 * HZ / 4));
            } else if repeat.is_some_and(|next| self.uptime >= next) {
                *repeat = Some(self.uptime + u64::from(HZ / 8));
            } else {
                continue;
            }
            if key == Key::One {
                self.day = (self.day + 60 * MINUTE) % DAY;
            } else {
                let minute = (self.day / MINUTE + 1) % 60;
                self.day = (self.day / (60 * MINUTE) * 60 + minute) * MINUTE;
            }
        }
        let interval = if self.mode == Mode::Seconds {
            HZ
        } else {
            MINUTE
        };
        let value = match self.mode {
            Mode::Seconds | Mode::Minutes => self.day / interval,
            Mode::Diagnostic => held
                .into_iter()
                .fold(0, |bits, k| (bits << 1) | u32::from(k)),
            _ => 0,
        };
        let changed_page = self.shown != Some((self.mode, value));
        if changed_page {
            self.draw(lcd, checks, held);
        }
        // A settled page change restores even untouched columns after
        // panel memory loss. Ordinary clock ticks still use dirty lines.
        if rewrite || previous_mode != self.mode {
            lcd.refresh()?;
        } else if changed_page {
            lcd.flush()?;
        }
        self.shown = Some((self.mode, value));
        let remaining = REFRESH_TICKS - (self.uptime % period) as u32;
        let mut delay = remaining.min(interval - self.day % interval);
        if let Some(ticks) = next_rgb {
            delay = delay.min(ticks);
        }
        for next in self.repeat.iter().flatten().chain(self.settle_until.iter()) {
            delay = delay.min((*next - self.uptime) as u32);
        }
        Ok(if held == down { delay } else { delay.min(4) })
    }

    fn draw<P: Panel>(&self, lcd: &mut Display<P>, checks: [bool; 3], held: [bool; 3]) {
        match self.mode {
            Mode::White => lcd.fill(Color::White),
            Mode::Black => lcd.fill(Color::Black),
            Mode::Sensors => face::draw_sensor_ids(lcd, self.ids),
            Mode::Still => face::draw_motion_wait(lcd),
            Mode::Motion => face::draw_motion_test(lcd, self.motion_test),
            Mode::Checker | Mode::Inverse => {
                let phase = i16::from(self.mode == Mode::Inverse);
                pattern(lcd, |x, y| (x + y) % 2 == phase);
            }
            Mode::Diagnostic => {
                pattern(lcd, |x, y| match (x, y) {
                    (8..=119, 8..=39) => (x / 4 + y / 4) % 2 == 0,
                    (8..=119, 40..=71) => x % 2 == 0,
                    (8..=119, 72..=103) => y % 2 == 0,
                    (12..=115, 108..=113) if (x - 12) % 18 < 14 => {
                        let i = ((x - 12) / 18) as usize;
                        if i < 3 {
                            checks[i]
                        } else {
                            held[i - 3]
                        }
                    }
                    _ => x == 0 || x == 127 || y == 0 || y == 127,
                });
                face::draw_voltage(lcd, self.pack_mv);
            }
            Mode::Seconds | Mode::Minutes => {
                if self.shown.map(|p| p.0) != Some(self.mode) {
                    lcd.fill(Color::White);
                }
                let time = self.day / HZ;
                let h = (time / 3600) as u8;
                let m = (time / 60 % 60) as u8;
                if self.mode == Mode::Minutes {
                    face::draw_minutes(lcd, h, m);
                } else {
                    face::draw(lcd, h, m, (time % 60) as u8);
                }
                if !checks.iter().all(|ok| *ok) {
                    for x in 2..7 {
                        for y in 2..7 {
                            lcd.pixel(x, y, Color::Black);
                        }
                    }
                }
            }
        }
    }
}

fn pattern<P: Panel>(lcd: &mut Display<P>, black: impl Fn(i16, i16) -> bool) {
    for x in 0..SIDE as i16 {
        for y in 0..SIDE as i16 {
            let dark = black(x, y);
            lcd.pixel(x, y, if dark { Color::Black } else { Color::White });
        }
    }
}

// A failed redraw can arrive with both wake sources still pending. Keep
// inversion and WDT, but do not let either IRQ wake the terminal WFI.
pub(super) fn retire_wakes(io: &mut Io) {
    io.write(ICER0, GPIO_IRQ);
    configure_wake(io, None);
    super::refresh::retire_compare(io);
}

#[cfg(not(test))]
fn stop_on_fault(controls: &mut Controls, fault: super::Error) -> ! {
    retire_wakes(&mut controls.0);
    controls.signal_fault(fault);
    loop {
        controls.0.sleep();
    }
}

/// Run the D2 watch with cold peripherals at reset or simulator handoff.
///
/// # Safety
///
/// Only the dedicated bench reset handler may call this. Require the exact
/// D2 pinout, stable rails, PRIMASK set, exclusive peripherals, reset-state
/// NVIC and zeroed BSS. Never call with another application or radio stack.
#[cfg(not(test))]
pub unsafe fn run_bench() -> ! {
    // initialize restores every D2 GPIO used by Controls before the
    // clock can observe a key or try to signal a fault.
    let mut controls = Controls(Io);
    let [reset, crystal] = initialize(&mut controls.0);
    let mut panel =
        unsafe { super::Lcd::claim() }.unwrap_or_else(|e| stop_on_fault(&mut controls, e));
    let mut lcd = Display::start(&mut panel).unwrap_or_else(|e| stop_on_fault(&mut controls, e));
    let mut bus = unsafe { MotionBus::claim() };
    let checks = [reset, crystal, check_motion(&mut bus)];
    let mut battery = unsafe { super::Battery::claim() };
    // SAFETY: boot GPIO setup is complete. TWIM1, the microphone pins
    // and the switched bank have no other owner in the bench clock.
    let mut sensors = unsafe { super::Sensors::claim() };
    let mut watch = Watch::default();
    loop {
        let raw = controls.pressed();
        let now = controls.0.read(COUNTER);
        let delay = watch
            .step(
                &mut lcd,
                now,
                raw,
                checks,
                || battery.millivolts().ok(),
                |r, g, b| controls.rgb(r, g, b),
                || match sensors.power_on() {
                    Ok(mut bus) => w1_bsp::sensors::read_ids(&mut bus),
                    Err(_) => [None; 3],
                },
                || {
                    Motion::self_test(&mut bus, |ms| {
                        for _ in 0..ms {
                            Io.wait_us(1000);
                        }
                    })
                    .ok()
                },
            )
            .unwrap_or_else(|e| stop_on_fault(&mut controls, e));
        wait(&mut controls, raw, now, delay);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Lcd;

    fn no_motion() -> Option<SelfTest> {
        panic!("unexpected U7 test");
    }

    fn no_scan() -> [Option<u8>; 3] {
        panic!("unexpected sensor scan");
    }

    fn no_rgb(_: bool, _: bool, _: bool) {
        panic!("unexpected RGB test");
    }

    #[test]
    fn clock_rollover_including_rtc_wrap_and_dropped_wakes() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            last: MASK - 63,
            day: DAY - HZ,
            ..Watch::default()
        };
        let mut update = |now| {
            watch
                .step(&mut lcd, now, [false; 3], [true; 3], || None, no_rgb, no_scan, no_motion)
                .unwrap()
        };
        assert_eq!(update(MASK), 65);
        assert_eq!(update(64), HZ);
        assert_eq!(update(64 + HZ * 8 + 1), HZ - 1);
        assert_eq!(watch.day, HZ * 8 + 1);
        assert_eq!(watch.shown, Some((Mode::Seconds, 8)));
    }

    #[test]
    fn hold_to_repeat_stops_on_release_and_wraps_at_sixty() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            day: 58 * MINUTE,
            ..Watch::default()
        };
        let mut step = |now, held| {
            let keys = [false, false, held];
            watch
                .step(&mut lcd, now, keys, [true; 3], || None, no_rgb, no_scan, no_motion)
                .unwrap()
        };
        assert_eq!(step(0, true), 4);
        assert_eq!(step(4, true), 96);
        assert_eq!(step(100, true), 16);
        assert_eq!(step(116, true), 16);
        assert_eq!(step(118, false), 4);
        assert_eq!(step(122, false), 122);
        assert_eq!(watch.day, MINUTE + 6);
    }

    fn advance(watch: &mut Watch, lcd: &mut Display<Lcd>, ticks: u32, keys: [bool; 3]) -> u32 {
        let now = watch.last + ticks;
        let checks = [true, false, true];
        watch
            .step(lcd, now, keys, checks, || unreachable!(), no_rgb, no_scan, no_motion)
            .unwrap()
    }

    #[test]
    fn entering_white_with_upper_held_never_starts_rgb() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            mode: Mode::Diagnostic,
            ..Watch::default()
        };
        // The helper rejects both an unexpected ADC sample and any D4 drive.
        for keys in [[true, false, true], [true, false, false], [false; 3]] {
            advance(&mut watch, &mut lcd, 1, keys);
            advance(&mut watch, &mut lcd, 4, keys);
            advance(&mut watch, &mut lcd, HZ, keys);
            assert_eq!(watch.mode, Mode::White);
            assert_eq!(watch.rgb_start, None);
        }
    }

    #[test]
    fn entering_black_with_upper_held_never_turns_on_sensors() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            mode: Mode::White,
            ..Watch::default()
        };
        for keys in [[true, false, true], [true, false, false], [false; 3]] {
            advance(&mut watch, &mut lcd, 1, keys);
            advance(&mut watch, &mut lcd, 4, keys);
            advance(&mut watch, &mut lcd, HZ, keys);
            assert_eq!(watch.mode, Mode::Black);
        }
    }

    #[test]
    fn quiet_period_requires_release_and_cancels_on_a_raw_edge_at_deadline() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            mode: Mode::Black,
            ..Watch::default()
        };
        let chord = [true, false, true];
        let upper = [true, false, false];
        let idle = [false; 3];
        for keys in [chord, upper, idle] {
            advance(&mut watch, &mut lcd, 1, keys);
            advance(&mut watch, &mut lcd, 4, keys);
            assert_eq!(watch.mode, Mode::Checker);
        }
        advance(&mut watch, &mut lcd, 1, upper);
        advance(&mut watch, &mut lcd, 4, upper);
        advance(&mut watch, &mut lcd, 2 * HZ, upper);
        assert_eq!(watch.mode, Mode::Still);
        assert_eq!(watch.settle_until, None);
        advance(&mut watch, &mut lcd, 1, idle);
        assert_eq!(advance(&mut watch, &mut lcd, 4, idle), HZ);
        assert_eq!(advance(&mut watch, &mut lcd, HZ, upper), 4);
        assert_eq!(advance(&mut watch, &mut lcd, 1, idle), HZ);
        let lower = [false, false, true];
        advance(&mut watch, &mut lcd, HZ, lower);
        advance(&mut watch, &mut lcd, 4, lower);
        advance(&mut watch, &mut lcd, HZ, lower);
        assert_eq!(watch.mode, Mode::Inverse);
        assert_eq!(watch.settle_until, None);
    }

    #[test]
    fn rgb_deadlines_survive_minute_and_rtc_wrap_and_skip_missed_slots() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            mode: Mode::White,
            last: MASK - 11,
            day: MINUTE - 10,
            ..Watch::default()
        };
        let mut update = |now, upper| {
            let keys = [upper, false, false];
            let mut color = None;
            let set = |r, g, b| color = Some([r, g, b]);
            let delay = watch
                .step(&mut lcd, now, keys, [true; 3], || unreachable!(), set, no_scan, no_motion)
                .unwrap();
            (color, delay)
        };
        let red = Some([true, false, false]);
        let green = Some([false, true, false]);
        let blue = Some([false, false, true]);
        let off = Some([false; 3]);
        assert_eq!(update(MASK - 11, true), (None, 4));
        assert_eq!(update(MASK - 7, true), (red, 6));
        assert_eq!(update(MASK - 1, true), (red, 26));
        assert_eq!(update(24, true), (green, 32));
        // A second press must not restart the sequence.
        update(28, false);
        update(32, false);
        update(36, true);
        assert_eq!(update(40, true), (green, 16));
        assert_eq!(update(76, true), (blue, 12));
        assert_eq!(update(88, true), (off, MINUTE - 90));
        assert_eq!(update(128, true), (None, MINUTE - 130));
        update(130, false);
        update(134, false);
        update(138, true);
        assert_eq!(update(142, true), (red, 32));
        assert_eq!(update(642, true), (off, MINUTE - 644));
        assert_eq!(watch.repeat, [None; 2]);
    }

    #[test]
    fn fresh_lower_presses_test_every_pixel_and_restore_the_snapshot() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch {
            mode: Mode::Diagnostic,
            pack_mv: Some(4200),
            ..Watch::default()
        };
        let lower = [false, false, true];
        let idle = [false; 3];
        for page in 0..4 {
            assert_eq!(advance(&mut watch, &mut lcd, 1, lower), 4);
            let delay = advance(&mut watch, &mut lcd, 4, lower);
            assert!(delay > HZ);
            assert_eq!(advance(&mut watch, &mut lcd, MINUTE, lower), delay);
            assert_eq!(advance(&mut watch, &mut lcd, 1, idle), 4);
            advance(&mut watch, &mut lcd, 4, idle);
            for x in 0..128 {
                for y in 0..128 {
                    let even = (x ^ y) & 1 == 0;
                    let black = [false, true, even, !even][page];
                    assert_eq!(lcd.get(x, y) == Some(Color::Black), black);
                }
            }
        }
        advance(&mut watch, &mut lcd, 1, lower);
        advance(&mut watch, &mut lcd, 4, lower);
        assert_eq!(watch.mode, Mode::Diagnostic);
        assert_eq!(watch.day, 4 * MINUTE + 45);
        assert_eq!(lcd.get(103, 110), Some(Color::Black)); // lower key
        assert_eq!(lcd.get(48, 117), Some(Color::Black)); // cached 4 in 4200 mV
        assert_eq!(lcd.get(0, 0), Some(Color::Black)); // restored border
        assert_eq!(lcd.get(31, 110), Some(Color::White)); // missing crystal
    }

    #[test]
    fn center_wins_on_every_page_without_setting_time_or_starting_repeat() {
        for mode in [Mode::White, Mode::Black, Mode::Checker, Mode::Inverse, Mode::Sensors, Mode::Still, Mode::Motion] {
            let mut lcd = Lcd::configure(Io::default()).unwrap();
            let mut lcd = Display::start(&mut lcd).unwrap();
            let mut watch = Watch {
                mode,
                ..Watch::default()
            };
            let chord = [false, true, true];
            advance(&mut watch, &mut lcd, 0, chord);
            advance(&mut watch, &mut lcd, 4, chord);
            advance(&mut watch, &mut lcd, HZ, chord);
            assert_eq!(watch.shown, Some((Mode::Seconds, 1)));
            assert_eq!(watch.day, HZ + 4);
            assert_eq!(watch.repeat, [None; 2]);
            assert_eq!(lcd.get(0, 0), Some(Color::White));
            assert_eq!(lcd.get(3, 3), Some(Color::Black)); // clock fault mark
        }
    }

    #[test]
    fn gestures_set_time_and_select_quiet_minutes_or_pattern() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch::default();
        let mut update = |now, keys| {
            watch
                .step(&mut lcd, now, keys, [true, false, true], || None, no_rgb, no_scan, no_motion)
                .unwrap()
        };
        let idle = [false; 3];
        let hours = [true, false, false];
        let mode = [false, true, false];
        let minutes = [false, false, true];
        assert_eq!(update(0, idle), HZ);
        assert_eq!(update(10, hours), 4);
        update(13, hours);
        update(14, hours);
        update(80, hours);
        update(81, idle);
        update(85, idle);
        update(160, minutes);
        assert_eq!(update(164, minutes), 96);
        update(170, idle);
        update(174, idle);
        update(180, mode);
        assert_eq!(update(184, mode), MINUTE - 20);
        update(190, idle);
        assert_eq!(update(194, idle), MINUTE - 30);
        assert_eq!(watch.shown, Some((Mode::Minutes, 61)));
        assert_eq!(lcd.get(3, 3), Some(Color::Black));
        for y in 88..128 {
            for x in 0..128 {
                assert_eq!(lcd.get(x, y), Some(Color::White));
            }
        }
        for now in [200, 204] {
            watch
                .step(&mut lcd, now, mode, [true, false, true], || None, no_rgb, no_scan, no_motion)
                .unwrap();
        }
        assert_eq!(lcd.get(1, 0), Some(Color::Black));
        for (i, black) in [true, false, true, false, true, false]
            .into_iter()
            .enumerate()
        {
            assert_eq!(
                lcd.get(13 + i as i16 * 18, 110) == Some(Color::Black),
                black
            );
        }
        for (now, keys) in [(208, idle), (212, idle), (216, mode), (220, mode)] {
            watch
                .step(&mut lcd, now, keys, [true, false, true], || None, no_rgb, no_scan, no_motion)
                .unwrap();
        }
        assert_eq!(watch.shown, Some((Mode::Seconds, 3660)));
        assert_eq!(lcd.get(1, 0), Some(Color::White));
    }
}
