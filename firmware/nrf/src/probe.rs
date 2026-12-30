use crate::{bench, BusError, Controls, Error, Lcd, MotionBus};
use std::{collections::BTreeMap, vec::Vec};
use w1_bsp::display::{Color, Display, Panel};
use w1_bsp::motion::I2c;

const P0: u32 = 0x5000_0000;
const P1: u32 = 0x5000_0300;
const SPI: u32 = 0x4002_3000;

#[derive(Default)]
pub(super) struct Io {
    registers: BTreeMap<u32, u32>,
    staged: Vec<u8>,
    sent: Vec<u8>,
    spi_fault: bool,
    stop_fault: bool,
    rtc_fault: bool,
    vcom: bool,
    sleeps: usize,
    crystal_missing: bool,
    motion_nack: bool,
    motion_short: bool,
    motion_config: [u8; 6],
    bus_data: Vec<u8>,
    disp: bool,
}

impl Io {
    pub fn read(&self, addr: u32) -> u32 {
        self.registers.get(&addr).copied().unwrap_or(0)
    }

    pub fn write(&mut self, addr: u32, value: u32) {
        self.registers.insert(addr, value);
        match addr {
            0x4000_0000 if !self.crystal_missing => {
                self.registers.insert(0x4000_0100, 1);
                self.registers.insert(0x4000_040c, 0x10001);
            }
            0x4000_3008 => self.twim(),
            0x4000_3014 if !self.stop_fault => {
                self.registers.insert(0x4000_3104, 1);
            }
            0x4000_0008 => {
                assert_eq!(self.read(0x4000_0518), 1);
                self.registers.insert(0x4000_0418, 0x10001);
                self.registers.insert(0x4000_0104, 1);
            }
            0x4002_3010 => {
                assert_eq!(self.read(SPI + 0x500), 7);
                assert_eq!(self.read(SPI + 0x544), 0x2000_0800);
                assert_eq!(self.read(SPI + 0x548) as usize, self.staged.len());
                assert_ne!(self.read(P0 + 0x504) & (1 << 8), 0);
                if !self.spi_fault {
                    self.sent.extend(&self.staged);
                    self.registers.insert(SPI + 0x54c, self.staged.len() as u32);
                    self.registers.insert(SPI + 0x118, 1);
                }
            }
            0x4002_3014 if !self.stop_fault => {
                self.registers.insert(SPI + 0x104, 1);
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

    pub fn wait_us(&mut self, _: u16) {}

    pub fn sleep(&mut self) {
        self.sleeps += 1;
    }

    pub fn stage_bus(&mut self, bytes: &[u8]) -> (u32, u32) {
        self.staged = bytes.to_vec();
        (0x2000_1000, 0x2000_1010)
    }

    pub fn finish_bus(&mut self, bytes: &mut [u8]) {
        assert_eq!(self.read(0x4000_3104), 1);
        bytes.copy_from_slice(&self.bus_data);
    }

    fn twim(&mut self) {
        let n = self.read(0x4000_3538);
        assert_eq!(self.read(0x4000_3500), 6);
        assert_eq!(self.read(0x4000_3588), 0x19);
        assert_eq!(self.read(0x4000_3544), 0x2000_1000);
        assert_eq!(self.read(0x4000_3534), 0x2000_1010);
        assert_eq!(self.read(0x4000_3548), self.staged.len() as u32);
        assert_eq!(self.read(0x4000_3200), if n == 0 { 0x200 } else { 0x1080 });
        if self.motion_nack {
            self.registers.insert(0x4000_3124, 1);
            return;
        }
        self.bus_data.clear();
        match &self.staged[..] {
            [0x0f] => self.bus_data.push(0x33),
            [0xa0] => self.bus_data.extend(self.motion_config),
            [0xa8] => self.bus_data.extend([0; 6]),
            [0x9f, 0, rest @ ..] => self.motion_config.copy_from_slice(rest),
            [0x20, config] => self.motion_config[0] = *config,
            [0xa0, 7, 0, 0] => self.motion_config[..3].copy_from_slice(&[7, 0, 0]),
            _ => panic!("unexpected LIS3DH transaction"),
        }
        assert_eq!(self.bus_data.len() as u32, n);
        self.registers.insert(0x4000_354c, self.staged.len() as u32);
        self.registers
            .insert(0x4000_353c, if self.motion_short { 0 } else { n });
        self.registers.insert(0x4000_3104, 1);
    }

    fn tick(&mut self) {
        assert_eq!(self.read(0x4002_4344), 1);
        assert_eq!(self.read(0x4001_f504), 1);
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
fn frame_traverses_spim_and_inversion_runs_without_cpu_writes() {
    let mut port = Lcd::configure(Io::default()).unwrap();
    let mut screen = Display::start(&mut port).unwrap();
    screen.pixel(0, 0, Color::Black);
    assert_eq!(screen.flush(), Ok(1));
    let io = &mut port.io;
    assert_eq!(io.read(SPI + 0x508), 4);
    assert_eq!(io.read(SPI + 0x50c), 6);
    assert_eq!(io.read(SPI + 0x510), 1 << 31);
    assert_eq!(io.read(SPI + 0x524), 0x1000_0000);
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
        port.select(true);
        assert_eq!(port.write(&[0x20, 0]), Err(error));
        port.select(false);
        assert_eq!(port.io.read(P0 + 0x504) & (1 << 8), 0);
        port.io.spi_fault = false;
        port.select(true);
        if stalled {
            assert_eq!(port.write(&[0x80]), Err(Error::Stalled));
            assert_eq!(port.io.staged, [0x20, 0]);
        } else {
            assert_eq!(port.write(&[0x80]), Ok(()));
        }
    }
}

#[test]
fn active_low_buttons_and_rgb_active_high_white() {
    let mut controls = Controls::configure(Io::default());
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
        io.write(P0 + 0x504, (1 << 19) | (1 << 20) | (1 << 27));
        assert_eq!(bench::initialize(&mut io), [expected, true]);
        assert_eq!(io.read(0x1000_1200), a);
        assert_eq!(io.read(0x1000_1204), b);
        assert_eq!(io.read(0x4000_0004), 1);
        assert_eq!(io.read(P1 + 0x504), 0);
        assert_eq!(io.read(P0 + 0x504), 0);
    }
    let mut io = Io {
        crystal_missing: true,
        ..Io::default()
    };
    assert_eq!(bench::initialize(&mut io), [false, false]);
    assert_eq!(io.read(0x4000_0004), 1);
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
    bus.io.motion_short = true;
    assert_eq!(
        bus.write_read(0x19, &[15], &mut data),
        Err(BusError::Transfer)
    );
    bus.io.motion_nack = true;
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
    bus.io.motion_nack = false;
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
