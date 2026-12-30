use crate::{Controls, Error, Lcd};
use std::{collections::BTreeMap, vec::Vec};
use w1_bsp::display::{Color, Display, Panel};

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
    disp: bool,
}

impl Io {
    pub fn read(&self, addr: u32) -> u32 {
        self.registers.get(&addr).copied().unwrap_or(0)
    }

    pub fn write(&mut self, addr: u32, value: u32) {
        self.registers.insert(addr, value);
        match addr {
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
