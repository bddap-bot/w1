use w1_bsp::{
    display::{
        Color::{Black, White},
        Display, Panel,
    },
    face,
};

#[derive(Debug, Default)]
struct Probe {
    selected: bool,
    enabled: bool,
    transactions: Vec<Vec<u8>>,
    micros: usize,
    last_edge: usize,
    last_data: usize,
    fail_on: Option<usize>,
    fail_release: Option<usize>,
    writes: usize,
}

impl Panel for Probe {
    type Error = &'static str;

    fn select(&mut self, high: bool) -> Result<(), Self::Error> {
        assert_ne!(self.selected, high);
        if high {
            assert!(self.micros - self.last_edge >= 6);
            self.transactions.push(Vec::new());
        } else {
            assert!(self.micros - self.last_data >= 2);
            // Ideal 500 kHz wire time plus the requested SCS setup and hold.
            // Keep even a full repaint below one 64 Hz EXTCOMIN half-period
            // per transaction. This model has no CPU or DMA latency.
            let high = self.micros - self.last_edge;
            assert!(high * 128 < 1_000_000);
            if self.enabled {
                assert!(high >= 154);
            }
        }
        self.last_edge = self.micros;
        self.selected = high;
        if !high && self.fail_release == Some(self.writes) {
            return Err("release");
        }
        Ok(())
    }

    fn delay_us(&mut self, micros: u16) {
        self.micros += usize::from(micros);
    }

    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        assert!(self.selected);
        assert!(self.micros - self.last_edge >= 6);
        assert_eq!(self.enabled, self.transactions.len() > 1);
        self.writes += 1;
        self.micros += bytes.len() * 16;
        self.last_data = self.micros;
        if self.fail_on == Some(self.writes) {
            return Err("cable");
        }
        self.transactions.last_mut().unwrap().extend(bytes);
        Ok(())
    }

    fn enable(&mut self, hz: u16) -> Result<(), Self::Error> {
        assert!(!self.selected && !self.enabled);
        assert_eq!(hz, 64);
        assert_eq!(self.transactions, [[0x20, 0]]);
        assert!(self.micros - self.last_edge >= 30);
        self.enabled = true;
        Ok(())
    }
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
    assert_eq!(bus.transactions.len(), 4);
    let mut frame = vec![0x80, 0x80, 0x7f];
    frame.extend([0xff; 14]);
    frame.extend([0xfe, 0, 0]);
    assert_eq!(bus.transactions[1], frame);
    let mut one = vec![0x80, 1];
    one.extend([0xff; 15]);
    one.extend([0xfd, 0, 0]);
    assert_eq!(bus.transactions[2], one);
    one[17] = 0xff;
    assert_eq!(bus.transactions[3], one);
}

#[test]
fn all_pixels_map_to_their_expected_positions() {
    let mut bus = Probe::default();
    let mut d = Display::start(&mut bus).unwrap();
    let black = |x: i16, y: i16| (x + y * 5) % 13 < 3;
    for y in 0..128 {
        for x in 0..128 {
            if black(x, y) {
                d.pixel(x, y, Black);
            }
        }
    }
    assert_eq!(d.flush(), Ok(128));
    assert_eq!(bus.transactions.len(), 129);
    for (line, data) in bus.transactions[1..].iter().enumerate() {
        assert_eq!(data.len(), 20);
        assert_eq!(data[0], 0x80);
        assert_eq!(data[1].reverse_bits() as usize, line + 1);
        assert_eq!(&data[18..], &[0, 0]);
        for i in 0..128 {
            let dark = data[2 + i / 8] & (0x80 >> (i % 8)) == 0;
            assert_eq!(dark, black(line as i16, 127 - i as i16));
        }
    }
}

#[test]
fn interrupted_clear_never_enables_the_panel() {
    let mut bus = Probe {
        fail_on: Some(1),
        ..Probe::default()
    };
    assert!(matches!(Display::start(&mut bus), Err("cable")));
    assert!(!bus.selected && !bus.enabled);
}

#[test]
fn release_errors_abort_startup_and_invalidate_the_entire_frame() {
    let mut bus = Probe {
        fail_release: Some(1),
        ..Probe::default()
    };
    assert!(matches!(Display::start(&mut bus), Err("release")));
    assert!(!bus.selected && !bus.enabled);

    for fail_on in [None, Some(2)] {
        let mut bus = Probe {
            fail_on,
            fail_release: Some(2),
            ..Probe::default()
        };
        let mut d = Display::start(&mut bus).unwrap();
        d.pixel(2, 0, Black);
        d.pixel(9, 0, Black);
        let error = if fail_on.is_some() { "cable" } else { "release" };
        assert_eq!(d.flush(), Err(error));
        assert_eq!(d.flush(), Ok(128));
        assert_eq!(d.flush(), Ok(0));
        assert_eq!(bus.writes, 130);
        assert!(!bus.selected);
    }
}

#[test]
fn interrupted_transfer_releases_select_and_repaints() {
    for fault in [2, 3, 65, 129] {
        let mut bus = Probe {
            fail_on: Some(fault),
            ..Probe::default()
        };
        let mut d = Display::start(&mut bus).unwrap();
        d.fill(Black);
        assert_eq!(d.flush(), Err("cable"));
        assert_eq!(d.flush(), Ok(128));
        assert_eq!(d.flush(), Ok(0));
        assert_eq!(d.get(3, 19), Some(Black));
        assert_eq!(bus.transactions.len(), fault + 128);
        for (n, packet) in bus.transactions[fault..].iter().enumerate() {
            assert_eq!(packet.len(), 20);
            assert_eq!(packet[1].reverse_bits() as usize, n + 1);
            assert_eq!(&packet[2..], &[0; 18]);
        }
        assert!(!bus.selected);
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
