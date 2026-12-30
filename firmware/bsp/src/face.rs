//! Reference 24-hour watch face, shared between the host preview and firmware.

use crate::display::{Color, Display, Panel};

const DIGITS: [[u8; 7]; 10] = [
    [14, 17, 17, 17, 17, 17, 14],
    [4, 12, 4, 4, 4, 4, 14],
    [14, 17, 1, 2, 4, 8, 31],
    [30, 1, 1, 14, 1, 1, 30],
    [2, 6, 10, 18, 31, 2, 2],
    [31, 16, 16, 30, 1, 1, 30],
    [14, 16, 16, 30, 17, 17, 14],
    [31, 1, 2, 4, 8, 8, 8],
    [14, 17, 17, 14, 17, 17, 14],
    [14, 17, 17, 15, 1, 1, 14],
];

fn glyph<P: Panel>(screen: &mut Display<P>, left: i16, top: i16, scale: i16, rows: [u8; 7]) {
    for (row, bits) in rows.into_iter().enumerate() {
        for col in 0..5 {
            let color = if bits & (16 >> col) != 0 {
                Color::Black
            } else {
                Color::White
            };
            for dx in 0..scale {
                for dy in 0..scale {
                    screen.pixel(
                        left + col * scale + dx,
                        top + row as i16 * scale + dy,
                        color,
                    );
                }
            }
        }
    }
}

/// Draw a four-digit millivolt reading in the diagnostic strip at y=117.
/// Show dashes when the measurement is missing or outside four digits.
pub fn draw_voltage<P: Panel>(screen: &mut Display<P>, millivolts: Option<u16>) {
    let mv = millivolts.filter(|v| *v <= 9999);
    for (i, divisor) in [1000, 100, 10, 1].into_iter().enumerate() {
        let rows = mv
            .map(|v| DIGITS[usize::from(v / divisor % 10)])
            .unwrap_or([0, 0, 0, 31, 0, 0, 0]);
        glyph(screen, 45 + 6 * i as i16, 117, 1, rows);
    }
    glyph(screen, 72, 117, 1, [0, 0, 26, 21, 21, 21, 21]); // m
    glyph(screen, 78, 117, 1, [17, 17, 17, 17, 17, 10, 4]); // V
}

/// Draw HH:MM, a seconds counter and minute track on a white background.
/// Call once per tick and follow with [`Display::flush`]. Repeated draws
/// update the previous face in place. Each input wraps in its own range.
pub fn draw<P: Panel>(screen: &mut Display<P>, hours: u8, minutes: u8, seconds: u8) {
    let s = seconds % 60;
    let digit = |n: u8| DIGITS[n as usize];
    draw_minutes(screen, hours, minutes);
    glyph(screen, 52, 89, 2, digit(s / 10));
    glyph(screen, 66, 89, 2, digit(s % 10));
    for x in 5..45 {
        screen.pixel(x, 96, Color::Black);
        screen.pixel(127 - x, 96, Color::Black);
    }
    for tick in 0..60 {
        let x = 4 + tick * 2;
        let length = if tick % 5 == 0 { 5 } else { 2 };
        for dy in 0..length {
            screen.pixel(x, 120 - dy, Color::Black);
        }
        for y in 111..114 {
            screen.pixel(
                x,
                y,
                if tick < i16::from(s) {
                    Color::Black
                } else {
                    Color::White
                },
            );
        }
    }
}

/// Draw only the upper HH:MM face. Start on white when switching from
/// [draw], then call this at each minute change and flush the display.
pub fn draw_minutes<P: Panel>(screen: &mut Display<P>, hours: u8, minutes: u8) {
    let (h, m) = (hours % 24, minutes % 60);
    let digit = |n: u8| DIGITS[n as usize];
    glyph(screen, 52, 10, 2, [17, 17, 17, 17, 21, 21, 10]);
    glyph(screen, 64, 10, 2, digit(1));
    for (x, n) in [(5, h / 10), (34, h % 10), (69, m / 10), (98, m % 10)] {
        glyph(screen, x, 40, 5, digit(n));
    }
    for x in 62..66 {
        for y in 48..52 {
            screen.pixel(x, y, Color::Black);
            screen.pixel(x, y + 15, Color::Black);
        }
    }
    for x in 5..45 {
        screen.pixel(x, 17, Color::Black);
        screen.pixel(127 - x, 17, Color::Black);
    }
}
