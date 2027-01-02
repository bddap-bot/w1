//! The default app: time, charge and a flashlight on a double press.
use crate::{
    adapter::{
        config, is_high, park, restore_pins, shed_loads_on_power_fail, start_hfxo, stop_hfxo,
        supply_failed, supply_recovered,
        PULLED_UP, PULL_UP,
    },
    power, retained,
    ticker::{elapsed, HZ, REWRITE},
    Controls, Error, Io, Lcd, SensorBus, Ticker,
};
use w1_bsp::{
    battery::{self, Battery, Charger, CUTOFF_MV},
    buttons::{Buttons, Key},
    display::{Color, Display, Panel},
    face, font,
    sensors,
};

const MINUTE: u32 = 60 * HZ;
const HOUR: u32 = 60 * MINUTE;
const DAY: u32 = 24 * HOUR;
/// Set mode ends by itself after this long without a key.
const SET_TIMEOUT: u64 = 30 * HZ as u64;

const GPIOTE: u32 = 0x4000_6000;
const PORT: u32 = GPIOTE + 0x17c;
const PORT_IRQ: u32 = 1 << 31;
const ISER0: u32 = 0xe000_e100;
const ICPR0: u32 = 0xe000_e280;
const GPIO_IRQ: u32 = 1 << 6;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Mode {
    #[default]
    Minutes,
    Seconds,
    Set,
}

/// What the processor does next.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Next {
    /// Sleep for this many ticks or until a pin changes.
    Sleep(u32),
    /// The pack is at its cutoff.
    PowerOff,
}

#[derive(Clone, Copy)]
struct Inputs {
    counter: u32,
    keys: [bool; 3],
    charger: Charger,
}

#[derive(Default)]
struct Watch {
    /// Time of day in ticks.
    day: u32,
    uptime: u64,
    last: u32,
    buttons: Buttons,
    /// When the held hour or minute key next repeats.
    repeat: [Option<u64>; 2],
    mode: Mode,
    idle_at: u64,
    light: bool,
    battery: Option<Battery>,
    gauge_at: u64,
    /// The last reading was below the cutoff. One more turns the watch off.
    low: bool,
    shown: Option<(Mode, u32, Option<Battery>, Charger)>,
    /// A sensor did not enter its low-power state.
    fault: bool,
}

impl Watch {
    fn step<P: Panel>(
        &mut self,
        lcd: &mut Display<P>,
        inputs: Inputs,
        gauge: impl FnOnce() -> Option<Battery>,
    ) -> Result<Next, P::Error> {
        let delta = elapsed(inputs.counter, self.last);
        self.last = inputs.counter;
        self.day = (self.day + delta) % DAY;
        let rewrites = self.uptime / u64::from(REWRITE);
        self.uptime += u64::from(delta);
        let rewrite = self.uptime / u64::from(REWRITE) != rewrites;

        self.press(inputs.keys);

        let replugged = self.shown.is_none_or(|shown| shown.3 != inputs.charger);
        if replugged || self.uptime >= self.gauge_at {
            self.battery = gauge();
            let low = self.battery.is_some_and(|b| b.millivolts < CUTOFF_MV)
                && inputs.charger == Charger::Unplugged;
            if low && self.low {
                return Ok(Next::PowerOff);
            }
            self.low = low;
            self.gauge_at = self.uptime + u64::from(if low { HZ } else { MINUTE });
        }

        let unit = if self.mode == Mode::Seconds { HZ } else { MINUTE };
        let page = (self.mode, self.day / unit, self.battery, inputs.charger);
        let turned = self.shown.is_none_or(|shown| shown.0 != self.mode);
        if self.shown != Some(page) {
            self.draw(lcd, turned, inputs.charger);
        }
        if turned || rewrite {
            lcd.refresh()?;
        } else {
            lcd.flush()?;
        }
        self.shown = Some(page);

        let period = u64::from(REWRITE);
        let mut next = self.gauge_at.min((self.uptime / period + 1) * period);
        next = next.min(self.uptime + u64::from(unit - self.day % unit));
        if self.mode == Mode::Set {
            next = next.min(self.idle_at);
        }
        for repeat in self.repeat.into_iter().flatten() {
            next = next.min(repeat);
        }
        let held = [Key::One, Key::Two, Key::Three].map(|key| self.buttons.held(key));
        if held != inputs.keys {
            next = next.min(self.uptime + 4); // Debounce.
        }
        Ok(Next::Sleep((next - self.uptime) as u32))
    }

    fn press(&mut self, keys: [bool; 3]) {
        let now_ms = (self.uptime * 1000 / u64::from(HZ)) as u32;
        let events = self.buttons.sample(now_ms, keys);
        if keys != [false; 3] {
            self.idle_at = self.uptime + SET_TIMEOUT;
        }
        if events.pressed(Key::Two) {
            self.mode = match self.mode {
                Mode::Minutes => Mode::Seconds,
                Mode::Seconds => Mode::Set,
                Mode::Set => Mode::Minutes,
            };
            self.repeat = [None; 2];
            return;
        }
        if self.mode != Mode::Set {
            self.light ^= events.double_pressed(Key::One);
            return;
        }
        if self.uptime >= self.idle_at {
            self.mode = Mode::Minutes;
            self.repeat = [None; 2];
            return;
        }
        for (key, repeat) in [Key::One, Key::Three].into_iter().zip(&mut self.repeat) {
            if !self.buttons.held(key) {
                *repeat = None;
                continue;
            }
            if events.pressed(key) {
                *repeat = Some(self.uptime + u64::from(3 * HZ / 4));
            } else if repeat.is_some_and(|at| self.uptime >= at) {
                *repeat = Some(self.uptime + u64::from(HZ / 8));
            } else {
                continue;
            }
            if key == Key::One {
                self.day = (self.day + HOUR) % DAY;
            } else {
                let minute = (self.day / MINUTE + 1) % 60;
                self.day = self.day / HOUR * HOUR + minute * MINUTE;
            }
        }
    }

    fn draw<P: Panel>(&self, lcd: &mut Display<P>, turned: bool, charger: Charger) {
        if turned {
            lcd.fill(Color::White);
        }
        let seconds = self.day / HZ;
        let (h, m, s) = (seconds / 3600, seconds / 60 % 60, seconds % 60);
        if self.mode == Mode::Seconds {
            face::draw(lcd, h as u8, m as u8, s as u8);
        } else {
            face::draw_minutes(lcd, h as u8, m as u8);
        }
        match self.mode {
            Mode::Minutes => face::draw_charge(lcd, self.battery, charger),
            Mode::Seconds => {}
            Mode::Set => font::text(lcd, 16, 98, 2, "+H SET +M"),
        }
        if self.fault {
            font::glyph(lcd, 2, 2, 1, font::FAIL);
        }
    }
}

/// Arrange to wake when a key, USB or the charger changes from its level now.
fn watch_pins(io: &mut Io) {
    io.write(GPIOTE + 0x308, PORT_IRQ);
    let levels = |io: &Io| PULLED_UP.map(|pin| is_high(io, pin));
    loop {
        let before = levels(io);
        for (pin, high) in PULLED_UP.into_iter().zip(before) {
            let sense = if high { 3 } else { 2 };
            io.write(config(pin), PULL_UP | sense << 16);
        }
        io.write(PORT, 0);
        io.read(PORT);
        // A pin that already moved would hold DETECT and hide the others.
        if levels(io) == before {
            break;
        }
    }
    io.write(ICPR0, GPIO_IRQ);
    io.write(ISER0, GPIO_IRQ);
    io.write(GPIOTE + 0x304, PORT_IRQ);
}

fn inputs(controls: &Controls, ticker: &Ticker) -> Inputs {
    Inputs {
        counter: ticker.now(),
        keys: controls.pressed(),
        charger: controls.charger(),
    }
}

/// Sleep unless something has changed since `seen`.
fn wait(controls: &mut Controls, ticker: &mut Ticker, seen: &Inputs, delay: u32) {
    watch_pins(&mut controls.io);
    // A change just before the line above raises no event. Look again. A
    // later one is pending and ends WFI, even with interrupts masked.
    if ticker.arm(seen.counter, delay)
        && controls.pressed() == seen.keys
        && controls.charger() == seen.charger
    {
        controls.io.sleep();
    }
}

/// Run the clock until the pack is flat. Returns only to report a fault.
fn run(controls: &mut Controls) -> Result<core::convert::Infallible, Error> {
    restore_pins(&mut controls.io);
    power::efficient(&mut controls.io);
    shed_loads_on_power_fail(&mut controls.io);
    let mut ticker = Ticker::configure(Io::default())?;
    let mut bus = SensorBus::configure(Io::default());
    let mut panel = Lcd::configure(Io::default());
    let mut lcd = Display::start(&mut panel)?;
    let vectors = controls.io.read(0xe000_ed08);
    let trial = vectors != 0 && controls.io.read(0x4001_0400) & 1 != 0;
    let mut watch = Watch {
        day: if vectors == 0 { 0 } else { retained::day() },
        last: ticker.now(),
        fault: sensors::park(&mut bus).is_err(),
        ..Watch::default()
    };
    let mut lit = false;
    let mut allow_upload = false;
    loop {
        if supply_failed(&controls.io) && supply_recovered(&mut controls.io) {
            lcd.refresh()?;
        }
        let seen = inputs(controls, &ticker);
        let next = watch.step(&mut lcd, seen, || battery::read(&mut bus).ok())?;
        if !ticker.on_crystal() {
            return Err(Error::Clock);
        }
        if vectors != 0 {
            retained::save(watch.day);
        }
        if trial
            && watch.uptime >= u64::from(3 * HZ)
            && !watch.fault
            && !watch.low
            && watch.battery.is_some()
            && matches!(next, Next::Sleep(_))
        {
            controls.flashlight(false);
            retained::healthy(vectors);
            // Leave the watchdog running. Checkpoint every 125 ms
            // until reset, without starting any more peripheral work.
            loop {
                ticker.wait_ticks(HZ / 8);
                retained::save(watch.day + elapsed(ticker.now(), watch.last));
            }
        }
        // KEY3 on the minutes page, after release, on a slot build only.
        if watch.mode != Mode::Minutes || seen.keys[1] {
            allow_upload = false;
        } else if !seen.keys[2] && !watch.buttons.held(Key::Three) {
            allow_upload = true;
        } else if allow_upload
            && watch.buttons.held(Key::Three)
            && vectors != 0
            && !trial
            && matches!(next, Next::Sleep(_))
        {
            controls.flashlight(false);
            lcd.power_off()?;
            power::request_upload();
        }
        if watch.light != lit {
            lit = watch.light;
            // The power-fail comparator sleeps with HFCLK. Keep it awake for
            // as long as the light loads the supply. Without the crystal the
            // light is still worth having.
            if lit {
                let _ = start_hfxo(&mut controls.io);
            }
            controls.flashlight(lit);
            if !lit {
                stop_hfxo(&mut controls.io);
            }
        }
        match next {
            Next::Sleep(delay) => {
                let delay = if trial { delay.min(HZ) } else { delay };
                wait(controls, &mut ticker, &seen, delay)
            }
            Next::PowerOff => {
                controls.flashlight(false);
                // Turn off even if the clear fails. DISP is low either way.
                let _ = lcd.power_off();
                power::off_until_usb();
            }
        }
    }
}

/// Run the clock.
///
/// # Safety
///
/// Only the reset handler's `main` may call this, with every peripheral in
/// its reset state except a running crystal and trial watchdog.
pub unsafe fn run_clock() -> ! {
    let mut controls = Controls::configure(Io::default());
    let Err(fault) = run(&mut controls);
    controls.flashlight(false);
    stop_hfxo(&mut controls.io);
    controls.signal_fault(fault);
    // A trial watchdog, if any, now returns to the last good app.
    park(&mut controls.io)
}

#[cfg(test)]
mod tests {
    use super::*;
    use core::cell::Cell;
    use w1_bsp::display::SIDE;

    struct Glass;
    impl Panel for Glass {
        type Error = ();
        fn select(&mut self, _: bool) {}
        fn display(&mut self, _: bool) {}
        fn await_com_rise(&mut self) -> bool {
            true
        }
        fn com(&mut self) -> bool {
            true
        }
        fn delay_us(&mut self, _: u16) {}
        fn write(&mut self, _: &[u8]) -> Result<(), ()> {
            Ok(())
        }
    }

    const UP: [bool; 3] = [false; 3];
    const ONE: [bool; 3] = [true, false, false];
    const TWO: [bool; 3] = [false, true, false];
    const THREE: [bool; 3] = [false, false, true];
    const FULL: Option<Battery> = Some(Battery { millivolts: 4100, percent: 95 });

    /// A watch and the time it has been told, in ticks.
    struct Rig<'a> {
        watch: Watch,
        lcd: Display<'a, Glass>,
        now: u32,
        charger: Charger,
        battery: Option<Battery>,
        readings: usize,
    }

    impl Rig<'_> {
        fn step(&mut self, ticks: u32, keys: [bool; 3]) -> Next {
            self.now += ticks;
            let inputs = Inputs { counter: self.now & 0xff_ffff, keys, charger: self.charger };
            let readings = &mut self.readings;
            let battery = self.battery;
            self.watch
                .step(&mut self.lcd, inputs, || {
                    *readings += 1;
                    battery
                })
                .unwrap()
        }

        fn sleeps(&mut self, ticks: u32, keys: [bool; 3]) -> u32 {
            match self.step(ticks, keys) {
                Next::Sleep(delay) => delay,
                Next::PowerOff => panic!("powered off"),
            }
        }

        /// Press and release, each past the debounce time.
        fn tap(&mut self, keys: [bool; 3]) {
            for level in [keys, UP] {
                assert_eq!(self.sleeps(1, level), 4);
                self.step(4, level);
            }
        }
    }

    fn rig(glass: &mut Glass) -> Rig<'_> {
        let mut rig = Rig {
            watch: Watch::default(),
            lcd: Display::start(glass).unwrap(),
            now: 0,
            charger: Charger::Unplugged,
            battery: FULL,
            readings: 0,
        };
        assert_eq!(rig.sleeps(0, UP), MINUTE);
        rig
    }

    #[test]
    fn minutes_wake_once_a_minute_and_survive_the_counter_wrap() {
        let mut glass = Glass;
        let mut rig = rig(&mut glass);
        for minute in 1..=MASK_MINUTES {
            assert_eq!(rig.sleeps(MINUTE, UP), MINUTE);
            assert_eq!(rig.watch.day, minute * MINUTE % DAY);
        }
        assert_eq!(rig.readings as u32, MASK_MINUTES + 1);
    }
    /// A little more than the 2²⁴ ticks after which the counter wraps.
    const MASK_MINUTES: u32 = (1 << 24) / MINUTE + 2;

    #[test]
    fn a_late_wake_keeps_time_and_realigns() {
        let mut glass = Glass;
        let mut rig = rig(&mut glass);
        assert_eq!(rig.sleeps(MINUTE + 100, UP), MINUTE - 100);
        rig.tap(TWO);
        assert_eq!(rig.watch.mode, Mode::Seconds);
        let day = rig.watch.day;
        assert_eq!(rig.sleeps(0, UP), HZ - day % HZ);
    }

    #[test]
    fn the_first_key_toggles_the_light_only_when_pressed_twice() {
        let mut glass = Glass;
        let mut rig = rig(&mut glass);
        for lit in [true, false] {
            rig.tap(ONE);
            assert_eq!(rig.watch.light, !lit, "one press does nothing");
            rig.tap(ONE);
            assert_eq!(rig.watch.light, lit);
        }
        rig.tap(ONE);
        rig.step(HZ, UP);
        rig.tap(ONE);
        assert!(!rig.watch.light, "two slow presses are not a pair");
        for other in [TWO, THREE] {
            rig.step(HZ, UP);
            rig.tap(other);
            rig.tap(other);
            assert!(!rig.watch.light);
        }
    }

    #[test]
    fn set_mode_steps_repeats_and_leaves_by_itself() {
        let mut glass = Glass;
        let mut rig = rig(&mut glass);
        rig.tap(ONE);
        rig.tap(THREE);
        assert!(rig.watch.day < MINUTE, "keys set no time outside set mode");
        rig.step(HZ, UP);
        rig.tap(TWO);
        rig.tap(TWO);
        assert_eq!(rig.watch.mode, Mode::Set);
        rig.tap(ONE);
        rig.tap(ONE);
        assert_eq!(rig.watch.day / HOUR, 2);
        assert!(!rig.watch.light);
        for _ in 0..59 {
            rig.tap(THREE);
        }
        assert_eq!(rig.watch.day / MINUTE, 2 * 60 + 59);
        rig.tap(THREE);
        assert_eq!(rig.watch.day / MINUTE, 2 * 60, "minutes wrap within the hour");
        rig.step(1, ONE);
        assert_eq!(rig.sleeps(4, ONE), 3 * HZ / 4);
        assert_eq!(rig.sleeps(3 * HZ / 4, ONE), HZ / 8);
        rig.step(HZ / 8, ONE);
        assert_eq!(rig.watch.day / HOUR, 5);
        rig.step(1, UP);
        rig.step(4, UP);
        rig.step(HZ, UP);
        assert_eq!(rig.watch.day / HOUR, 5, "released keys stop repeating");
        rig.step(30 * HZ, UP);
        assert_eq!(rig.watch.mode, Mode::Minutes);
    }

    #[test]
    fn a_flat_pack_powers_off_only_without_usb() {
        let flat = Some(Battery { millivolts: CUTOFF_MV - 1, percent: 0 });
        let mut glass = Glass;
        let mut rig = rig(&mut glass);
        rig.battery = None;
        rig.sleeps(MINUTE, UP);
        rig.charger = Charger::Charging;
        rig.battery = flat;
        rig.sleeps(MINUTE, UP);
        rig.charger = Charger::Unplugged;
        assert_eq!(rig.sleeps(1, UP), HZ, "one low reading may be a glitch");
        rig.battery = FULL;
        rig.sleeps(HZ, UP);
        rig.battery = flat;
        assert_eq!(rig.sleeps(MINUTE, UP), HZ);
        assert_eq!(rig.step(HZ, UP), Next::PowerOff);
    }

    #[test]
    fn a_still_image_is_rewritten_every_hour() {
        struct Count<'a>(&'a Cell<usize>);
        impl Panel for Count<'_> {
            type Error = ();
            fn select(&mut self, _: bool) {}
            fn display(&mut self, _: bool) {}
            fn await_com_rise(&mut self) -> bool {
                true
            }
            fn com(&mut self) -> bool {
                true
            }
            fn delay_us(&mut self, _: u16) {}
            fn write(&mut self, bytes: &[u8]) -> Result<(), ()> {
                self.0.set(self.0.get() + (bytes.len() - 2) / 18);
                Ok(())
            }
        }
        let lines = Cell::new(0);
        let mut glass = Count(&lines);
        let mut lcd = Display::start(&mut glass).unwrap();
        let mut watch = Watch::default();
        let mut before = 0;
        for minute in 0..=120u32 {
            let inputs = Inputs {
                counter: minute * MINUTE,
                keys: UP,
                charger: Charger::Unplugged,
            };
            watch.step(&mut lcd, inputs, || FULL).unwrap();
            let written = lines.get() - before;
            before = lines.get();
            if minute > 0 && minute % 60 == 0 {
                assert_eq!(written, SIDE);
            } else if minute > 0 {
                assert!((1..=64).contains(&written), "{written} lines for the digits that changed");
            }
        }
    }
}
