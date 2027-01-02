//! A register model of the nRF52840 with the W1 around it, for host tests.
use crate::{
    adapter::{config, port, restore_pins},
    mic::SAMPLES,
    radio::PACKET,
    recovery::Gesture,
    Beacon, Controls, Error, Infrared, Lcd, Microphone, SensorBus, Sounder, Ticker,
};
use std::{cell::Cell, collections::BTreeMap, vec, vec::Vec};
use w1_bsp::{
    battery::Charger,
    display::{Color, Display, Panel, MAX_WRITE, SIDE},
    ir::Command,
    pins::*,
    sound::{Output, Step::*},
    I2c,
};

const SPI: u32 = 0x4002_3000;
const TWIM: u32 = 0x4000_3000;
const PDM: u32 = 0x4001_d000;
const RNG: u32 = 0x4000_d000;
const RTC1: u32 = 0x4001_1000;
const RTC2: u32 = 0x4002_4000;
const SOUNDER: u32 = 0x4002_d000;
const CARRIER: u32 = 0x4001_c000;
const TIMER: u32 = 0x4000_9000;
const RADIO: u32 = 0x4000_1000;
const LFCLK: u32 = 0x4000_0418;
const GPIOTE: u32 = 0x4000_6000;

/// What is wrong with the chip or the board.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
enum Fault {
    #[default]
    None,
    /// DMA ends after all but one byte.
    Short,
    /// The peripheral never reports its end, but does stop.
    Hang,
    /// It does not even stop.
    Stuck,
    /// No part answers on the sensor bus.
    Nack,
    /// A counter or crystal does not run.
    Dead,
    /// The random number source misses a configuration bit.
    Register(u32),
    /// The flag comes back after this many random bytes.
    Stale(usize),
}

#[derive(Default)]
pub(crate) struct Io {
    registers: BTreeMap<u32, u32>,
    fault: Fault,
    /// Microseconds waited.
    waited: Cell<u64>,
    memory: Vec<u8>,
    waves: [Vec<[u16; 2]>; 2],
    frames: Vec<Vec<u8>>,
    writes: Vec<(u8, Vec<u8>)>,
    reply: Vec<u8>,
    /// Pressed keys from each RTC1 tick on, as a bit mask.
    keys: &'static [(u32, u32)],
    /// Microseconds waited after which every key is up.
    let_go: Option<u64>,
    rtc1: Cell<u32>,
    rtc1_step: u32,
    ticks: Cell<u32>,
    random: Vec<u8>,
    starts: usize,
    audio: Vec<i16>,
    /// Bits an addressed sensor still holds SDA low for.
    sda_held: u32,
    /// Receiver output follows the carrier.
    reflect: bool,
    sleeps: usize,
    /// Transfers take their time, in reads of one processor cycle.
    slow: bool,
    busy: Cell<u32>,
    /// Outputs of the GPIOTE channels.
    lit: [bool; 5],
    /// Microseconds waited when DISP rose.
    displayed: u64,
    /// Microseconds waited when the last select began.
    selected: Option<u64>,
    adverts: Vec<u32>,
}

impl Io {
    fn faulty(fault: Fault) -> Self {
        Self { fault, ..Self::default() }
    }

    fn get(&self, addr: u32) -> u32 {
        self.registers.get(&addr).copied().unwrap_or(0)
    }

    fn put(&mut self, addr: u32, value: u32) {
        self.registers.insert(addr, value);
    }

    fn drives_high(&self, pin: Pin) -> bool {
        if let Some(channel) = self.light(pin) {
            return self.lit[channel];
        }
        self.get(port(pin) + 0x504) & pin.mask() != 0
    }

    /// The GPIOTE channel that owns a pin in task mode.
    fn light(&self, pin: Pin) -> Option<usize> {
        (0..5).find(|&n| self.get(GPIOTE + 0x510 + 4 * n as u32) == pin.psel() << 8 | 3)
    }

    fn input(&self, pin: Pin) -> bool {
        if pin == IR_RX && self.reflect {
            return self.get(CARRIER + 0x500) == 0;
        }
        if pin == COM_SENSE {
            return self.com();
        }
        if pin == SDA_MCU {
            return self.sda_held == 0;
        }
        let keys = [KEY1, KEY2, KEY3];
        if let Some(key) = keys.iter().position(|&key| key == pin) {
            let now = self.rtc1.get();
            let pressed = self.keys.iter().rev().find(|(t, _)| *t <= now);
            let let_go = self.let_go.is_some_and(|at| self.waited.get() >= at);
            return let_go || pressed.is_none_or(|(_, mask)| mask & 1 << key == 0);
        }
        // Everything else reads its test level, which is pulled up.
        self.get(0x9000_0000 + pin.psel()) == 0
    }

    fn ground(&mut self, pin: Pin) {
        self.put(0x9000_0000 + pin.psel(), 1);
    }

    /// COM oscillates while DISP is high.
    fn com(&self) -> bool {
        const HALF_US: u64 = 8_200;
        self.fault != Fault::Dead
            && self.drives_high(LCD_DISP)
            && (self.waited.get() - self.displayed) / HALF_US % 2 == 0
    }

    pub fn read(&self, addr: u32) -> u32 {
        for bank in 0..2u8 {
            if addr == 0x5000_0510 + 0x300 * u32::from(bank) {
                let pins = [KEY1, KEY2, KEY3, USB_N, STAT1, STAT2, IR_RX, SDA_MCU, COM_SENSE];
                return pins
                    .into_iter()
                    .filter(|pin| pin.port == bank && self.input(*pin))
                    .fold(0, |bits, pin| bits | pin.mask());
            }
        }
        if [SPI + 0x118, TWIM + 0x104].contains(&addr) && self.busy.get() > 0 {
            self.busy.set(self.busy.get() - 1);
            return 0;
        }
        match addr {
            _ if addr == RTC1 + 0x504 => {
                assert_eq!(self.get(RTC1), 1);
                assert_eq!(self.get(RTC1 + 0x508), 31);
                self.rtc1.set((self.rtc1.get() + self.rtc1_step) & 0xff_ffff);
                self.rtc1.get()
            }
            _ if addr == RTC2 + 0x504 => {
                if self.fault != Fault::Dead && self.get(RTC2) == 1 {
                    self.ticks.set(self.ticks.get() + 1);
                }
                self.ticks.get() / 8 & 0xff_ffff
            }
            _ => self.get(addr),
        }
    }

    pub fn write(&mut self, addr: u32, value: u32) {
        self.put(addr, value);
        let ends = self.fault != Fault::Hang && self.fault != Fault::Stuck;
        let stops = self.fault != Fault::Stuck;
        match addr {
            0x4000_0008 if self.fault != Fault::Dead => {
                assert_eq!(self.get(0x4000_0518), 1, "the crystal, not the RC source");
                self.put(LFCLK, 0x10001);
                self.put(0x4000_0104, 1);
            }
            0x4000_0000 if self.fault != Fault::Dead => {
                self.put(0x4000_0100, 1);
                self.put(0x4000_040c, 0x10001);
            }
            0x5000_0508 | 0x5000_0808 | 0x5000_050c | 0x5000_080c => {
                let bank = addr & !0xf | 4;
                let before = self.get(bank);
                let high = addr & 0xf == 8;
                self.put(bank, if high { before | value } else { before & !value });
                if high && addr == port(LCD_DISP) + 0x508 && value & LCD_DISP.mask() != 0 {
                    self.displayed = self.waited.get();
                }
                if high && addr == port(SCL_MCU) + 0x508 && value == SCL_MCU.mask() {
                    self.sda_held = self.sda_held.saturating_sub(1);
                }
            }
            0x4001_0000 => {
                assert_eq!(self.get(LFCLK), 0x10001);
                assert_eq!(self.get(0x4001_0504), 131_071);
                assert_eq!(self.get(0x4001_0508), 1);
                assert_eq!(self.get(0x4001_050c), 1);
                self.put(0x4001_0400, u32::from(self.fault != Fault::Dead));
            }
            _ if addr == RNG => {
                assert_eq!(self.get(RNG + 0x100), 0);
                if let Some(&byte) = self.random.get(self.starts) {
                    self.put(RNG + 0x508, byte.into());
                    self.put(RNG + 0x100, 1);
                }
                self.starts += 1;
            }
            _ if addr == RNG + 0x308 => {
                let stuck = self.fault == Fault::Register(RNG + 0x304);
                self.put(RNG + 0x304, stuck.into());
            }
            _ if addr == RNG + 0x100 && self.fault == Fault::Stale(self.starts) => {
                self.fault = Fault::None;
                self.put(addr, 1);
            }
            _ if Fault::Register(addr) == self.fault => self.put(addr, 0),
            _ if addr == SPI + 0x010 => {
                assert_eq!(self.get(SPI + 0x500), 7);
                assert!(self.drives_high(LCD_SCS));
                assert_eq!(self.get(SPI + 0x508), LCD_SCLK.psel());
                assert_eq!(self.get(SPI + 0x50c), LCD_SI.psel());
                assert_eq!(self.get(SPI + 0x524), 0x0800_0000, "500 kHz");
                assert_eq!(self.get(SPI + 0x554), 0, "mode 0, MSB first");
                let now = self.waited.get();
                if self.drives_high(LCD_DISP) && self.fault != Fault::Dead {
                    let since_rise = (now - self.displayed) % 16_400;
                    assert!(since_rise < 100 && now - self.displayed > 100, "{since_rise}");
                }
                if let Some(last) = self.selected.replace(now) {
                    assert!(now - last >= 15_385 || self.frames.len() == 1, "{}", now - last);
                }
                let end = now + 16 * self.memory.len() as u64;
                let periods = |at: u64| (at - self.displayed) / 16_400;
                assert!(!self.drives_high(LCD_DISP) || periods(now) == periods(end), "COM rose");
                self.waited.set(end);
                self.busy.set(if self.slow { 16 * 64 * self.memory.len() as u32 } else { 0 });
                assert_eq!(self.get(SPI + 0x548) as usize, self.memory.len());
                let sent = self.memory.len() as u32 - u32::from(self.fault == Fault::Short);
                self.put(SPI + 0x54c, sent);
                self.put(SPI + 0x118, ends.into());
                if ends {
                    self.frames.push(self.memory.clone());
                }
            }
            _ if addr == TWIM + 0x008 => self.transfer(),
            _ if (GPIOTE + 0x030..GPIOTE + 0x044).contains(&addr) => {
                self.lit[(addr - GPIOTE - 0x030) as usize / 4] = true;
            }
            _ if (GPIOTE + 0x060..GPIOTE + 0x074).contains(&addr) => {
                self.lit[(addr - GPIOTE - 0x060) as usize / 4] = false;
            }
            _ if [SPI + 0x014, TWIM + 0x014, PDM + 0x004].contains(&addr) => {
                let stopped = addr & !0xfff | 0x104;
                self.put(stopped, stops.into());
            }
            _ if [SOUNDER, CARRIER].contains(&(addr & !0xfff)) => {
                let base = addr & !0xfff;
                if addr == base + 0x008 {
                    assert_eq!(self.get(base + 0x500), 1);
                    let slot = usize::from(base == CARRIER);
                    let steps = self.waves[slot].len() as u32;
                    assert_eq!((self.get(base + 0x510), self.get(base + 0x514)), (1, 0xffff));
                    for (register, value) in
                        [(0, 0x2000_2000 + 32 * slot as u32), (4, 2 * steps), (8, 0), (12, 0)]
                    {
                        assert_eq!(self.get(base + 0x520 + register), value);
                        assert_eq!(self.get(base + 0x540 + register), value, "both sequences");
                    }
                    assert_eq!(self.get(base + 0x200), 0, "nothing stops the wave");
                }
                if addr == base + 0x004 {
                    self.put(base + 0x104, stops.into());
                }
            }
            _ if addr == TIMER + 0x040 => {
                let now = self.get(TIMER + 0x540);
                self.put(TIMER + 0x540, now + 3);
            }
            _ if addr == TIMER + 0x00c => self.put(TIMER + 0x540, 0),
            _ if addr == PDM + 0x500 => {
                assert!(self.drives_high(MIC_EN), "no clock into an unpowered part");
                assert!(value == 0 || self.waited.get() >= 1000);
            }
            _ if addr == PDM => {
                assert_eq!(self.get(PDM + 0x544), MIC_DATA.psel());
                self.put(PDM + 0x100, ends.into());
                self.put(PDM + 0x108, ends.into());
            }
            _ if addr == PDM + 0x108 && self.get(PDM) == 1 && ends => self.put(addr, 1),
            _ if addr == RADIO => {
                assert_eq!(self.get(RADIO + 0x50c), 0, "0 dBm");
                let channel = self.get(RADIO + 0x554);
                assert_eq!(self.get(RADIO + 0x504), 0x2000_3000);
                self.adverts.push(channel);
                self.put(RADIO + 0x110, ends.into());
            }
            _ => {}
        }
    }

    fn transfer(&mut self) {
        // Each byte has nine clocks, as do two addresses.
        let bytes = self.memory.len() as u32 + self.get(TWIM + 0x538) + 2;
        self.busy.set(if self.slow { 90 * 64 * bytes } else { 0 });
        assert_eq!(self.get(TWIM + 0x500), 6);
        assert_eq!(self.get(TWIM + 0x508), SCL_MCU.psel());
        assert_eq!(self.get(TWIM + 0x50c), SDA_MCU.psel());
        assert_eq!(self.get(TWIM + 0x524), 0x0198_0000, "100 kHz");
        assert_eq!(self.get(TWIM + 0x548) as usize, self.memory.len());
        let wanted = self.get(TWIM + 0x538);
        assert_eq!(self.get(TWIM + 0x200), if wanted == 0 { 0x200 } else { 0x1080 });
        self.writes.push((self.get(TWIM + 0x588) as u8, self.memory.clone()));
        match self.fault {
            Fault::Hang => return,
            Fault::Nack | Fault::Stuck => return self.put(TWIM + 0x124, 1),
            _ => {}
        }
        self.reply = (1..=wanted as u8).collect();
        self.put(TWIM + 0x54c, self.memory.len() as u32);
        self.put(TWIM + 0x53c, wanted - u32::from(self.fault == Fault::Short));
        self.put(TWIM + 0x104, 1);
    }

    /// Levels of both outputs of a wave at each tick of one pattern.
    fn levels(&self, base: u32) -> Vec<[bool; 2]> {
        let top = self.get(base + 0x508) as u16;
        let level = |step: u16, tick| (tick < step & 0x7fff) == (step >> 15 == 1);
        self.waves[usize::from(base == CARRIER)]
            .iter()
            .flat_map(|step| (0..top).map(move |tick| step.map(|output| level(output, tick))))
            .collect()
    }

    pub fn wait_us(&mut self, us: u16) {
        self.waited.set(self.waited.get() + u64::from(us));
    }

    pub fn wait_ms(&mut self, ms: u16) {
        self.waited.set(self.waited.get() + 1000 * u64::from(ms));
    }

    pub fn sleep(&mut self) {
        self.sleeps += 1;
        self.ticks.set(8 * self.get(RTC2 + 0x540));
    }

    pub fn stage_lcd(&mut self, bytes: &[u8]) -> u32 {
        self.memory = bytes.to_vec();
        0x2000_0800
    }

    pub fn stage_bus(&mut self, bytes: &[u8]) -> (u32, u32) {
        self.memory = bytes.to_vec();
        (0x2000_1000, 0x2000_1010)
    }

    pub fn finish_bus(&mut self, out: &mut [u8]) {
        assert_eq!(self.get(TWIM + 0x500), 0);
        out.copy_from_slice(&self.reply);
    }

    pub fn stage_wave(&mut self, slot: usize, steps: &[[u16; 2]]) -> u32 {
        self.waves[slot] = steps.to_vec();
        0x2000_2000 + 32 * slot as u32
    }

    pub fn stage_radio(&mut self, packet: &[u8; PACKET]) -> u32 {
        self.memory = packet.to_vec();
        0x2000_3000
    }

    pub fn audio(&mut self) -> [u32; 2] {
        [0x2000_4000, 0x2000_4800]
    }

    pub fn recording(&self) -> &[i16; SAMPLES] {
        self.audio.as_slice().try_into().unwrap()
    }
}

#[test]
fn every_pin_starts_idle() {
    let mut io = Io::default();
    for bank in [0x5000_0504, 0x5000_0804] {
        io.put(bank, u32::MAX);
    }
    restore_pins(&mut io);
    let high_drive = [BUZZ_A, BUZZ_B, IR_EN, MIC_EN];
    for pin in [
        LCD_SCS, LCD_DISP, LCD_SCLK, LCD_SI, MIC_CLK, IR_TX, FLASH, RGB_R, RGB_G, RGB_B, BUZZ_A,
        BUZZ_B, IR_EN, MIC_EN,
    ] {
        assert!(!io.drives_high(pin));
        let expected = if high_drive.contains(&pin) { 0x303 } else { 3 };
        assert_eq!(io.get(config(pin)), expected);
    }
    for pin in [SDA_MCU, SCL_MCU, MIC_DATA, IR_RX, MOTION_INT, AUX1, AUX2, AUX3, AUX4] {
        assert_eq!(io.get(config(pin)), 2);
    }
    for pin in [KEY1, KEY2, KEY3, USB_N, STAT1, STAT2] {
        assert_eq!(io.get(config(pin)), 0xc, "input with pull-up");
    }
    assert_eq!(io.get(config(COM_SENSE)), 0, "input without a pull");
    for pin in [RESET, XL1, XL2] {
        assert!(!io.registers.contains_key(&config(pin)));
    }
}

#[test]
fn lines_reach_the_glass_in_batches_as_com_rises() {
    let mut port = Lcd::configure(Io::default());
    let mut screen = Display::start(&mut port).unwrap();
    screen.pixel(0, 0, Color::Black);
    assert_eq!(screen.flush(), Ok(1));
    assert_eq!(screen.refresh(), Ok(SIDE));
    let io = &port.io;
    assert!(io.drives_high(LCD_DISP) && !io.drives_high(LCD_SCS));
    assert_eq!(io.get(SPI + 0x500), 0);
    assert_eq!(io.frames[0], [0x20, 0]);
    assert_eq!(io.frames[1].len(), 20);
    assert_eq!(io.frames[2..].iter().map(Vec::len).collect::<Vec<_>>(), [470, 470, 470, 470, 434]);
}

#[test]
fn display_faults_release_the_glass_and_repaint() {
    for (fault, error) in [
        (Fault::Short, Error::Transfer),
        (Fault::Hang, Error::Transfer),
        (Fault::Stuck, Error::Stalled),
    ] {
        assert_eq!(Display::start(&mut Lcd::configure(Io::faulty(fault))).err(), Some(error));
        let mut port = Lcd::configure(Io::default());
        Display::start(&mut port).unwrap();
        port.io.fault = fault;
        port.await_com_rise();
        port.select(true);
        assert_eq!(port.write(&[0x20, 0]), Err(error));
        port.io.fault = Fault::None;
        port.await_com_rise();
        let stuck = error == Error::Stalled;
        assert_eq!(port.write(&[0x20, 0]), if stuck { Err(error) } else { Ok(()) });
    }
    assert_eq!(
        Lcd::configure(Io::default()).write(&[0; MAX_WRITE + 1]),
        Err(Error::Invalid)
    );
}

#[test]
fn the_loader_hands_over_a_blank_idle_display() {
    let io = Lcd::configure(Io::default()).scrub().unwrap().io;
    assert_eq!(io.frames, [[0x20, 0]]);
    assert!(!io.drives_high(LCD_DISP) && !io.drives_high(LCD_SCS));
    for register in [0x500, 0x544, 0x548] {
        assert_eq!(io.get(SPI + register), 0);
    }
    assert!(io.waited.get() >= 16_000);
}

#[test]
fn the_ticker_needs_the_crystal_and_a_running_counter() {
    let ticker = Ticker::configure(Io::default()).unwrap();
    assert_eq!(ticker.0.get(RTC2 + 0x508), 255);
    assert!(ticker.on_crystal());
    let mut busy = Io::default();
    busy.put(LFCLK, 0x10000);
    assert_eq!(Ticker::configure(busy).err(), Some(Error::Clock));
    let mut stopped = Io::faulty(Fault::Dead);
    stopped.put(LFCLK, 0x10001);
    assert_eq!(Ticker::configure(stopped).err(), Some(Error::Tick));
}

#[test]
fn a_wake_up_survives_the_wrap_and_refuses_the_past() {
    let mut ticker = Ticker::configure(Io::default()).unwrap();
    ticker.0.ticks.set(8 * 0xff_fff0);
    let start = ticker.now();
    assert!(ticker.arm(start, 100));
    assert_eq!(ticker.0.get(RTC2 + 0x540), (start + 100) & 0xff_ffff);
    assert!(ticker.arm(start, 1), "too near, so a little later");
    assert!(ticker.0.get(RTC2 + 0x540) >= (start + 3) & 0xff_ffff);
    ticker.0.ticks.set(8 * 0x100_0010);
    assert!(!ticker.arm(start, 16));
    ticker.0.ticks.set(0);
    ticker.wait_for_rewrite();
    assert_eq!(ticker.0.sleeps, 1);
    assert!(ticker.now() >= 3600 * 128);
}

#[test]
fn keys_lights_and_charger_use_their_own_levels() {
    for mask in 0..8 {
        let keys: &'static [(u32, u32)] = vec![(0, mask)].leak();
        let controls = Controls::configure(Io { keys, ..Io::default() });
        assert_eq!(controls.pressed(), [0, 1, 2].map(|k| mask & 1 << k != 0));
    }
    let mut controls = Controls::configure(Io::default());
    controls.rgb(true, false, true);
    controls.flashlight(true);
    let on = [RGB_R, RGB_G, RGB_B, FLASH].map(|pin| controls.io.drives_high(pin));
    assert_eq!(on, [true, false, true, true]);
    assert_eq!(controls.charger(), Charger::Unplugged);
    assert!(!crate::usb_power());
    controls.io.ground(USB_N);
    assert_eq!(controls.charger(), Charger::Idle);
    controls.io.ground(STAT2);
    assert_eq!(controls.charger(), Charger::Charging);
    let before = controls.io.waited.get();
    controls.flashlight(true);
    controls.flashlight(false);
    assert!(!controls.io.drives_high(FLASH) && controls.io.waited.get() - before >= 6000);
    controls.signal_fault(Error::Clock);
    assert!(!controls.io.drives_high(RGB_R) && !controls.io.drives_high(RGB_B));
}

#[test]
fn a_reset_during_a_read_leaves_a_usable_bus() {
    for held in [0, 1, 9] {
        let bus = SensorBus::configure(Io { sda_held: held, ..Io::default() });
        assert_eq!(bus.io.sda_held, 0);
        for pin in [SDA_MCU, SCL_MCU] {
            assert!(bus.io.drives_high(pin));
            assert_eq!(bus.io.get(config(pin)), 7 << 8, "open drain, strong low, no pull");
        }
    }
}

#[test]
fn bus_errors_never_publish_data_and_a_stuck_bus_stays_reserved() {
    let mut bus = SensorBus::configure(Io::default());
    let mut data = [0; 3];
    bus.write_read(0x19, &[0x28], &mut data).unwrap();
    assert_eq!(data, [1, 2, 3]);
    bus.write(0x19, &[0x20, 0]).unwrap();
    assert_eq!(bus.io.writes, [(0x19, vec![0x28]), (0x19, vec![0x20, 0])]);
    assert_eq!(bus.write(0x19, &[]), Err(Error::Invalid));
    assert_eq!(bus.write(0x80, &[1]), Err(Error::Invalid));
    assert_eq!(bus.write(0x19, &[0; 17]), Err(Error::Invalid));
    assert_eq!(bus.write_read(0x19, &[1], &mut [0; 17]), Err(Error::Invalid));
    let mut data = [0x55; 2];
    for fault in [Fault::Nack, Fault::Hang, Fault::Short] {
        bus.io.fault = fault;
        assert_eq!(bus.write_read(0x19, &[0x28], &mut data), Err(Error::Transfer));
        bus.io.fault = Fault::None;
        bus.write(0x19, &[0x20, 0]).unwrap();
    }
    bus.io.fault = Fault::Stuck;
    assert_eq!(bus.write_read(0x19, &[0x28], &mut data), Err(Error::Stalled));
    bus.io.fault = Fault::None;
    assert_eq!(bus.write_read(0x19, &[0x28], &mut data), Err(Error::Stalled));
    assert_eq!(data, [0x55; 2]);
}

#[test]
fn the_sounder_legs_oppose_each_other_and_rest_low() {
    let mut sounder = Sounder::configure(Io::default());
    assert_eq!(sounder.io.get(SOUNDER + 0x560), BUZZ_A.psel());
    assert_eq!(sounder.io.get(SOUNDER + 0x568), BUZZ_B.psel());
    sounder.tone(true).unwrap();
    let half = 16_000_000 / w1_bsp::sound::HZ as usize / 2;
    let levels = sounder.io.levels(SOUNDER);
    assert_eq!(levels.len(), 2 * half);
    assert!(levels[..half].iter().all(|&legs| legs == [true, false]));
    assert!(levels[half..].iter().all(|&legs| legs == [false, true]));
    assert_eq!(sounder.io.get(SOUNDER + 0x500), 1);
    sounder.tone(false).unwrap();
    assert_eq!(sounder.io.get(SOUNDER + 0x500), 0);
    sounder.play(&[Tone(40), Rest(30), Tone(40)]).unwrap();
    assert_eq!(sounder.io.waited.get(), 110_000);
    assert_eq!(sounder.io.get(SOUNDER + 0x500), 0);
    sounder.tone(true).unwrap();
    sounder.io.fault = Fault::Stuck;
    sounder.io.put(SOUNDER + 0x104, 0);
    assert_eq!(sounder.tone(false), Err(Error::Stalled));
    assert_eq!(sounder.tone(true), Err(Error::Stalled));
}

#[test]
fn an_infrared_code_returns_through_the_receiver() {
    const CODE: Command = Command { address: 0x20, command: 0xdf };
    let mut ir = Infrared::configure(Io { reflect: true, ..Io::default() });
    assert_eq!(ir.io.get(CARRIER + 0x560), IR_TX.psel());
    assert_eq!(16_000_000 / ir.io.get(CARRIER + 0x508), 38_004);
    ir.receiver(true);
    assert!(ir.io.drives_high(IR_EN) && ir.io.waited.get() >= 10_000);
    assert_eq!(ir.echo(CODE), Ok(Some(CODE)));
    let levels = ir.io.levels(CARRIER);
    assert_eq!(levels.iter().filter(|level| level[0]).count(), 421 / 4);
    assert_eq!(ir.io.get(CARRIER + 0x500), 0);
    ir.io.reflect = false;
    assert_eq!(ir.echo(CODE), Ok(None));
    assert_eq!(ir.receive(10_000), Ok(None));
    ir.send(CODE).unwrap();
    ir.io.ground(IR_RX);
    assert_eq!(ir.receive(10_000), Ok(None), "a stuck receiver ends the wait");
    ir.receiver(false);
    assert!(!ir.io.drives_high(IR_EN));
}

#[test]
fn a_recording_needs_both_blocks_and_a_stop() {
    let audio: Vec<i16> = (0..SAMPLES as i16).collect();
    let mut mic = Microphone::configure(Io { audio: audio.clone(), ..Io::default() });
    assert_eq!(mic.io.get(PDM + 0x540), MIC_CLK.psel());
    assert_eq!(mic.io.get(PDM + 0x508), 3, "mono, sampled on the rising edge");
    assert!(!mic.io.drives_high(MIC_EN));
    mic.start().unwrap();
    assert_eq!(mic.finish().unwrap().as_slice(), audio);
    assert!(!mic.io.drives_high(MIC_EN));
    assert_eq!(mic.io.get(PDM + 0x500), 0);
    mic.io.fault = Fault::Hang;
    assert_eq!(mic.start(), Err(Error::Transfer));
    mic.io.fault = Fault::Stuck;
    assert_eq!(mic.start(), Err(Error::Stalled));
    mic.io.fault = Fault::None;
    assert_eq!(mic.start(), Err(Error::Stalled));
}

#[test]
fn the_beacon_is_one_valid_advertisement_on_three_channels() {
    let mut beacon = Beacon::configure(Io::default()).unwrap();
    beacon.advertise().unwrap();
    assert_eq!(beacon.io.adverts, [37, 38, 39]);
    let packet = &beacon.io.memory;
    assert_eq!(usize::from(packet[1]), packet.len() - 2);
    assert_eq!(packet[7] & 0xc0, 0xc0, "static random address");
    let mut fields = &packet[8..];
    while let Some((&length, rest)) = fields.split_first() {
        fields = &rest[usize::from(length)..];
    }
    beacon.io.fault = Fault::Hang;
    assert_eq!(beacon.advertise(), Err(Error::Transfer));
    assert_eq!(Beacon::configure(Io::faulty(Fault::Dead)).err(), Some(Error::Clock));
}

#[test]
fn trial_watchdog_requires_an_idle_timer_and_valid_clock() {
    use crate::{TrialWatchdog, WatchdogError};
    let mut retained = Io::default();
    retained.put(0x4001_0400, 1);
    assert!(TrialWatchdog::idle(retained).is_none());
    let mut busy = Io::default();
    busy.put(LFCLK, 0x10000);
    let mut stuck = Io::faulty(Fault::Dead);
    stuck.put(LFCLK, 0x10001);
    for (io, expected) in [
        (busy, Err(WatchdogError::Clock)),
        (stuck, Err(WatchdogError::Start)),
        (Io::default(), Ok(())),
    ] {
        assert_eq!(TrialWatchdog::idle(io).unwrap().arm(), expected);
    }
}

#[test]
fn random_bytes_are_fresh_corrected_and_refused_when_suspect() {
    use crate::{RandomBlock, RngError::*};
    let source = |fault, random: Vec<u8>| {
        let mut io = Io { fault, random, ..Io::default() };
        io.put(RNG + 0x100, 1); // A byte left from before.
        io.put(RNG + 0x304, 1);
        io
    };
    let good: Vec<u8> = (0..32).collect();
    let mut io = source(Fault::None, good.clone());
    assert_eq!(RandomBlock::collect(&mut io).unwrap().as_bytes().as_slice(), good);
    assert_eq!(io.get(RNG + 0x504), 1, "bias correction");
    for (fault, random, error, starts) in [
        (Fault::Register(RNG + 0x304), good.clone(), Configuration, 0),
        (Fault::Register(RNG + 0x200), good.clone(), Configuration, 0),
        (Fault::Register(RNG + 0x504), good.clone(), Configuration, 0),
        (Fault::Stale(7), good.clone(), Stale, 7),
        (Fault::None, good[..31].to_vec(), Timeout, 32),
        (Fault::None, vec![0x5a; 32], Constant, 32),
    ] {
        let mut io = source(fault, random);
        assert_eq!(RandomBlock::collect(&mut io).err(), Some(error));
        assert_eq!((io.starts, io.get(RNG + 4)), (starts, 1));
        assert_eq!((io.get(RNG + 0x100), io.get(RNG + 0x200)), (0, 0));
    }
}

/// KEY1, and KEY1 with KEY3.
const ONE: u32 = 1;
const PAIR: u32 = 5;

fn trace(keys: &'static [(u32, u32)]) -> Io {
    Io { keys, rtc1_step: 1, ..Io::default() }
}

#[test]
fn recovery_needs_a_power_up_with_the_first_key_alone() {
    for mask in 0..8 {
        for reason in [0, 1, 2, 4, 8, 1 << 16, 1 << 18] {
            let mut io = trace(vec![(0, mask)].leak());
            io.put(0x4000_0400, reason);
            let latched = crate::RecoveryKeys::latch(io).is_some();
            assert_eq!(latched, mask == ONE && reason == 0, "{mask} {reason:#x}");
        }
    }
}

#[test]
fn a_tap_during_a_brownout_is_not_recovery() {
    for (let_go, entered) in [(100_000, false), (980_000, false), (1_000_000, true)] {
        let io = Io { let_go: Some(let_go), ..trace(&[(0, ONE)]) };
        assert_eq!(crate::RecoveryKeys::latch(io).is_some(), entered, "{let_go}");
    }
}

#[test]
fn activation_needs_release_a_new_hold_and_release_again() {
    // Stable at tick 122. Tick 1147 is the first full second after
    // discounting a fractional tick, and must still sample KEY1 down.
    const CASES: &[(&[(u32, u32)], bool)] = &[
        (&[(0, 1)], false),
        (&[(0, 1), (40, 0)], false),
        (&[(0, 1), (40, 0), (52, 1), (1600, 0)], false),
        (&[(0, 1), (40, 0), (100, 1), (1147, 0)], false),
        (&[(0, 1), (40, 0), (100, 1), (1148, 0)], true),
        (&[(0, 1), (40, 0), (100, 1)], false),
        (&[(0, 1), (40, 0), (100, 2), (5600, 0)], false),
        (&[(0, 1), (40, 0), (100, 5), (5600, 0)], false),
        (&[(0, 1), (40, 0), (100, 1), (1400, 7), (1500, 0)], false),
        (&[(0, 1), (40, 0), (100, 1), (800, 0), (801, 1), (1600, 0)], false),
    ];
    for &(keys, expected) in CASES {
        let latched = crate::RecoveryKeys::latch(trace(keys)).unwrap();
        assert_eq!(latched.wait_for_activation(), Ok(expected), "{keys:?}");
    }
}

#[test]
fn a_wipe_needs_a_new_chord_a_full_hold_and_release() {
    // The hold starts at tick 122 after 22 quiet ticks. At 5242 the RTC
    // could still overestimate by almost one tick. Only 5243 qualifies.
    const CASES: &[(&[(u32, u32)], Option<u32>)] = &[
        (&[(0, 1), (40, 0), (100, 5), (5243, 0)], None),
        (&[(0, 1), (40, 0), (100, 5), (5244, 0)], Some(5000)),
        (&[(0, 1), (40, 0), (80, 1), (400, 5), (5700, 0)], Some(5000)),
        (&[(0, 1), (40, 0), (80, 4), (400, 5), (5700, 0)], Some(5000)),
        (&[(0, 1), (40, 0), (80, 4), (620, 5), (5900, 0)], None),
        (&[(0, 1), (40, 5), (5500, 0)], None),
        (&[(0, 1), (40, 0), (52, 5), (5500, 0)], None),
        (&[(0, 1), (40, 0), (100, 5), (600, 1), (601, 5), (6000, 0)], None),
        (&[(0, 1), (40, 0), (100, 5), (600, 7), (601, 5), (6000, 0)], None),
        (&[(0, 1), (40, 0), (100, 2), (150, 5), (6000, 0)], None),
        (&[(0, 1), (40, 0), (100, 1), (6000, 0)], None),
        (&[(0, 1), (40, 0), (100, 5), (5500, 4)], None),
        (&[(0, 1), (40, 0), (100, 5)], None),
        (&[(0, 1)], None),
    ];
    for &(keys, expected) in CASES {
        let mut io = trace(keys);
        let held = crate::RecoveryKeys::measure(&mut io, Gesture::Wipe);
        assert_eq!(held, Ok(expected), "{keys:?}");
        assert_eq!(io.get(RTC1 + 4), 1);
    }
}

#[test]
fn a_gesture_needs_an_exact_clock() {
    const HELD: &[(u32, u32)] = &[(0, ONE)];
    const CHORD: &[(u32, u32)] = &[(0, ONE), (40, 0), (100, PAIR), (5700, 0)];
    for (keys, gesture) in [(HELD, Gesture::Activate), (CHORD, Gesture::Wipe)] {
        let mut io = trace(keys);
        io.put(LFCLK, 0x10000); // The RC source.
        assert_eq!(crate::RecoveryKeys::measure(&mut io, gesture), Err(Error::Clock));
    }
    for (first, step) in [(0, 0), (0, 5), (0xff_ff00, 1)] {
        let mut io = trace(HELD);
        io.rtc1.set(first);
        io.rtc1_step = step;
        assert_eq!(crate::RecoveryKeys::measure(&mut io, Gesture::Wipe), Err(Error::Tick));
        assert_eq!(io.get(RTC1 + 4), 1);
    }
}

#[test]
fn a_stopped_com_delays_the_image_but_does_not_lose_it() {
    let mut port = Lcd::configure(Io::faulty(Fault::Dead));
    let mut screen = Display::start(&mut port).unwrap();
    assert_eq!(screen.refresh(), Ok(SIDE));
    assert!((200_000..300_000).contains(&port.io.waited.get()));
    assert_eq!(port.io.frames.len(), 6);
}

#[test]
fn a_failing_supply_switches_every_load_and_the_display_off_in_hardware() {
    let mut controls = Controls::configure(Io::default());
    crate::adapter::shed_loads_on_power_fail(&mut controls.io);
    let mut port = Lcd::configure(core::mem::take(&mut controls.io));
    Display::start(&mut port).unwrap();
    assert!(port.io.drives_high(LCD_DISP));
    controls.io = port.io;
    controls.flashlight(true);
    controls.rgb(true, true, true);
    let mut sounder = Sounder::configure(core::mem::take(&mut controls.io));
    sounder.tone(true).unwrap();
    let mut infrared = Infrared::configure(sounder.io);
    infrared.carrier(true).unwrap();
    controls.io = infrared.io;
    let io = &mut controls.io;
    assert_eq!(io.get(0x4000_0510), 0x19, "comparator on at 2.5 V");
    // Act out each enabled channel as the comparator fires.
    let enabled = io.get(0x4001_f504);
    for channel in (0..20).filter(|n| enabled & 1 << n != 0) {
        assert_eq!(io.get(0x4001_f510 + 8 * channel), 0x4000_0108);
        let task = io.get(0x4001_f514 + 8 * channel);
        io.write(task, 1);
    }
    assert!([FLASH, RGB_R, RGB_G, RGB_B, LCD_DISP].iter().all(|&pin| !io.drives_high(pin)));
    // A stopped wave ends with its current PWM period. Its pins then take
    // their GPIO latches.
    for (base, pins) in [(SOUNDER, vec![BUZZ_A, BUZZ_B]), (CARRIER, vec![IR_TX])] {
        assert_eq!(io.get(base + 0x004), 1);
        assert!(io.get(base + 0x508) <= 50 * 16, "within 50 µs");
        assert!(pins.iter().all(|&pin| !io.drives_high(pin)), "low");
    }
    controls.flashlight(true);
    assert!(!controls.io.drives_high(FLASH), "no retry until it is switched off and on");
    let recovered = crate::adapter::supply_recovered;
    assert!(!recovered(&mut controls.io));
    controls.io.put(0x4000_0108, 1);
    assert!(recovered(&mut controls.io) && !recovered(&mut controls.io));
    let mut port = Lcd::configure(controls.io);
    port.display(true);
    assert!(port.io.drives_high(LCD_DISP));
}

#[test]
fn the_longest_transfers_end_before_their_timeouts() {
    let mut port = Lcd::configure(Io { slow: true, ..Io::default() });
    let mut screen = Display::start(&mut port).unwrap();
    assert_eq!(screen.refresh(), Ok(SIDE));
    let mut bus = SensorBus::configure(Io { slow: true, ..Io::default() });
    let longest = [0; crate::twim::CAPACITY];
    assert_eq!(bus.write_read(0x19, &longest, &mut longest.clone()), Ok(()));
}
