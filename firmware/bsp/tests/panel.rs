use w1_bsp::{
    battery::{Battery, Charger},
    display::{
        Color::{Black, White},
        Display, Panel, MAX_WRITE, SIDE,
    },
    face, font,
};

/// COM periods that the oscillator may have, in microseconds.
const PERIODS: [usize; 3] = [15_400, 16_400, 18_500];

/// Checks the limits of LD-26X06A table 6-3, and that COM never rises within
/// a select.
#[derive(Debug)]
struct Probe {
    period: usize,
    enabled_at: usize,
    selected: bool,
    enabled: bool,
    transactions: Vec<Vec<u8>>,
    micros: usize,
    last_edge: usize,
    selects: Vec<usize>,
    last_data: usize,
    fail_on: Option<usize>,
    /// When SCS last fell on an unfinished select.
    cut: Option<usize>,
    /// The select during which U18 stops the panel.
    stopped: Option<usize>,
    /// U18 stops the panel whenever line 128 is sent.
    failing: bool,
}

impl Default for Probe {
    fn default() -> Self {
        Self {
            period: PERIODS[1],
            enabled_at: 0,
            selected: false,
            enabled: false,
            transactions: Vec::new(),
            micros: 0,
            last_edge: 0,
            selects: Vec::new(),
            last_data: 0,
            fail_on: None,
            cut: None,
            stopped: None,
            failing: false,
        }
    }
}

impl Probe {
    /// Rises of COM since DISP went high.
    fn rises(&self) -> usize {
        (self.micros - self.enabled_at) / self.period
    }
}

impl Panel for Probe {
    type Error = &'static str;

    fn select(&mut self, high: bool) {
        assert_ne!(self.selected, high);
        if high {
            if let Some(last) = self.selects.last().filter(|_| self.enabled) {
                // The clear before DISP rose is the exception, a short select.
                let early = self.micros - last < 1_000_000 / 65;
                assert!(!early || self.selects.len() == 1, "more than 65 selects a second");
            }
            assert!(self.cut.take().is_none_or(|cut| self.micros - cut >= 12_000));
            self.selects.push(self.micros);
            self.transactions.push(Vec::new());
        } else {
            assert!(self.micros - self.last_data >= 2);
            let start = self.selects.last().unwrap() - self.enabled_at;
            assert!(!self.enabled || self.rises() == start / self.period, "COM rose");
        }
        self.last_edge = self.micros;
        self.selected = high;
    }

    fn display(&mut self, on: bool) {
        assert!(!self.selected && self.enabled != on);
        assert_eq!(self.transactions.last().unwrap(), &[0x20, 0]);
        assert!(self.micros - self.last_edge >= 1000);
        self.enabled = on;
        self.enabled_at = self.micros;
        self.last_edge = self.micros;
    }

    fn await_com_rise(&mut self) -> bool {
        if self.enabled {
            self.micros = self.enabled_at + (self.rises() + 1) * self.period + 20;
        }
        self.stopped.take_if(|at| *at <= self.selects.len()).is_none()
    }

    fn com(&mut self) -> bool {
        // Its shortest high half, which ends before a full select does.
        let high = (self.micros - self.enabled_at) % self.period < self.period * 44 / 100;
        self.stopped.is_none_or(|at| at > self.selects.len()) && high
    }

    fn delay_us(&mut self, micros: u16) {
        self.micros += usize::from(micros);
    }

    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        assert!(self.selected && bytes.len() <= MAX_WRITE);
        assert!(self.micros - self.last_edge >= 6);
        self.micros += bytes.len() * 16;
        self.last_data = self.micros;
        if self.fail_on == Some(self.transactions.len()) {
            self.cut = Some(self.micros);
            return Err("cable");
        }
        self.transactions.last_mut().unwrap().extend(bytes);
        if self.failing && bytes.len() > 19 && bytes[bytes.len() - 19] == 1 {
            self.stopped = Some(self.selects.len());
        }
        Ok(())
    }
}

/// Gate line and pixel bytes of each line in some image transfers.
fn lines(transactions: &[Vec<u8>]) -> Vec<(usize, Vec<u8>)> {
    let mut lines = Vec::new();
    for bytes in transactions {
        let (first, rest) = bytes.split_first().unwrap();
        let slots = rest.chunks_exact(18);
        assert_eq!((*first, slots.remainder()), (0x80, &[0][..]));
        for slot in slots {
            assert_eq!(slot[17], 0);
            lines.push((slot[0].reverse_bits() as usize, slot[1..17].to_vec()));
        }
    }
    lines
}

#[test]
fn no_traffic_for_static_or_clipped_pixels() {
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    for (x, y) in [(-1, 0), (0, 128), (128, 0), (0, -1), (i16::MIN, i16::MAX)] {
        d.pixel(x, y, Black);
        assert_eq!(d.get(x, y), None);
    }
    d.fill(White);
    assert_eq!(d.flush(), Ok(0));
    assert_eq!(bus.transactions.len(), 1);
}

#[test]
fn corners_and_nonconsecutive_columns_match_the_wire_format() {
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    d.pixel(0, 0, Black);
    d.pixel(0, 127, Black);
    d.pixel(127, 1, Black);
    assert_eq!(d.flush(), Ok(2));
    d.pixel(127, 1, Black);
    assert_eq!(d.flush(), Ok(0));
    d.pixel(127, 1, White);
    assert_eq!(d.flush(), Ok(1));
    let line = |address, first, last| {
        let mut line = vec![address, first];
        line.extend([0xff; 14]);
        line.extend([last, 0]);
        line
    };
    let select = |lines: &[Vec<u8>]| [&[0x80], lines.concat().as_slice(), &[0]].concat();
    let expected = [
        select(&[line(0x80, 0x7f, 0xfe), line(1, 0xff, 0xfd)]),
        select(&[line(1, 0xff, 0xff)]),
    ];
    assert_eq!(bus.transactions[1..], expected);
}

#[test]
fn a_full_frame_maps_every_pixel_ten_times_a_second() {
    for period in PERIODS {
        let mut bus = Probe { period, ..Probe::default() };
        let mut d = Display::start(&mut bus).unwrap();
        for _ in 0..11 {
            assert_eq!(d.refresh(), Ok(SIDE));
        }
        assert_eq!(bus.selects.len(), 1 + 11 * 5);
        let frames = bus.selects[1 + 10 * 5] - bus.selects[1];
        assert!(frames <= 1_000_000, "{frames} µs for ten frames");
    }
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    let black = |x: i16, y: i16| (x + y * 5) % 13 < 3;
    face::pattern(&mut d, black);
    assert_eq!(d.flush(), Ok(SIDE));
    let sent = &bus.transactions[1..];
    for (n, (line, data)) in lines(sent).into_iter().enumerate() {
        assert_eq!(line, n + 1);
        for i in 0..128 {
            let dark = data[i / 8] & (0x80 >> (i % 8)) == 0;
            assert_eq!(dark, black(n as i16, 127 - i as i16));
        }
    }
}

#[test]
fn an_interrupted_clear_never_enables_the_panel() {
    let mut bus = Probe {
        fail_on: Some(1),
        ..Probe::default()
    };
    assert!(matches!(Display::start(&mut bus), Err("cable")));
    assert!(!bus.selected && !bus.enabled);
}

#[test]
fn power_off_clears_first_and_lowers_disp_even_after_an_error() {
    for fail_on in [None, Some(3)] {
        let mut bus = Probe {
            fail_on,
            ..Probe::default()
        };
        let mut d = Display::start(&mut bus).unwrap();
        d.pixel(4, 4, Black);
        d.flush().unwrap();
        if fail_on.is_some() {
            // The model insists on a clear, which the fault cuts short.
            let off = std::panic::catch_unwind(core::panic::AssertUnwindSafe(|| d.power_off()));
            assert!(off.is_err());
            continue;
        }
        assert_eq!(d.power_off(), Ok(()));
        assert_eq!(bus.transactions[2], [0x20, 0]);
        assert!(!bus.enabled && bus.micros - bus.last_edge >= 1000);
    }
}

#[test]
fn an_interrupted_transfer_releases_select_and_repaints() {
    for fault in [2, 3, 6] {
        let mut bus = Probe {
            fail_on: Some(fault),
            ..Probe::default()
        };
        let mut d = Display::start(&mut bus).unwrap();
        d.fill(Black);
        assert_eq!(d.flush(), Err("cable"));
        assert_eq!(d.flush(), Ok(SIDE));
        assert_eq!(d.flush(), Ok(0));
        assert_eq!(d.get(3, 19), Some(Black));
        assert_eq!(bus.transactions.len(), fault + 5);
        let sent = lines(&bus.transactions[fault..]);
        assert_eq!(sent.len(), SIDE);
        assert!(sent.iter().all(|line| line.1 == [0; 16]));
        assert!(!bus.selected);
    }
}

#[test]
fn a_stop_during_any_select_repaints_within_the_same_flush() {
    for stopped in 2..=6 {
        let mut bus = Probe { stopped: Some(stopped), ..Probe::default() };
        let mut d = Display::start(&mut bus).unwrap();
        d.fill(Black);
        assert_eq!(d.flush(), Ok(SIDE));
        assert_eq!(d.flush(), Ok(0));
        let sent = lines(&bus.transactions[stopped..]);
        assert_eq!(sent.len(), SIDE);
        assert!(sent.iter().all(|line| line.1 == [0; 16]));
    }
}

#[test]
fn a_stop_in_every_last_select_does_not_hold_up_the_app() {
    let mut bus = Probe { failing: true, ..Probe::default() };
    let mut d = Display::start(&mut bus).unwrap();
    d.pixel(127, 0, Black);
    assert_eq!(d.flush(), Ok(1));
    assert!(bus.selects.len() < 40);
}

#[test]
fn the_charge_line_shows_percent_charging_and_a_silent_gauge() {
    let read = |battery, charger| {
        let mut bus = Probe::default();
        let mut d = Display::start(&mut bus).unwrap();
        face::draw_charge(&mut d, Some(Battery { millivolts: 4200, percent: 100 }), Charger::Charging);
        face::draw_charge(&mut d, battery, charger);
        let cell = |left: i16| -> [u8; 7] {
            core::array::from_fn(|row| {
                (0..5).fold(0, |bits, col| {
                    bits << 1 | u8::from(d.get(left + 2 * col, 98 + 2 * row as i16) == Some(Black))
                })
            })
        };
        [40, 52, 64, 76, 88].map(cell)
    };
    let battery = |percent| Some(Battery { millivolts: 3700, percent });
    for (battery, charger, expected) in [
        (battery(7), Charger::Unplugged, "  7% "),
        (battery(0), Charger::Fault, "  0% "),
        (battery(60), Charger::Charging, " 60%+"),
        (battery(100), Charger::Idle, "100% "),
        (None, Charger::Unplugged, " --% "),
    ] {
        let cells: Vec<_> = expected.chars().map(font::rows).collect();
        assert_eq!(read(battery, charger).to_vec(), cells, "{expected}");
    }
}

#[test]
fn face_refresh_only_sends_affected_lines() {
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    face::draw(&mut d, 10, 8, 31);
    assert!(d.flush().unwrap() > 100);
    face::draw(&mut d, 10, 8, 31);
    assert_eq!(d.flush(), Ok(0));
    face::draw(&mut d, 10, 8, 32);
    assert!((1..=11).contains(&d.flush().unwrap()));
    face::draw(&mut d, 23, 59, 59);
    face::draw(&mut d, 0, 0, 0);
    let mut bus2 = Probe::default();
    let mut reference = Display::start(&mut bus2).unwrap();
    face::draw(&mut reference, 0, 0, 0);
    for y in 0..128 {
        for x in 0..128 {
            assert_eq!(reference.get(x, y), d.get(x, y));
        }
    }
}

#[test]
fn enrollment_qr_matches_independent_v4_l_byte_mode_vector() {
    // Python qrcode with the public 00..1f fixture, optimization off, mask 2.
    let rows: [u64; 33] = [
        0x1fca9027f,
        0x10517bb41,
        0x175208e5d,
        0x17417ab5d,
        0x175e8545d,
        0x104258541,
        0x1fd55557f,
        0x128d000,
        0xab56f7df,
        0x1cea90303,
        0x4b11bbcf,
        0x14b64ce81,
        0x13017aafc,
        0x1cfe85414,
        0x48358762,
        0x4120d085,
        0xb0d77674,
        0x14fa8008b,
        0xcb71dad8,
        0xcd208836,
        0x3017a9d3,
        0x1cfe85593,
        0x71248479,
        0x1c920d291,
        0xbfd77245,
        0x1d1a80300,
        0xd5f3df7f,
        0x5164ce41,
        0xbf17b95d,
        0x5168515d,
        0x8f25915d,
        0x4ab94d41,
        0xaf47f77f,
    ];
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    d.fill(Black);
    w1_bsp::qr::draw(&mut d, &core::array::from_fn(|i| i as u8));
    for y in 0..128 {
        for x in 0..128 {
            let inside = (14..113).contains(&x) && (14..113).contains(&y);
            let dark = inside && rows[(y - 14) / 3] & (1 << ((x - 14) / 3)) != 0;
            assert_eq!(
                d.get(x as i16, y as i16),
                Some(if dark { Black } else { White })
            );
        }
    }
}

#[test]
fn physical_scan_retry_changes_only_the_mask_and_cycles() {
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    let seed = core::array::from_fn(|i| i as u8);
    let mut seen = Vec::new();
    for attempt in 0..=8 {
        w1_bsp::qr::draw_alternate(&mut d, &seed, attempt);
        let modules: Vec<_> = (0..33)
            .flat_map(|y| (0..33).map(move |x| (x, y)))
            .map(|(x, y)| d.get(15 + 3 * x, 15 + 3 * y))
            .collect();
        if attempt == 8 {
            assert_eq!(modules, seen[0]);
        } else {
            assert!(!seen.contains(&modules));
            seen.push(modules);
        }
    }
}
