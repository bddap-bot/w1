use std::{collections::BTreeSet, env, fmt::Write, fs, path::PathBuf};

fn main() {
    const PINOUT: &str = "../../hardware/pins.csv";
    println!("cargo:rerun-if-changed={PINOUT}");
    let csv = fs::read_to_string(PINOUT).expect("read the W1 pin map");
    let mut lines = csv.lines();
    assert_eq!(lines.next(), Some("pad,pin,net,mode"));
    let mut physical = BTreeSet::new();
    let mut pins = String::new();
    let mut pads = 0;
    for (i, row) in lines.enumerate() {
        pads += 1;
        let mut fields = row.split(',');
        let pad = fields.next().unwrap().parse::<u8>().unwrap();
        let pin = fields.next().unwrap();
        let net = fields.next().unwrap();
        let mode = fields.next().unwrap();
        assert_eq!(i + 1, usize::from(pad));
        assert!(fields.next().is_none());
        if net == "-" || !pin.starts_with('P') {
            continue;
        }
        let (port, index) = pin[1..].split_once('.').unwrap();
        let port = port.parse::<u8>().unwrap();
        let index = index.parse::<u8>().unwrap();
        assert!((port == 0 && index < 32) || (port == 1 && index < 16));
        assert!(physical.insert((port, index)), "duplicate {pin}");
        for field in [net, mode] {
            assert!(field
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b == b'_'));
        }
        writeln!(pins, "/// {pin}, module pad {pad} ({mode}).\npub const {net}: Pin = Pin {{ pad: {pad}, port: {port}, index: {index} }};").unwrap();
    }
    assert_eq!(pads, 68, "the BMD-340 has 68 pads");
    let dir = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    fs::write(dir.join("pins.rs"), pins).unwrap();
}
