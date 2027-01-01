use crate::{bench, recovery::Gesture, twim::Bus, BusError, Controls, Error, Lcd, MotionBus, Sensors};
use std::{cell::Cell, collections::BTreeMap, vec::Vec};
use w1_bsp::display::{Color, Display, Panel};
use w1_bsp::I2c;

const P0: u32 = 0x5000_0000;
const P1: u32 = 0x5000_0300;
const SPI: u32 = 0x4002_3000;

#[derive(Default)]
pub(super) struct Io {
    registers: BTreeMap<u32, u32>,
    staged: Vec<u8>,
    waveform: Vec<u16>,
    pwm_timeout: bool,
    pwm_no_end: bool,
    pwm_stale: bool,
    sent: Vec<u8>,
    adc_start_fault: bool,
    adc_end_fault: bool,
    adc_short: bool,
    adc_value: i16,
    adc_stages: usize,
    adc_delay_us: u16,
    spi_fault: bool,
    capture_offset: i32,
    pulses: Vec<(u32, u32, u32)>,
    timer_powered: bool,
    drop_release_on_line: usize,
    stuck_register: Option<(u32, u32)>,
    stop_fault: bool,
    rtc_fault: bool,
    keys: &'static [(u32, u32)],
    rtc1: Cell<u32>,
    rtc1_step: u32,
    vcom: bool,
    sleeps: usize,
    race_on_sense: Option<(u32, u32)>,
    crystal_missing: bool,
    watchdog_fault: bool,
    rng_bytes: Vec<u8>,
    rng_starts: usize,
    rng_stops: usize,
    rng_running: bool,
    rng_stale_after: Option<usize>,
    rng_bad_register: Option<u32>,
    twim_nack: bool,
    twim_short: bool,
    twim_timeout: bool,
    lose_enable: bool,
    power_waits: Vec<(bool, u16)>,
    motion_config: [u8; 6],
    bus_data: Vec<u8>,
    disp: bool,
}

impl Io {
    pub fn read(&self, addr: u32) -> u32 {
        if !self.keys.is_empty() {
            let now = self.rtc1.get();
            if addr == P1 + 0x510 {
                let (_, mask) = self.keys.iter().rev().find(|(t, _)| *t <= now).unwrap();
                return (!*mask & 7) << 10;
            }
            if addr == 0x4001_1504 {
                assert_eq!(self.read(0x4001_1000), 1);
                assert_eq!(self.read(0x4001_1508), 31);
                self.rtc1.set((now + self.rtc1_step) & 0xff_ffff);
                return self.rtc1.get();
            }
        }
        self.registers.get(&addr).copied().unwrap_or(0)
    }

    pub fn write(&mut self, addr: u32, value: u32) {
        if addr == 0x4000_6518 && value == 0 && self.sent.len() > 2 && self.drop_release_on_line > 0 {
            self.drop_release_on_line -= 1;
            return;
        }
        self.registers.insert(addr, value);
        if let Some((target, stuck)) = self.stuck_register {
            if addr == target {
                self.registers.insert(addr, stuck);
            }
        }
        match addr {
            0x4000_0000 if !self.crystal_missing => {
                self.registers.insert(0x4000_0100, 1);
                self.registers.insert(0x4000_040c, 0x10001);
            }
            0x4000_d000 => {
                assert_eq!(value, 1);
                assert!(!self.rng_running);
                assert_eq!(self.read(0x4000_d100), 0);
                assert_eq!(self.read(0x4000_d200), 1);
                assert_eq!(self.read(0x4000_d304), 0);
                assert_eq!(self.read(0x4000_d504), 1);
                if let Some(&byte) = self.rng_bytes.get(self.rng_starts) {
                    self.registers.insert(0x4000_d508, u32::from(byte));
                    self.registers.insert(0x4000_d100, 1);
                    // VALRDY_STOP has stopped this sample.
                } else {
                    self.rng_running = true;
                }
                self.rng_starts += 1;
            }
            0x4000_d004 => {
                assert_eq!(value, 1);
                self.rng_running = false;
                self.rng_stops += 1;
            }
            0x4000_d308 => {
                assert_eq!(value, 1);
                if self.rng_bad_register != Some(0x4000_d304) {
                    self.registers.insert(0x4000_d304, 0);
                }
            }
            0x4000_6308 | 0x4002_4308 => {
                let remaining = self.read(addr - 4) & !value;
                self.registers.insert(addr - 4, remaining);
            }
            0xe000_e180 | 0xe000_e184 | 0xe000_e280 | 0xe000_e284 => {
                let remaining = self.read(addr - 0x80) & !value;
                self.registers.insert(addr - 0x80, remaining);
            }
            0x5000_0a28 | 0x5000_0a2c | 0x5000_0a30 => {
                assert_eq!(self.read(0x4000_6304) & (1 << 31), 0);
                if let Some((target, levels)) = self.race_on_sense {
                    if target == addr && value != 0 {
                        self.registers.insert(P1 + 0x510, levels);
                        self.registers.insert(0x4000_617c, 1);
                        self.race_on_sense = None;
                    }
                }
            }
            0x4000_6304 => {
                assert_eq!(self.read(0x4000_617c), 0);
                for pin in 10..=12 {
                    assert!(matches!(self.read(P1 + 0x700 + 4 * pin) >> 16, 2 | 3));
                }
            }
            0x4000_d200 | 0x4000_d504 if Some(addr) == self.rng_bad_register => {
                self.registers.insert(addr, 0);
            }
            0x4000_d100 if self.rng_stale_after == Some(self.rng_starts) => {
                self.rng_stale_after = None;
                self.registers.insert(addr, 1);
            }
            0x4001_0000 => {
                assert_eq!(value, 1);
                assert_eq!(self.read(0x4000_0418), 0x10001);
                assert_eq!(self.read(0x4001_0504), 131_071);
                assert_eq!(self.read(0x4001_0508), 1);
                assert_eq!(self.read(0x4001_050c), 1);
                if !self.watchdog_fault {
                    self.registers.insert(0x4001_0400, 1);
                }
            }
            0x4000_7000 => {
                assert_eq!(self.read(P1 + 0x504) & (1 << 15), 1 << 15);
                assert_eq!(self.read(P0 + 0x770), 2);
                assert_eq!(self.read(0x4000_7500), 1);
                assert_eq!(self.read(0x4000_7510), 5);
                assert_eq!(self.read(0x4000_7514), 0);
                assert_eq!(self.read(0x4000_7518), 0x50500);
                assert_eq!(self.read(0x4000_75f0), 2);
                assert_eq!(self.read(0x4000_762c), 0x2000_1020);
                assert_eq!(self.read(0x4000_7630), 1);
                assert!(self.adc_delay_us >= 5000);
                self.adc_delay_us = 0;
                if !self.adc_start_fault {
                    self.registers.insert(0x4000_7100, 1);
                }
            }
            0x4000_7004 => {
                assert!(!self.adc_start_fault);
                if !self.adc_end_fault {
                    self.registers
                        .insert(0x4000_7634, u32::from(!self.adc_short));
                    self.registers.insert(0x4000_7104, 1);
                }
            }
            0x4000_7008 if !self.stop_fault => {
                self.registers.insert(0x4000_7114, 1);
            }
            0x4000_3008 | 0x4000_4008 => self.twim(addr - 8),
            0x4000_3014 | 0x4000_4014 if !self.stop_fault => {
                self.registers.insert(addr - 0x14 + 0x104, 1);
            }
            0x4000_4508 | 0x4000_450c => assert_eq!(self.read(0x4000_4500), 0),
            0x4000_0008 => {
                assert_eq!(self.read(0x4000_0518), 1);
                self.registers.insert(0x4000_0418, 0x10001);
                self.registers.insert(0x4000_0104, 1);
            }
            0x4001_f504 | 0x4001_f508 => {
                let enabled = self.read(0x4001_f500);
                let bits = self.read(addr);
                let next = if addr == 0x4001_f504 { enabled | bits } else { enabled & !bits };
                self.registers.insert(0x4001_f500, next);
            }
            0x4002_3010 => panic!("unexpected CPU start of SPIM2"),
            0x4001_a010 => {
                assert_eq!(value, 1);
                assert_eq!(self.read(0x4001_f500) & 30, 0);
                self.timer_powered = false;
            }
            0x4001_a000 => {
                const TM: u32 = 0x4001_a000;
                assert!(!self.timer_powered);
                self.timer_powered = true; // STOP alone retains power (anomaly 78).
                assert_eq!(self.read(0x4001_f500) & 30, 30);
                assert_eq!(self.read(0x4000_6518), 0x10803);
                assert_eq!(self.read(TM + 0x200), 1 << 10);
                assert_eq!(self.read(TM + 0x510), 4);
                let times = (self.read(TM + 0x540), self.read(TM + 0x544), self.read(TM + 0x548));
                assert_eq!(times, (4, 16, 28 + 16*self.staged.len() as u32));
                self.pulses.push(times);
                for offset in [0x140, 0x144, 0x148] {
                    self.registers.insert(TM+offset, 1);
                }
                assert_eq!(self.read(SPI + 0x500), 7);
                assert_eq!(self.read(SPI + 0x118), 0);
                assert!(matches!(self.staged.len(), 2 | 20));
                assert_eq!(self.read(SPI + 0x544), 0x2000_0800);
                assert_eq!(self.read(SPI + 0x548) as usize, self.staged.len());
                assert_eq!(self.read(P0 + 0x504) & (1 << 8), 0);
                if !self.spi_fault {
                    let end = (times.2 as i32 - 12 + self.capture_offset) as u32;
                    self.registers.insert(TM + 0x54c, end);
                    self.sent.extend(&self.staged);
                    self.registers.insert(SPI + 0x54c, self.staged.len() as u32);
                    self.registers.insert(SPI + 0x118, 1);
                }
            }
            0x4002_3014 if !self.stop_fault => {
                self.registers.insert(SPI + 0x104, 1);
            }
            0x4002_d104 if self.pwm_stale => {
                self.registers.insert(addr, 1);
            }
            0x4002_d008 => {
                assert_eq!(value, 1);
                assert_eq!(self.read(P0 + 0x76c), 0x303);
                assert_eq!(self.read(P0 + 0x504) & (1 << 27), 0);
                assert_eq!(self.read(0x4002_d560), 27);
                assert_eq!(self.read(0x4002_d500), 1);
                assert_eq!(self.read(0x4002_d200), 1);
                assert_eq!(self.read(0x4002_d508), 4000);
                assert_eq!(self.read(0x4002_d520), 0x2000_1200);
                assert_eq!(self.read(0x4002_d524) as usize, self.waveform.len());
                assert_eq!(self.read(0x4002_d528), 3);
                for offset in [0x104, 0x108, 0x110, 0x504, 0x50c, 0x510, 0x514, 0x52c] {
                    assert_eq!(self.read(0x4002_d000 + offset), 0);
                }
                if !self.pwm_timeout {
                    self.registers.insert(0x4002_d108, 1);
                    if !self.pwm_no_end {
                        self.registers.insert(0x4002_d110, 1);
                    }
                    if !self.stop_fault {
                        self.registers.insert(0x4002_d104, 1);
                    }
                }
            }
            0x4002_d004 if !self.stop_fault => {
                self.registers.insert(0x4002_d104, 1);
            }
            0x4001_1508 | 0x4002_4508 => {
                assert_eq!(self.read(0x4000_0418) & 0x10003, 0x10001);
                assert_eq!(self.registers.get(&(addr - 0x504)), Some(&0));
            }
            0x4002_4000 if !self.rtc_fault => self.tick(),
            _ => {
                for p in [P0, P1] {
                    let before = self.read(p + 0x504);
                    if addr == p + 0x508 {
                        self.registers.insert(p + 0x504, before | value);
                    }
                    if addr == p + 0x50c {
                        self.registers.insert(p + 0x504, before & !value);
                    }
                }
            }
        }
    }

    pub fn stage(&mut self, bytes: &[u8]) -> u32 {
        self.staged = bytes.to_vec();
        0x2000_0800
    }

    pub fn wait_us(&mut self, us: u16) {
        self.adc_delay_us = us;
        let powered = self.read(P1 + 0x504) & (1 << 13) != 0;
        self.power_waits.push((powered, us));
    }

    pub fn stage_sound(&mut self, levels: &[bool]) -> u32 {
        assert_eq!(self.read(0x4002_d500), 0);
        assert_eq!(self.read(0x4002_d560), 1 << 31);
        self.waveform = super::sound::samples(levels).collect();
        0x2000_1200
    }

    pub fn stage_adc(&mut self) -> u32 {
        self.adc_stages += 1;
        0x2000_1020
    }

    pub fn finish_adc(&mut self) -> i16 {
        assert_eq!(self.read(0x4000_7114), 1);
        assert_eq!(self.read(0x4000_7500), 0);
        assert!(
            !self.stop_fault && !self.adc_start_fault && !self.adc_end_fault && !self.adc_short
        );
        self.adc_value
    }

    pub fn sleep(&mut self) {
        self.sleeps += 1;
    }

    pub fn stage_bus(&mut self, bus: Bus, bytes: &[u8]) -> (u32, u32) {
        self.staged = bytes.to_vec();
        match bus {
            Bus::Motion => (0x2000_1000, 0x2000_1010),
            Bus::Switched => (0x2000_1100, 0x2000_1110),
        }
    }

    pub fn finish_bus(&mut self, bus: Bus, bytes: &mut [u8]) {
        assert_eq!(self.read(bus as u32 + 0x104), 1);
        assert_eq!(self.read(bus as u32 + 0x500), 0);
        bytes.copy_from_slice(&self.bus_data);
        if self.lose_enable {
            self.write(P1 + 0x50c, 1 << 13);
        }
    }

    fn twim(&mut self, base: u32) {
        let n = self.read(base + 0x538);
        let address = self.read(base + 0x588);
        let tx = if base == 0x4000_3000 {
            assert_eq!(address, 0x19);
            0x2000_1000
        } else {
            assert_eq!(self.read(P1 + 0x504) & (1 << 13), 1 << 13);
            assert_eq!(self.read(P0 + 0x504) & (1 << 20), 0);
            assert_eq!(self.read(P0 + 0x738), 7 << 8);
            assert_eq!(self.read(P0 + 0x740), 7 << 8);
            assert_eq!(self.read(base + 0x508), 14);
            assert_eq!(self.read(base + 0x50c), 16);
            assert_eq!(self.read(base + 0x524), 0x0198_0000);
            assert!(self.power_waits.ends_with(&SENS_WAITS));
            0x2000_1100
        };
        assert_eq!(self.read(base + 0x500), 6);
        assert_eq!(self.read(base + 0x544), tx);
        assert_eq!(self.read(base + 0x534), tx + 16);
        assert_eq!(self.read(base + 0x548), self.staged.len() as u32);
        assert_eq!(self.read(base + 0x200), if n == 0 { 0x200 } else { 0x1080 });
        assert_eq!(self.read(base + 0x124) | self.read(base + 0x104), 0);
        if self.twim_timeout {
            return;
        }
        if self.twim_nack {
            self.registers.insert(base + 0x124, 1);
            return;
        }
        self.bus_data.clear();
        match (address, &self.staged[..]) {
            (0x19, [0x0f]) => self.bus_data.push(0x33),
            (0x19, [0x2e | 0x3e, 0]) => {}
            (0x19, [0x2e | 0x3e]) => self.bus_data.push(0),
            (0x19, [0x9f]) => {
                self.bus_data.push(0);
                self.bus_data.extend(self.motion_config);
                self.bus_data.push(0);
            }
            (0x19, [0xa8]) => self.bus_data.extend([0; 6]),
            (0x19, [0x9f, 0, rest @ ..]) => self.motion_config.copy_from_slice(rest),
            (0x19, [0x20, config]) => self.motion_config[0] = *config,
            (0x10, [0x0c]) => self.bus_data.extend([0x28, 0]),
            (0x10, [0, 1, 0x80]) => {}
            (0x1e, [0x4f]) => self.bus_data.push(0x40),
            (0x5c, [0x0f]) => self.bus_data.push(0xb1),
            _ => panic!("unexpected TWIM transaction"),
        }
        assert_eq!(self.bus_data.len() as u32, n);
        self.registers.insert(base + 0x54c, self.staged.len() as u32);
        self.registers
            .insert(base + 0x53c, if self.twim_short { 0 } else { n });
        self.registers.insert(base + 0x104, 1);
    }

    fn tick(&mut self) {
        assert_eq!(self.read(0x4002_4344), 1);
        assert_eq!(self.read(0x4001_f500), 1);
        assert_eq!(self.read(0x4001_f510), 0x4002_4100);
        assert_eq!(self.read(0x4001_f514), 0x4000_6000);
        assert_eq!(self.read(0x4001_f910), 0x4000_6034);
        assert_eq!(self.read(0x4000_6510), 0x32903);
        assert_eq!(self.read(0x4000_6514), 0x11903);
        self.registers.insert(0x4002_4100, 1);
        self.vcom = !self.vcom;
        self.disp = true;
    }
}

#[test]
fn full_refresh_rewrites_an_unchanged_frame_then_idles() {
    let mut port = Lcd::configure(Io::default()).unwrap();
    let mut screen = Display::start(&mut port).unwrap();
    screen.pixel(127, 19, Color::Black);
    assert_eq!(screen.flush(), Ok(1));
    assert_eq!(screen.flush(), Ok(0));
    assert_eq!(screen.refresh(), Ok(128));
    assert_eq!(screen.flush(), Ok(0));
    let sent = &port.io.sent;
    assert_eq!(sent.len(), 2 + 20 + 128 * 20);
    assert_eq!(&sent[2..22], &sent[sent.len() - 20..]);
}

#[test]
fn frame_traverses_spim_and_inversion_runs_without_cpu_writes() {
    let mut port = Lcd::configure(Io::default()).unwrap();
    let mut screen = Display::start(&mut port).unwrap();
    screen.pixel(0, 0, Color::Black);
    assert_eq!(screen.flush(), Ok(1));
    let io = &mut port.io;
    assert_eq!(io.read(SPI + 0x508), 4);
    assert_eq!(io.read(SPI + 0x50c), 6);
    assert_eq!(io.read(SPI + 0x510), 1 << 31);
    assert_eq!(io.read(SPI + 0x524), 0x0800_0000);
    assert_eq!(io.read(SPI + 0x554), 0);
    assert_eq!(io.read(SPI + 0x500), 0);
    assert_eq!(io.read(P0 + 0x504) & (1 << 8), 0);
    assert_eq!(&io.sent[..4], &[0x20, 0, 0x80, 0x80]);
    assert_eq!(&io.sent[4..19], &[0xff; 15]);
    assert_eq!(&io.sent[19..], &[0xfe, 0, 0]);
    assert_eq!(32768 / (io.read(0x4002_4508) + 1), 128);
    assert!(io.disp && io.vcom);
    for i in 1..=128 {
        io.tick();
        assert!(io.disp);
        assert_eq!(io.vcom, i % 2 == 0);
    }
    assert_eq!(port.enable(64), Err(Error::Mode));
}

#[test]
fn conflicting_clock_and_no_tick_fail_closed() {
    let mut io = Io::default();
    io.write(0x4000_0418, 0x10000);
    assert!(matches!(Lcd::configure(io), Err(Error::Clock)));
    let mut port = Lcd::configure(Io {
        rtc_fault: true,
        ..Io::default()
    })
    .unwrap();
    assert_eq!(port.enable(60), Err(Error::Mode));
    assert!(matches!(Display::start(&mut port), Err(Error::Tick)));
    assert_eq!(port.io.read(0x4001_f508), 1);
    assert_eq!(port.io.read(0x4002_4004), 1);
    assert_eq!(port.io.read(0x4000_6514), 0);
    assert_eq!(port.io.read(0x4000_6510), 0);
}

#[test]
fn shutdown_rejects_idle_and_failed_startup_even_on_a_second_enable() {
    let port = Lcd::configure(Io::default()).unwrap();
    assert_eq!(unsafe { port.prepare_power_off() }, Err(Error::Mode));
    let mut port = Lcd::configure(Io {
        rtc_fault: true,
        ..Io::default()
    })
    .unwrap();
    assert!(matches!(Display::start(&mut port), Err(Error::Tick)));
    assert_eq!(port.enable(64), Err(Error::Mode));
    assert_eq!(unsafe { port.prepare_power_off() }, Err(Error::Mode));
}

#[test]
fn shutdown_requires_idle_spi_and_intact_gpio() {
    for (reg, value) in [
        (SPI + 0x500, 7),
        (SPI + 0x50c, 0),
        (SPI + 0x510, 4),
        (SPI + 0x538, 1),
        (P0 + 0x504, 1 << 8),
        (P1 + 0x504, 1 << 9),
        (P0 + 0x764, 3),
    ] {
        let mut port = Lcd::configure(Io::default()).unwrap();
        Display::start(&mut port).unwrap();
        port.io.write(reg, value);
        assert_eq!(unsafe { port.prepare_power_off() }, Err(Error::Transfer));
    }
}

#[test]
fn unsafe_spi_settings_and_stale_end_prevent_panel_start() {
    for fault in [
        (SPI + 0x524, 0x1000_0000),
        (SPI + 0x554, 2),
        (SPI + 0x508, 0),
        (SPI + 0x50c, 0),
        (SPI + 0x510, 4),
    ] {
        let io = Io {
            stuck_register: Some(fault),
            ..Io::default()
        };
        assert!(matches!(Lcd::configure(io), Err(Error::Transfer)));
    }
    let mut port = Lcd::configure(Io {
        stuck_register: Some((SPI + 0x118, 1)),
        ..Io::default()
    })
    .unwrap();
    assert!(matches!(Display::start(&mut port), Err(Error::Transfer)));
    assert!(port.io.sent.is_empty());
    assert_eq!(port.io.read(P0 + 0x504) & (1 << 8), 0);
    assert_eq!(port.io.read(0x4002_4000), 0);
    assert!(!port.io.disp && !port.io.vcom);
}

#[test]
fn incomplete_route_or_stale_tick_never_starts_rtc2() {
    for fault in [
        (0x4000_6510, 0),
        (0x4000_6514, 0),
        (0x4001_f510, 0),
        (0x4001_f514, 0),
        (0x4001_f910, 0),
        (0x4001_f504, 30), // pulse channels work, inversion channel does not
        (0x4002_4508, 0),
        (0x4002_4344, 0),
        (0x4002_4100, 1),
    ] {
        let mut port = Lcd::configure(Io {
            stuck_register: Some(fault),
            ..Io::default()
        })
        .unwrap();
        assert!(matches!(Display::start(&mut port), Err(Error::Tick)));
        assert_eq!(port.io.sent, [0x20, 0]);
        assert_eq!(port.io.read(0x4002_4000), 0);
        assert_eq!(port.io.read(0x4001_f508), 1);
        assert_eq!(port.io.read(0x4000_6514), 0);
        assert_eq!(port.io.read(0x4000_6510), 0);
        assert!(!port.io.disp && !port.io.vcom);
    }
}

#[test]
fn hardware_pulse_checks_routes_and_rejects_stale_events_before_start() {
    for fault in [
        (0x4001_a510, 3),
        (0x4001_a200, 0),
        (0x4001_a540, 0),
        (0x4001_a544, 0),
        (0x4001_a548, 1),
        (0x4001_a54c, 48),
        (0x4001_a148, 1),
        (0x4000_6518, 0),
        (0x4001_f504, 0),
        (0x4001_f51c, 0),
        (0x4001_f524, 0),
        (0x4001_f52c, 0),
        (0x4001_f534, 0),
        (0x4001_f91c, SPI + 0x10),
    ] {
        let mut lcd = Lcd::configure(Io {
            stuck_register: Some(fault),
            ..Io::default()
        }).unwrap();
        assert!(matches!(Display::start(&mut lcd), Err(Error::Transfer)), "{fault:?}");
        assert!(lcd.io.pulses.is_empty());
        assert_eq!(lcd.io.read(SPI+0x500), 0);
        assert_eq!(lcd.io.read(0x4001_f500), 0);
        assert_eq!(lcd.io.read(0x4000_6518), 0);
    }
}

#[test]
fn pulse_records_end_time_and_preserves_other_ppi_channels() {
    for (offset, valid) in [(-2, false), (-1, true), (0, true), (8, true), (9, false)] {
        let mut lcd = Lcd::transport(Io { capture_offset: offset, ..Io::default() }).unwrap();
        lcd.io.write(0x4001_f504, 1 << 8);
        assert_eq!(lcd.scrub().is_ok(), valid);
        assert!(!lcd.io.timer_powered);
        if valid {
            for offset in [0x200, 0x540, 0x544, 0x548, 0x54c, 0x140, 0x144, 0x148, 0x14c] {
                assert_eq!(lcd.io.read(0x4001_a000 + offset), 0);
            }
        }
        assert_eq!(lcd.io.pulses, [(4, 16, 60)]);
        assert_eq!(lcd.io.read(0x4001_f500), 1 << 8);
        assert_eq!(lcd.io.read(0x4000_6518), 0);
        assert_eq!(lcd.io.read(SPI+0x500), 0);
    }
}

#[test]
fn changed_settings_during_staging_prevent_a_pulse() {
    for (addr, value) in [
        (SPI + 0x524, 0),
        (SPI + 0x510, 0),
        (SPI + 0x200, 1),
        (0x4001_f514, 0),
    ] {
        let mut lcd = Lcd::configure(Io::default()).unwrap();
        Display::start(&mut lcd).unwrap();
        lcd.select(true).unwrap();
        lcd.io.write(addr, value);
        assert!(lcd.write(&[0; 20]).is_err());
        assert_eq!(lcd.io.pulses.len(), 1);
        assert!(!lcd.io.timer_powered);
        assert_eq!(lcd.io.read(0x4000_6518), 0);
    }
}

#[test]
fn stalled_host_cannot_select_glass_before_staging_or_repeat_a_pulse() {
    let mut lcd = Lcd::transport(Io::default()).unwrap();
    lcd.select(true).unwrap();
    assert!(lcd.io.pulses.is_empty());
    assert_eq!(lcd.io.read(0x4000_6518), 0);
    assert_eq!(lcd.io.read(P0+0x504) & 256, 0);
    for size in [0, 1, 3, 19, 21] {
        assert_eq!(lcd.write(&[0; 21][..size]), Err(Error::Mode));
    }
    lcd.write(&[0; 20]).unwrap();
    assert_eq!(lcd.write(&[0; 20]), Err(Error::Mode));
    assert_eq!(lcd.io.pulses, [(4, 16, 348)]);
    lcd.select(false).unwrap();
}

#[test]
fn stale_stopped_quarantines_dma_but_leaves_inversion_running() {
    let mut port = Lcd::configure(Io::default()).unwrap();
    Display::start(&mut port).unwrap();
    port.io.spi_fault = true;
    port.io.stop_fault = true;
    port.io.stuck_register = Some((SPI + 0x104, 1));
    port.select(true).unwrap();
    assert_eq!(port.write(&[0x80; 20]), Err(Error::Stalled));
    assert_eq!(port.io.read(P0 + 0x504) & (1 << 8), 0);
    assert_eq!(port.io.read(SPI + 0x014), 1);
    assert_eq!(port.write(&[0x20, 0]), Err(Error::Stalled));
    assert_eq!(port.io.staged, [0x80; 20]);
    for _ in 0..128 {
        let previous = port.io.vcom;
        port.io.tick();
        assert!(port.io.disp && port.io.vcom != previous);
    }
}

#[test]
fn a_running_panel_rechecks_control_and_inversion_on_both_sides_of_each_line() {
    for (addr, value, expected) in [
        (P0 + 0x720, 0, Error::Transfer),
        (P0 + 0x718, 0, Error::Transfer),
        (P1 + 0x504, 1 << 9, Error::Transfer),
        (SPI + 0x510, 4, Error::Transfer),
        (0x4000_0418, 0x10000, Error::Tick),
        (0x4001_f910, 0, Error::Tick),
        (0x4002_4344, 0, Error::Tick),
        (0x4000_6510, 0, Error::Tick),
    ] {
        for late in [false, true] {
            let mut port = Lcd::configure(Io::default()).unwrap();
            Display::start(&mut port).unwrap();
            if late {
                port.select(true).unwrap();
                port.write(&[0x80; 20]).unwrap();
            }
            port.io.registers.insert(addr, value);
            if late {
                assert_eq!(port.select(false), Err(expected));
            }
            assert_eq!(port.select(true), Err(expected));
            assert_eq!(port.io.sent.len(), if late { 22 } else { 2 });
            assert_eq!(port.io.read(SPI + 0x500), 0);
            assert_eq!(port.io.read(P0 + 0x504) & (1 << 8), 0);
        }
    }
}

#[test]
fn missed_task_disconnect_requires_repaint_or_reset() {
    for drops in [1, 2] {
        let mut port = Lcd::configure(Io {
            drop_release_on_line: drops,
            ..Io::default()
        })
        .unwrap();
        let mut screen = Display::start(&mut port).unwrap();
        screen.pixel(0, 0, Color::Black);
        screen.pixel(1, 0, Color::Black);
        if drops == 1 {
            assert_eq!(screen.flush(), Err(Error::Transfer));
            assert_eq!(screen.flush(), Ok(128));
            assert_eq!(port.io.sent.len(), 2 + 20 + 128 * 20);
        } else {
            assert_eq!(screen.flush(), Err(Error::Stalled));
            assert_eq!(screen.flush(), Err(Error::Stalled));
            assert_eq!(port.io.sent.len(), 2 + 20);
            assert_eq!(port.select(true), Err(Error::Stalled));
        }
        assert_eq!(port.io.read(SPI + 0x500), 0);
        assert!(port.io.disp);
    }
}

#[test]
fn dma_retry_requires_stop_acknowledgement() {
    for stalled in [false, true] {
        let mut port = Lcd::configure(Io {
            spi_fault: true,
            stop_fault: stalled,
            ..Io::default()
        })
        .unwrap();
        let error = if stalled {
            Error::Stalled
        } else {
            Error::Transfer
        };
        port.select(true).unwrap();
        assert_eq!(port.write(&[0x20, 0]), Err(error));
        assert!(!port.io.timer_powered);
        let ready = if stalled { Err(Error::Stalled) } else { Ok(()) };
        assert_eq!(port.select(false), ready);
        assert_eq!(port.io.read(P0 + 0x504) & (1 << 8), 0);
        port.io.spi_fault = false;
        assert_eq!(port.select(true), ready);
        if stalled {
            assert_eq!(port.write(&[0x80; 20]), Err(Error::Stalled));
            assert_eq!(port.io.staged, [0x20, 0]);
        } else {
            assert_eq!(port.write(&[0x80; 20]), Ok(()));
        }
    }
}

#[test]
fn startup_faults_are_bounded_and_leave_the_led_off() {
    for (fault, count) in [
        (Error::Clock, 2),
        (Error::Tick, 2),
        (Error::Mode, 3),
        (Error::Transfer, 3),
        (Error::Stalled, 3),
    ] {
        let mut controls = Controls::configure(Io::default());
        controls.signal_fault(fault);
        let io = controls.0;
        assert_eq!(io.power_waits, [(false, 40_000)].repeat(2 * count));
        assert_eq!(io.read(P0 + 0x504), 1 << 24);
        assert_eq!(io.read(P1 + 0x504), (1 << 8) | 1);
        assert_eq!(io.read(0x4000_0008), 0);
        assert_eq!(io.read(SPI + 0x500), 0);
        assert!(io.sent.is_empty());
    }
}

#[test]
fn active_low_buttons_and_rgb_active_high_white() {
    let mut controls = Controls::configure(Io::default());
    // PIN_CNF for D4 uses H0S1 on all three cathodes. FLASH drives a MOSFET.
    assert_eq!(controls.0.read(P0 + 0x760), 0x103);
    assert_eq!(controls.0.read(P1 + 0x700), 0x103);
    assert_eq!(controls.0.read(P1 + 0x720), 0x103);
    assert_eq!(controls.0.read(P0 + 0x75c), 3);
    controls.0.write(P1 + 0x510, 1 << 11);
    assert_eq!(controls.pressed(), [true, false, true]);
    assert_eq!(controls.0.read(P0 + 0x504), 1 << 24);
    assert_eq!(controls.0.read(P1 + 0x504), (1 << 8) | 1);
    controls.rgb(true, false, true);
    controls.flashlight(true);
    assert_eq!(controls.0.read(P0 + 0x504), 1 << 23);
    assert_eq!(controls.0.read(P1 + 0x504), 1);
}

#[test]
fn boot_checks_both_reset_words_and_releases_clock_and_loads() {
    for (a, b, expected) in [
        (18, 18, true),
        (18, 19, false),
        (u32::MAX, u32::MAX, false),
        (0x8000_0012, 0x8000_0012, false),
    ] {
        let mut io = Io::default();
        io.write(0x1000_1200, a);
        io.write(0x1000_1204, b);
        io.write(P1 + 0x504, 0xe000);
        io.write(P0 + 0x504, (1 << 20) | (1 << 21) | (1 << 27));
        assert_eq!(bench::initialize(&mut io), [expected, true]);
        assert_eq!(io.read(0x1000_1200), a);
        assert_eq!(io.read(0x1000_1204), b);
        assert_eq!(io.read(0x4000_0004), 1);
        assert_eq!(io.read(P1 + 0x504), 0x101);
        assert_eq!(io.read(P0 + 0x504), 1 << 24);
    }
    let mut io = Io {
        crystal_missing: true,
        ..Io::default()
    };
    assert_eq!(bench::initialize(&mut io), [false, false]);
    assert_eq!(io.read(0x4000_0004), 1);
}

#[test]
fn restore_all_retained_pins_except_reserved_pads() {
    let mut io = Io::default();
    for (bank, width) in [(P0, 32), (P1, 16)] {
        io.write(bank + 0x504, if bank == P0 { 0xfeff_ffff } else { 0xfefe });
        io.write(bank + 0x524, 1);
        for bit in 0..width {
            io.write(bank + 0x700 + 4 * bit, 0x3000d);
        }
    }
    crate::adapter::restore_pins(&mut io);
    assert_eq!(io.read(P0 + 0x504), !0x0ab0_0150);
    assert_eq!(io.read(P1 + 0x504), 0x1dff);
    for (bank, width) in [(P0, 32), (P1, 16)] {
        assert_eq!(io.read(bank + 0x524), 0);
        for bit in 0..width {
            let expected = match (bank, bit) {
                (P0, 4 | 6 | 8 | 20 | 21 | 23 | 27) | (P1, 9 | 13..=15) => 3,
                (P0, 25) => 0x303,
                (P0, 24) | (P1, 0 | 8) => 0x103,
                (P0, 2 | 3 | 5 | 7 | 11..=16 | 19 | 22 | 26 | 28) => 2,
                (P1, 10..=12) => 0,
                _ => 0x3000d,
            };
            assert_eq!(io.read(bank + 0x700 + 4 * bit), expected, "{bank:#x}.{bit}");
        }
    }
}

#[test]
fn motion_probe_uses_repeated_start_and_leaves_sensor_idle() {
    let mut bus = MotionBus::configure(Io::default());
    assert_eq!(bus.io.read(0x4000_3508), 15);
    assert_eq!(bus.io.read(0x4000_350c), 13);
    assert_eq!(bus.io.read(0x4000_3524), 0x0198_0000);
    assert!(bench::check_motion(&mut bus));
    assert_eq!(bus.io.motion_config, [7, 0, 0, 128, 0, 0]);
    assert_eq!(bus.io.read(0x4000_3500), 0);
}

#[test]
fn failed_twim_never_returns_partial_data_or_reuses_stalled_ram() {
    let mut bus = MotionBus::configure(Io::default());
    let mut data = [0x55];
    assert_eq!(bus.write(0x19, &[]), Err(BusError::Invalid));
    assert_eq!(bus.write(0x81, &[1]), Err(BusError::Invalid));
    assert_eq!(bus.write(0x19, &[1; 17]), Err(BusError::Invalid));
    assert_eq!(
        bus.write_read(0x19, &[15], &mut [0; 17]),
        Err(BusError::Invalid)
    );
    bus.io.twim_short = true;
    assert_eq!(
        bus.write_read(0x19, &[15], &mut data),
        Err(BusError::Transfer)
    );
    bus.io.twim_nack = true;
    assert_eq!(
        bus.write_read(0x19, &[15], &mut data),
        Err(BusError::Transfer)
    );
    bus.io.stop_fault = true;
    assert_eq!(
        bus.write_read(0x19, &[15], &mut data),
        Err(BusError::Stalled)
    );
    assert_eq!(data, [0x55]);
    bus.io.twim_nack = false;
    assert_eq!(bus.write(0x19, &[0x20, 0x07]), Err(BusError::Stalled));
    assert_eq!(bus.io.staged, [15]);
}

#[test]
fn key_wake_and_rtc_deadlines_survive_wrap_and_late_work() {
    let mut keys = Controls::configure(Io::default());
    keys.0.write(P1 + 0x510, 1 << 11);
    let state = keys.pressed();
    keys.0.write(0x4002_4504, 0xff_fffe);
    bench::wait(&mut keys, state, 0xff_fffe, 1);
    assert_eq!(keys.0.sleeps, 1);
    assert_eq!(keys.0.read(0x4002_4540), 1);
    assert_eq!(keys.0.read(0x4002_4304), 1 << 16);
    assert_eq!(keys.0.read(0x4000_6304), 1 << 31);
    assert_eq!(keys.0.read(0xe000_e100), 1 << 6);
    assert_eq!(keys.0.read(0xe000_e104), 1 << 4);
    for (pin, sense) in [(10, 2), (11, 3), (12, 2)] {
        assert_eq!(keys.0.read(P1 + 0x700 + 4 * pin), sense << 16);
    }
    keys.0.write(0x4002_4504, 4);
    bench::wait(&mut keys, state, 0xff_fffe, 4);
    keys.0.write(P1 + 0x510, 0);
    bench::wait(&mut keys, state, 4, 128);
    assert_eq!(keys.0.sleeps, 1);
}

#[test]
fn key_races_while_rearming_do_not_sleep_over_a_held_change() {
    for before in 0..8 {
        for after in 0..8 {
            for pin in 10..=12 {
                let mut keys = Controls::configure(Io::default());
                keys.0.write(P1 + 0x510, before << 10);
                let sample = keys.pressed();
                bench::wait(&mut keys, sample, 0, 128);
                assert_eq!(keys.0.sleeps, 1);
                keys.0.race_on_sense = Some((P1 + 0x700 + 4 * pin, after << 10));
                bench::wait(&mut keys, sample, 0, 128);
                assert_eq!(keys.0.sleeps, if before == after { 2 } else { 1 });
                assert!(keys.0.race_on_sense.is_none());
                assert_eq!(keys.0.read(0x4000_617c), 0);
            }
        }
    }
}

#[test]
fn retire_both_pending_wakes_without_stopping_inversion() {
    let mut keys = Controls::configure(Io::default());
    bench::retire_wakes(&mut keys.0);
    assert_eq!(keys.0.read(0x4002_4308), 0); // no RTC access before startup
    bench::wait(&mut keys, [true; 3], 0, 10);
    let io = &mut keys.0;
    io.write(0x4000_617c, 1);
    io.write(0x4002_4140, 1);
    io.write(0x4002_4344, 1);
    io.write(0x4001_f504, 1);
    for (base, mask) in [(0xe000_e100, 0x40), (0xe000_e104, 0x10)] {
        io.write(base, mask | 2);
        io.write(base + 0x100, mask | 2);
    }
    bench::retire_wakes(io);
    for addr in [0xe000_e100, 0xe000_e104, 0xe000_e200, 0xe000_e204] {
        assert_eq!(io.read(addr), 2);
    }
    for addr in [
        0x4000_617c, 0x4000_6304, 0x4002_4140, 0x4002_4304,
        0x5000_0a28, 0x5000_0a2c, 0x5000_0a30,
    ] {
        assert_eq!(io.read(addr), 0);
    }
    assert_eq!(io.read(0x4002_4344), 1);
    assert_eq!(io.read(0x4001_f500), 1);
    assert_eq!(io.read(0x4002_4004), 0);
}

#[test]
fn battery_releases_divider_and_rejects_stale_dma() {
    use crate::{AdcError, Battery};
    use w1_bsp::battery::Error as Reading;
    let mut meter = Battery::configure(Io {
        adc_value: 1792,
        ..Io::default()
    });
    let off = |io: &Io| assert_eq!(io.read(P1 + 0x504) & (1 << 15), 0);
    off(&meter.0.io);
    assert_eq!(meter.millivolts(), Ok(4200));
    off(&meter.0.io);
    // A real prior result remains in the model. Never reuse it when
    // the next conversion cannot start from cleared events.
    for flag in [0x4000_7100, 0x4000_7104, 0x4000_7114] {
        meter.0.io.stuck_register = Some((flag, 1));
        assert_eq!(meter.millivolts(), Err(Reading::Adc(AdcError::Transfer)));
        assert_eq!(meter.0.io.adc_stages, 1);
        assert_eq!(meter.0.io.read(0x4000_7500), 0);
        off(&meter.0.io);
    }
    meter.0.io.stuck_register = None;
    // Reuse the same instance to leave old event flags and data behind.
    for fault in 0..3 {
        meter.0.io.adc_start_fault = fault == 0;
        meter.0.io.adc_end_fault = fault == 1;
        meter.0.io.adc_short = fault == 2;
        assert_eq!(meter.millivolts(), Err(Reading::Adc(AdcError::Transfer)));
        off(&meter.0.io);
        assert_eq!(meter.0.io.read(0x4000_7500), 0);
    }
    meter.0.io.adc_short = false;
    meter.0.io.adc_value = -1;
    assert_eq!(meter.millivolts(), Err(Reading::OutOfRange(-1)));
    off(&meter.0.io);
    meter.0.io.adc_value = 1536;
    assert_eq!(meter.millivolts(), Ok(3600));
    meter.0.io.stop_fault = true;
    assert_eq!(meter.millivolts(), Err(Reading::Adc(AdcError::Stalled)));
    off(&meter.0.io);
    meter.0.io.stop_fault = false;
    let stages = meter.0.io.adc_stages;
    assert_eq!(meter.millivolts(), Err(Reading::Adc(AdcError::Stalled)));
    assert_eq!(meter.0.io.adc_stages, stages);
    off(&meter.0.io);
}

#[test]
fn sound_plays_four_cycles_per_ms_then_stops_low() {
    use w1_bsp::sound::Step::*;
    let mut io = Io::default();
    io.write(P0 + 0x508, 1 << 27);
    let mut buzzer = crate::Sounder::configure(io);
    assert_eq!(buzzer.play(&[Tone(2), Rest(1), Tone(1)]), Ok(()));
    let io = &buzzer.0.io;
    assert_eq!(io.waveform, [0x87d0, 0x87d0, 0x8000, 0x87d0, 0x8000]);
    assert_eq!(io.read(0x4002_d004), 0); // hardware stop, no CPU task
    assert_eq!(io.read(0x4002_d500), 0);
    assert_eq!(io.read(0x4002_d560), 1 << 31);
    assert_eq!(io.read(P0 + 0x504) & (1 << 27), 0);
    assert_eq!(buzzer.play(&[Tone(250)]), Ok(()));
    assert_eq!(buzzer.0.io.waveform.len(), 251);
}

#[test]
fn sound_clears_stale_events_and_never_reuses_stalled_dma() {
    use crate::SoundError::*;
    use w1_bsp::sound::{Error::Output, Step::*};
    let mut buzzer = crate::Sounder::configure(Io::default());
    assert_eq!(buzzer.play(&[Tone(1)]), Ok(()));
    buzzer.0.io.pwm_stale = true;
    assert_eq!(buzzer.play(&[Tone(2)]), Err(Output(Transfer)));
    assert_eq!(buzzer.0.io.waveform, [0x87d0, 0x8000]);
    buzzer.0.io.pwm_stale = false;
    buzzer.0.io.pwm_no_end = true;
    assert_eq!(buzzer.play(&[Tone(1)]), Err(Output(Transfer)));
    buzzer.0.io.pwm_no_end = false;
    buzzer.0.io.pwm_timeout = true;
    assert_eq!(buzzer.play(&[Tone(1)]), Err(Output(Transfer)));
    assert_eq!(buzzer.0.io.read(0x4002_d004), 1);
    assert_eq!(buzzer.0.io.read(0x4002_d500), 0);
    buzzer.0.io.pwm_timeout = false;
    assert_eq!(buzzer.play(&[Tone(1)]), Ok(()));
    buzzer.0.io.stop_fault = true;
    assert_eq!(buzzer.play(&[Tone(1)]), Err(Output(Stalled)));
    buzzer.0.io.stop_fault = false;
    assert_eq!(buzzer.play(&[Tone(2)]), Err(Output(Stalled)));
    let io = &buzzer.0.io;
    assert_eq!(io.waveform, [0x87d0, 0x8000]);
    assert_eq!(io.read(0x4002_d500), 0);
    assert_eq!(io.read(0x4002_d560), 1 << 31);
    assert_eq!(io.read(P0 + 0x504) & (1 << 27), 0);
}

const SENS_WAITS: [(bool, u16); 3] = [(false, 20_000), (true, 35_000), (true, 5)];

fn sensor_io() -> Io {
    let mut io = Io::default();
    io.write(P0 + 0x510, (1 << 14) | (1 << 16)); // external pull-ups
    io
}

fn assert_sensors_off(io: &Io) {
    assert_eq!(io.read(P1 + 0x504) & (1 << 13), 0);
    assert_eq!(io.read(P0 + 0x504) & (1 << 20), 0);
    assert_eq!(io.read(P0 + 0x750), 3);
    assert_eq!(io.read(P0 + 0x758), 2);
    assert_eq!(io.read(P1 + 0x734), 3);
    assert_eq!(io.read(P0 + 0x738), 2);
    assert_eq!(io.read(P0 + 0x740), 2);
    assert_eq!(io.read(0x4000_4500), 0);
    assert_eq!(io.read(0x4000_4508), 1 << 31);
    assert_eq!(io.read(0x4000_450c), 1 << 31);
}

#[test]
fn sensor_probe_reads_only_the_three_id_registers() {
    let mut bank = Sensors::configure(sensor_io());
    let ids = w1_bsp::sensors::read_ids(&mut bank.power_on().unwrap());
    assert_eq!(ids, [Some(0x40), Some(0xb1), Some(0x28)]);
    assert_eq!(bank.io.power_waits, SENS_WAITS);
    assert_sensors_off(&bank.io);
    bank.io.twim_short = true;
    assert_eq!(w1_bsp::sensors::read_ids(&mut bank.power_on().unwrap()), [None; 3]);
    assert_sensors_off(&bank.io);
}

#[test]
fn switched_twim_power_cycles_before_access_and_releases_on_drop() {
    let mut io = sensor_io();
    io.write(P0 + 0x508, 1 << 20);
    io.write(P1 + 0x508, 1 << 13);
    let mut bank = Sensors::configure(io);
    assert_sensors_off(&bank.io);
    {
        let mut bus = bank.power_on().unwrap();
        let mut data = [0; 2];
        bus.write_read(0x10, &[0x0c], &mut data).unwrap();
        assert_eq!(data, [0x28, 0]);
        bus.write(0x10, &[0, 1, 0x80]).unwrap();
        bus.write_read(0x1e, &[0x4f], &mut data[..1]).unwrap();
        bus.write_read(0x5c, &[0x0f], &mut data[1..]).unwrap();
        assert_eq!(data, [0x40, 0xb1]);
    }
    assert_sensors_off(&bank.io);
    assert_eq!(bank.io.power_waits, SENS_WAITS);
    drop(bank.power_on().unwrap());
    assert_eq!(bank.io.power_waits.len(), 6);
    assert_sensors_off(&bank.io);
}

#[test]
fn switched_twim_rejects_transfers_after_loss_of_enable() {
    let mut io = sensor_io();
    io.lose_enable = true;
    let mut bank = Sensors::configure(io);
    {
        let mut bus = bank.power_on().unwrap();
        bus.write(0x10, &[0, 1, 0x80]).unwrap();
        let mut data = [0x55; 2];
        assert_eq!(
            bus.write_read(0x10, &[0x0c], &mut data),
            Err(BusError::Transfer)
        );
        assert_eq!(data, [0x55; 2]);
    }
    assert_eq!(bank.io.staged, [0, 1, 0x80]);
    assert_sensors_off(&bank.io);
}

#[test]
fn switched_twim_faults_release_power_and_never_publish_partial_reads() {
    fn read(bank: &mut Sensors, out: &mut [u8]) -> Result<(), BusError> {
        bank.power_on()?.write_read(0x10, &[0x0c], out)
    }
    let mut data = [0x55; 2];
    let mut bank = Sensors::configure(Io::default()); // lines stuck low
    assert_eq!(read(&mut bank, &mut data), Err(BusError::Transfer));
    assert!(bank.io.staged.is_empty());
    assert_sensors_off(&bank.io);
    for fault in 0..3 {
        let mut bank = Sensors::configure(sensor_io());
        bank.io.twim_nack = fault == 0;
        bank.io.twim_short = fault == 1;
        bank.io.twim_timeout = fault == 2;
        assert_eq!(read(&mut bank, &mut data), Err(BusError::Transfer));
        assert_eq!(data, [0x55; 2]);
        assert_sensors_off(&bank.io);
        bank.io.twim_nack = false;
        bank.io.twim_short = false;
        bank.io.twim_timeout = false;
        assert_eq!(read(&mut bank, &mut [0; 2]), Ok(()));
    }
}

#[test]
fn switched_twim_stall_locks_only_its_own_controller() {
    let mut io = sensor_io();
    io.twim_nack = true;
    io.stop_fault = true;
    let mut bank = Sensors::configure(io);
    {
        let mut bus = bank.power_on().unwrap();
        assert_eq!(bus.write(0x10, &[0, 1, 0x80]), Err(BusError::Stalled));
        assert_eq!(bus.write(0x10, &[1]), Err(BusError::Stalled));
    }
    assert!(matches!(bank.power_on(), Err(BusError::Stalled)));
    assert_eq!(bank.io.staged, [0, 1, 0x80]);
    assert_eq!(bank.io.read(P1 + 0x504) & (1 << 13), 0);
    assert_eq!(bank.io.read(0x4000_4500), 6);
    assert_eq!(bank.io.read(0x4000_4508), 14);
    assert_eq!(bank.io.read(0x4000_450c), 16);
    assert!(bench::check_motion(&mut MotionBus::configure(Io::default())));
}

#[test]
fn trial_watchdog_requires_an_idle_timer_and_valid_clock() {
    use crate::{TrialWatchdog, WatchdogError};
    let mut retained = Io::default();
    retained.write(0x4001_0400, 1);
    assert!(TrialWatchdog::idle(retained).is_none());

    let mut busy = Io::default();
    busy.write(0x4000_0418, 0x10000); // RC, not the LCD crystal
    assert_eq!(
        TrialWatchdog::idle(busy).unwrap().arm(),
        Err(WatchdogError::Clock)
    );
    let stuck = Io {
        watchdog_fault: true,
        ..Io::default()
    };
    assert_eq!(
        TrialWatchdog::idle(stuck).unwrap().arm(),
        Err(WatchdogError::Start)
    );
    assert_eq!(TrialWatchdog::idle(Io::default()).unwrap().arm(), Ok(()));
}

fn rng_fixture() -> Io {
    let mut io = Io {
        rng_bytes: (0..32).collect(),
        ..Io::default()
    };
    io.registers.insert(0x4000_d304, 1);
    io.registers.insert(0x4000_d100, 1);
    io.registers.insert(0x4000_d508, 0xaa);
    io
}

fn check_rng_idle(io: &Io, starts: usize) {
    assert_eq!(io.rng_starts, starts);
    assert_eq!(io.rng_stops, 2);
    assert!(!io.rng_running);
    assert_eq!(io.read(0x4000_d200), 0);
    assert_eq!(io.read(0x4000_d100), 0);
}

#[test]
fn rng_requests_one_fresh_corrected_byte_at_a_time() {
    let mut io = rng_fixture();
    let seed = crate::RandomBlock::collect(&mut io).unwrap();
    assert_eq!(seed.as_bytes().as_slice(), io.rng_bytes.as_slice());
    check_rng_idle(&io, 32);
}

#[test]
fn rng_stops_after_configuration_stale_and_timeout_faults() {
    use crate::{RandomBlock, RngError};
    for address in [0x4000_d304, 0x4000_d200, 0x4000_d504] {
        let mut io = rng_fixture();
        io.rng_bad_register = Some(address);
        assert_eq!(
            RandomBlock::collect(&mut io).err(),
            Some(RngError::Configuration)
        );
        check_rng_idle(&io, 0);
    }
    let mut io = rng_fixture();
    io.rng_stale_after = Some(7);
    assert_eq!(RandomBlock::collect(&mut io).err(), Some(RngError::Stale));
    check_rng_idle(&io, 7);

    let mut io = rng_fixture();
    io.rng_bytes.truncate(31);
    assert_eq!(
        RandomBlock::collect(&mut io).err(),
        Some(RngError::Timeout)
    );
    check_rng_idle(&io, 32);
}

#[test]
fn rng_rejects_a_stuck_source_even_at_nonzero_values() {
    for value in [0, 0x5a, 0xff] {
        let mut io = rng_fixture();
        io.rng_bytes.fill(value);
        assert_eq!(
            crate::RandomBlock::collect(&mut io).err(),
            Some(crate::RngError::Constant)
        );
        check_rng_idle(&io, 32);
    }
}

// Each pair gives the first RTC1 tick and the active-low keys pressed.
fn recovery_trace(keys: &'static [(u32, u32)]) -> Io {
    Io {
        keys,
        rtc1_step: 1,
        ..Io::default()
    }
}

#[test]
fn only_center_at_reset_latches_recovery() {
    for mask in 0u32..8 {
        let mut io = Io::default();
        io.write(P1 + 0x510, (!mask & 7) << 10);
        assert_eq!(crate::RecoveryKeys::latch(io).is_some(), mask == 2);
    }
}

#[test]
fn activation_needs_release_new_center_hold_and_release_again() {
    // Stable at tick 122. Tick 1147 is the first full second after
    // discounting a fractional tick, and must still sample KEY2 down.
    const CASES: &[(&[(u32, u32)], bool)] = &[
        (&[(0, 2)], false),
        (&[(0, 2), (40, 0)], false),
        (&[(0, 2), (40, 0), (52, 2), (1600, 0)], false),
        (&[(0, 2), (40, 0), (100, 2), (1147, 0)], false),
        (&[(0, 2), (40, 0), (100, 2), (1148, 0)], true),
        (&[(0, 2), (40, 0), (100, 2)], false),
        (&[(0, 2), (40, 0), (100, 5), (5600, 0)], false),
        (&[(0, 2), (40, 0), (100, 2), (1400, 7), (1500, 0)], false),
        (&[(0, 2), (40, 0), (100, 2), (800, 0), (801, 2), (1600, 0)], false),
    ];
    for &(trace, expected) in CASES {
        let keys = crate::RecoveryKeys::latch(recovery_trace(trace)).unwrap();
        assert_eq!(keys.wait_for_activation(), Ok(expected), "{trace:?}");
    }
}

#[test]
fn activation_cannot_use_a_bad_clock_or_missing_samples() {
    let trace: &'static [_] = &[(0, 2), (40, 0), (100, 2), (1400, 0)];
    let mut io = recovery_trace(trace);
    io.write(0x4000_0418, 1 << 16);
    let keys = crate::RecoveryKeys::latch(io).unwrap();
    assert_eq!(keys.wait_for_activation(), Err(Error::Clock));
    for step in [0, 5] {
        let mut io = recovery_trace(trace);
        io.rtc1_step = step;
        assert_eq!(
            crate::RecoveryKeys::measure(&mut io, Gesture::Activate),
            Err(Error::Tick)
        );
        assert_eq!(io.read(0x4001_1004), 1);
    }
}

#[test]
fn wipe_requires_new_outer_chord_full_hold_and_final_release() {
    // Hold starts at tick 122 after 22 quiet ticks. At 5242 the RTC
    // could still overestimate by almost one tick. Only 5243 qualifies.
    const CASES: &[(&[(u32, u32)], Option<u32>)] = &[
        (&[(0, 2), (40, 0), (100, 5), (5243, 0)], None),
        (&[(0, 2), (40, 0), (100, 5), (5244, 0)], Some(5000)),
        (&[(0, 2), (40, 0), (80, 1), (400, 5), (5700, 0)], Some(5000)),
        (&[(0, 2), (40, 0), (80, 4), (400, 5), (5700, 0)], Some(5000)),
        (&[(0, 2), (40, 0), (80, 4), (620, 5), (5900, 0)], None),
        (&[(0, 2), (40, 5), (5500, 0)], None),
        (&[(0, 2), (40, 0), (52, 5), (5500, 0)], None),
        (&[(0, 2), (40, 0), (100, 5), (600, 1), (601, 5), (6000, 0)], None),
        (&[(0, 2), (40, 0), (100, 5), (600, 7), (601, 5), (6000, 0)], None),
        (&[(0, 2), (40, 0), (100, 2), (150, 5), (6000, 0)], None),
        (&[(0, 2), (40, 0), (100, 5), (5500, 4)], None),
        (&[(0, 2), (40, 0), (100, 5)], None),
        (&[(0, 2)], None),
    ];
    for &(trace, expected) in CASES {
        let mut io = recovery_trace(trace);
        assert_eq!(crate::RecoveryKeys::measure(&mut io, Gesture::Wipe), Ok(expected));
        assert_eq!(io.read(0x4001_1004), 1);
    }
}

#[test]
fn wipe_refuses_clock_faults_stalls_skips_and_rollover() {
    // Hold KEY2 across the counter wrap so releasing it cannot end
    // the gesture before the timebase fault is actually exercised.
    let keys: &'static [_] = &[(0, 2)];
    let mut io = recovery_trace(keys);
    io.write(0x4000_0418, 1 << 16); // RC, not the required crystal
    let held = crate::RecoveryKeys::latch(io).unwrap();
    assert_eq!(held.wait_for_wipe(), Err(Error::Clock));
    for (first, step) in [(0, 0), (0, 5), (0xff_ff00, 1)] {
        let mut io = recovery_trace(keys);
        io.rtc1.set(first);
        io.rtc1_step = step;
        assert_eq!(crate::RecoveryKeys::measure(&mut io, Gesture::Wipe), Err(Error::Tick));
        assert_eq!(io.read(0x4001_1004), 1);
    }
}

#[test]
fn loader_scrub_releases_spi_without_starting_inversion() {
    let mut panel = Lcd::transport(Io::default()).unwrap();
    panel.scrub().unwrap();
    let io = panel.io;
    assert_eq!(io.sent, [0x20, 0]);
    for offset in [0x500, 0x544, 0x548, 0x118] {
        assert_eq!(io.read(SPI + offset), 0);
    }
    assert_eq!(io.read(SPI + 0x508), 1 << 31);
    assert_eq!(io.read(SPI + 0x50c), 1 << 31);
    assert_eq!(io.read(0x4000_0008), 0);
    assert_eq!(io.read(0x4002_4000), 0);
    assert!(!io.disp && !io.vcom);
    let mut app = Lcd::configure(io).unwrap();
    Display::start(&mut app).unwrap();
    assert!(app.io.disp && app.io.vcom);
}
