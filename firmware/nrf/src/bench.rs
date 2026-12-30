use super::adapter::{config, event, output, CLOCK, GPIOTE, RTC};
#[cfg(not(test))]
use super::mmio::Io;
#[cfg(test)]
use super::probe::Io;
use super::{Controls, MotionBus};
use w1_bsp::{
    buttons::{Buttons, Key},
    display::{Color, Display, Panel},
    face,
    motion::{Motion, Rate},
    pins::*,
};

const HZ: u32 = w1_bsp::display::VCOM_HZ as u32 * 2;
const MINUTE: u32 = 60 * HZ;
const DAY: u32 = 1440 * MINUTE;
const MASK: u32 = 0xff_ffff;
const COUNTER: u32 = RTC + 0x504;
const COMPARE: u32 = RTC + 0x140;
const PORT: u32 = GPIOTE + 0x17c;
const ISER0: u32 = 0xe000_e100;
const ICPR0: u32 = 0xe000_e280;
const GPIO_IRQ: u32 = 1 << 6;
const RTC_IRQ: u32 = 1 << (36 - 32);

pub(super) fn initialize(io: &mut Io) -> [bool; 2] {
    for pin in [IR_EN, SENS_EN, BAT_EN, IR_TX, MIC_CLK, BUZZ] {
        output(io, pin, false);
    }
    let reset = io.read(0x1000_1200);
    let routed = reset == io.read(0x1000_1204) && reset & 0x8000_003f == RESET.psel();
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

fn elapsed(now: u32, start: u32) -> u32 {
    now.wrapping_sub(start) & MASK
}

pub(super) fn wait(controls: &mut Controls, raw: [bool; 3], start: u32, delay: u32) {
    let io = &mut controls.0;
    let pins = [KEY1, KEY2, KEY3];
    for pin in pins {
        io.write(config(pin), 0);
    }
    io.write(PORT, 0);
    io.write(COMPARE, 0);
    io.read(PORT);
    io.read(COMPARE);
    io.write(ICPR0, GPIO_IRQ);
    io.write(ICPR0 + 4, RTC_IRQ);
    io.write(ISER0, GPIO_IRQ);
    io.write(ISER0 + 4, RTC_IRQ);
    io.write(GPIOTE + 0x304, 1 << 31);
    io.write(RTC + 0x304, 1 << 16);
    for (pin, pressed) in pins.into_iter().zip(raw) {
        io.write(config(pin), (if pressed { 2 } else { 3 }) << 16);
    }
    let spent = elapsed(io.read(COUNTER), start);
    if spent >= delay {
        return;
    }
    // CC written at N+1 may never fire. Give it three ticks, then recheck
    // with both wake sources armed. PRIMASK keeps pending IRQs pending for WFI.
    let target = delay.max(spent + 3);
    io.write(RTC + 0x540, (start + target) & MASK);
    if elapsed(io.read(COUNTER), start) < target && controls.pressed() == raw {
        controls.0.sleep();
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Mode {
    #[default]
    Seconds,
    Minutes,
    Diagnostic,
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
}

impl Watch {
    fn step<P: Panel>(
        &mut self,
        lcd: &mut Display<P>,
        counter: u32,
        down: [bool; 3],
        checks: [bool; 3],
        read_pack: impl FnOnce() -> Option<u16>,
    ) -> Result<u32, P::Error> {
        let delta = elapsed(counter, self.last);
        self.last = counter;
        self.day = (self.day + delta) % DAY;
        self.uptime += u64::from(delta);
        let now_ms = (self.uptime * 1000 / u64::from(HZ)) as u32;
        let changed = self.buttons.sample(now_ms, down);
        if changed.pressed(Key::Two) {
            self.mode = match self.mode {
                Mode::Seconds => Mode::Minutes,
                Mode::Minutes => Mode::Diagnostic,
                Mode::Diagnostic => Mode::Seconds,
            }
        }
        // One diagnostic sample on entry or a new upper-key press.
        // Do not leave the divider on while sleeping or auto-repeat it.
        if self.mode == Mode::Diagnostic && (changed.pressed(Key::Two) || changed.pressed(Key::One))
        {
            self.pack_mv = read_pack();
        }
        for (key, repeat) in [Key::One, Key::Three].into_iter().zip(&mut self.repeat) {
            if self.mode == Mode::Diagnostic || !self.buttons.held(key) {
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
        let held = [Key::One, Key::Two, Key::Three].map(|key| self.buttons.held(key));
        let interval = if self.mode == Mode::Seconds {
            HZ
        } else {
            MINUTE
        };
        let value = if self.mode == Mode::Diagnostic {
            held.into_iter()
                .fold(0, |bits, k| (bits << 1) | u32::from(k))
        } else {
            self.day / interval
        };
        if self.shown != Some((self.mode, value)) {
            if self.shown.map(|p| p.0) != Some(self.mode) {
                lcd.fill(Color::White);
            }
            if self.mode == Mode::Diagnostic {
                pattern(lcd, checks, held);
                face::draw_voltage(lcd, self.pack_mv);
            } else {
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
            lcd.flush()?;
            self.shown = Some((self.mode, value));
        }
        let mut delay = interval - self.day % interval;
        for next in self.repeat.iter().flatten() {
            delay = delay.min((*next - self.uptime) as u32);
        }
        Ok(if held == down { delay } else { delay.min(4) })
    }
}

fn pattern<P: Panel>(lcd: &mut Display<P>, checks: [bool; 3], held: [bool; 3]) {
    for x in 0..128 {
        for y in 0..128 {
            let black = match (x, y) {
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
            };
            lcd.pixel(x, y, if black { Color::Black } else { Color::White });
        }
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
    let mut controls = unsafe { Controls::claim() };
    let [reset, crystal] = initialize(&mut controls.0);
    let mut panel = unsafe { super::Lcd::claim() }.expect("LFCLK");
    let mut lcd = Display::start(&mut panel).expect("LCD");
    let mut bus = unsafe { MotionBus::claim() };
    let checks = [reset, crystal, check_motion(&mut bus)];
    let mut battery = unsafe { super::Battery::claim() };
    let mut watch = Watch::default();
    loop {
        let raw = controls.pressed();
        let now = controls.0.read(COUNTER);
        let delay = watch
            .step(&mut lcd, now, raw, checks, || battery.millivolts().ok())
            .expect("SPI");
        wait(&mut controls, raw, now, delay);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::Lcd;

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
                .step(&mut lcd, now, [false; 3], [true; 3], || None)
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
            watch
                .step(&mut lcd, now, [false, false, held], [true; 3], || None)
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

    #[test]
    fn gestures_set_time_and_select_quiet_minutes_or_pattern() {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        let mut lcd = Display::start(&mut lcd).unwrap();
        let mut watch = Watch::default();
        let mut update = |now, keys| {
            watch
                .step(&mut lcd, now, keys, [true, false, true], || None)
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
                .step(&mut lcd, now, mode, [true, false, true], || None)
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
                .step(&mut lcd, now, keys, [true, false, true], || None)
                .unwrap();
        }
        assert_eq!(watch.shown, Some((Mode::Seconds, 3660)));
        assert_eq!(lcd.get(1, 0), Some(Color::White));
    }
}
