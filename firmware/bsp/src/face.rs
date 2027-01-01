//! Screens shared by the firmware, the host preview and the virtual watch.

use crate::{
    battery::{Battery, Charger},
    display::{Color, Display, Panel, SIDE},
    font::{glyph, number, text, FAIL, PASS},
    sensors::PARTS,
};

fn digit(n: u8) -> char {
    char::from(b'0' + n % 10)
}

fn rule<P: Panel>(screen: &mut Display<P>, y: i16) {
    for x in 5..45 {
        screen.pixel(x, y, Color::Black);
        screen.pixel(127 - x, y, Color::Black);
    }
}

/// Draw HH:MM under a header. Start on white when switching pages.
/// Each input wraps in its own range.
pub fn draw_minutes<P: Panel>(screen: &mut Display<P>, hours: u8, minutes: u8) {
    let (h, m) = (hours % 24, minutes % 60);
    text(screen, 52, 10, 2, "W1");
    for (x, n) in [(5, h / 10), (34, h % 10), (69, m / 10), (98, m % 10)] {
        glyph(screen, x, 40, 5, digit(n));
    }
    for x in 62..66 {
        for y in 48..52 {
            screen.pixel(x, y, Color::Black);
            screen.pixel(x, y + 15, Color::Black);
        }
    }
    rule(screen, 17);
}

/// Draw HH:MM, a seconds counter and a minute track. Repeated draws update
/// the previous face in place.
pub fn draw<P: Panel>(screen: &mut Display<P>, hours: u8, minutes: u8, seconds: u8) {
    let s = seconds % 60;
    draw_minutes(screen, hours, minutes);
    glyph(screen, 52, 89, 2, digit(s / 10));
    glyph(screen, 66, 89, 2, digit(s));
    rule(screen, 96);
    for tick in 0..60 {
        let x = 4 + tick * 2;
        let length = if tick % 5 == 0 { 5 } else { 2 };
        for dy in 0..length {
            screen.pixel(x, 120 - dy, Color::Black);
        }
        let color = if tick < i16::from(s) { Color::Black } else { Color::White };
        for y in 111..114 {
            screen.pixel(x, y, color);
        }
    }
}

/// Draw the charge below the minutes, with a plus while charging. Dashes
/// mean the gauge gave no reading.
pub fn draw_charge<P: Panel>(screen: &mut Display<P>, battery: Option<Battery>, charger: Charger) {
    match battery {
        Some(b) => number(screen, 40, 98, 2, 3, u32::from(b.percent)),
        None => text(screen, 40, 98, 2, " --"),
    }
    glyph(screen, 76, 98, 2, '%');
    glyph(screen, 88, 98, 2, if charger == Charger::Charging { '+' } else { ' ' });
}

/// Fill the glass from a predicate on upright pixel coordinates.
pub fn pattern<P: Panel>(screen: &mut Display<P>, black: impl Fn(i16, i16) -> bool) {
    for x in 0..SIDE as i16 {
        for y in 0..SIDE as i16 {
            let color = if black(x, y) { Color::Black } else { Color::White };
            screen.pixel(x, y, color);
        }
    }
}

/// Top of a row on the sensor page.
pub const fn sensor_row(index: usize) -> i16 {
    28 + 20 * index as i16
}

/// List each part on the sensor bus, its observed hexadecimal ID (or dashes)
/// and a check mark only for the expected one. See [`crate::sensors::read_ids`].
pub fn draw_sensor_ids<P: Panel>(screen: &mut Display<P>, ids: [Option<u8>; PARTS.len()]) {
    screen.fill(Color::White);
    text(screen, 22, 5, 2, "SENSORS");
    for (i, (part, id)) in PARTS.iter().zip(ids).enumerate() {
        let y = sensor_row(i);
        text(screen, 4, y, 2, part.name);
        for (x, shift) in [(90, 4u8), (102, 0)] {
            let c = id.and_then(|v| char::from_digit(u32::from(v >> shift) & 15, 16));
            glyph(screen, x, y, 2, c.map_or('-', |c| c.to_ascii_uppercase()));
        }
        let ok = id.is_some_and(|id| part.matches(id));
        glyph(screen, 116, y, 2, if ok { PASS } else { FAIL });
    }
}
