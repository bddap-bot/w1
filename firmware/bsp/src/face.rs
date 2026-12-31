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

const CHECK: [u8; 7] = [0, 1, 1, 2, 18, 20, 8];
const CROSS: [u8; 7] = [17, 17, 10, 4, 10, 17, 17];

/// Draw a stationary U7 prompt with an hourglass while the board settles.
pub fn draw_motion_wait<P: Panel>(screen: &mut Display<P>) {
    motion_header(screen);
    glyph(screen, 49, 47, 6, [31, 17, 10, 4, 10, 17, 31]);
}

fn motion_header<P: Panel>(screen: &mut Display<P>) {
    screen.fill(Color::White);
    glyph(screen, 53, 9, 2, [17, 17, 17, 17, 17, 17, 14]); // U7
    glyph(screen, 65, 9, 2, DIGITS[7]);
}

/// Show U7 changes in mean output to one decimal place, in 10-bit
/// counts. Dashes indicate an acquisition or shutdown error.
pub fn draw_motion_test<P: Panel>(screen: &mut Display<P>, test: Option<crate::motion::SelfTest>) {
    motion_header(screen);
    let passes = test.map(|t| t.within_reference()).unwrap_or([false; 3]);
    let axes = [
        [17, 17, 10, 4, 10, 17, 17],
        [17, 17, 10, 4, 4, 4, 4],
        [31, 1, 2, 4, 8, 16, 31],
    ];
    for (i, axis) in axes.into_iter().enumerate() {
        let y = 38 + i as i16 * 32;
        glyph(screen, 10, y, 2, axis);
        let tenths = test.map(|t| u32::from(t.delta_fifths[i]) * 2);
        for (x, divisor) in [(32, 10000), (44, 1000), (56, 100), (68, 10), (84, 1)] {
            let rows = match tenths {
                None => [0, 0, 0, 31, 0, 0, 0],
                Some(v) if v < divisor && divisor > 10 => [0; 7],
                Some(v) => DIGITS[(v / divisor % 10) as usize],
            };
            glyph(screen, x, y, 2, rows);
        }
        if test.is_some() {
            for x in 80..82 {
                for dy in 12..14 {
                    screen.pixel(x, y + dy, Color::Black);
                }
            }
        }
        glyph(screen, 106, y, 2, if passes[i] { CHECK } else { CROSS });
    }
}

/// Draw the switched-bank diagnostic in physical reference order. Each
/// row shows a part reference, the observed hexadecimal ID (or dashes)
/// and a check mark only for an exact match. See [crate::sensors::read_ids].
pub fn draw_sensor_ids<P: Panel>(screen: &mut Display<P>, ids: [Option<u8>; 3]) {
    const HEX: [[u8; 7]; 6] = [
        [14, 17, 17, 31, 17, 17, 17],
        [30, 17, 17, 30, 17, 17, 30],
        [14, 17, 16, 16, 16, 17, 14],
        [30, 17, 17, 17, 17, 17, 30],
        [31, 16, 16, 30, 16, 16, 31],
        [31, 16, 16, 30, 16, 16, 16],
    ];
    screen.fill(Color::White);
    glyph(screen, 47, 9, 2, [31, 4, 4, 4, 4, 4, 31]); // I2C
    glyph(screen, 59, 9, 2, DIGITS[2]);
    glyph(screen, 71, 9, 2, HEX[2]);
    for x in 7..39 {
        screen.pixel(x, 16, Color::Black);
        screen.pixel(127 - x, 16, Color::Black);
    }
    for (i, id) in ids.into_iter().enumerate() {
        let y = 38 + i as i16 * 32;
        glyph(screen, 9, y, 2, [17, 17, 17, 17, 17, 17, 14]); // U
        glyph(screen, 21, y, 2, DIGITS[1]);
        glyph(screen, 33, y, 2, DIGITS[i]);
        for (x, shift) in [(59, 4u8), (71, 0)] {
            let rows = match id.map(|v| usize::from((v >> shift) & 15)) {
                Some(n @ 0..=9) => DIGITS[n],
                Some(n) => HEX[n - 10],
                None => [0, 0, 0, 31, 0, 0, 0],
            };
            glyph(screen, x, y, 2, rows);
        }
        let ok = id == Some(crate::sensors::EXPECTED_IDS[i]);
        glyph(screen, 102, y, 2, if ok { CHECK } else { CROSS });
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
