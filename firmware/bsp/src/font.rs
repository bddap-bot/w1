//! Fixed 5 × 7 text. Each row holds five pixels, the leftmost in bit 4.

use crate::display::{Color, Display, Panel};

/// A check mark, for a test that passed.
pub const PASS: char = '\u{2713}';
/// A cross, for a test that failed.
pub const FAIL: char = '\u{2717}';
/// Horizontal distance between characters at scale 1.
pub const ADVANCE: i16 = 6;

#[rustfmt::skip]
const GLYPHS: [(char, [u8; 7]); 47] = [
    (' ', [0, 0, 0, 0, 0, 0, 0]),
    ('0', [14, 17, 17, 17, 17, 17, 14]),
    ('1', [4, 12, 4, 4, 4, 4, 14]),
    ('2', [14, 17, 1, 2, 4, 8, 31]),
    ('3', [30, 1, 1, 14, 1, 1, 30]),
    ('4', [2, 6, 10, 18, 31, 2, 2]),
    ('5', [31, 16, 16, 30, 1, 1, 30]),
    ('6', [14, 16, 16, 30, 17, 17, 14]),
    ('7', [31, 1, 2, 4, 8, 8, 8]),
    ('8', [14, 17, 17, 14, 17, 17, 14]),
    ('9', [14, 17, 17, 15, 1, 1, 14]),
    ('A', [14, 17, 17, 31, 17, 17, 17]),
    ('B', [30, 17, 17, 30, 17, 17, 30]),
    ('C', [14, 17, 16, 16, 16, 17, 14]),
    ('D', [30, 17, 17, 17, 17, 17, 30]),
    ('E', [31, 16, 16, 30, 16, 16, 31]),
    ('F', [31, 16, 16, 30, 16, 16, 16]),
    ('G', [14, 17, 16, 23, 17, 17, 15]),
    ('H', [17, 17, 17, 31, 17, 17, 17]),
    ('I', [31, 4, 4, 4, 4, 4, 31]),
    ('J', [7, 2, 2, 2, 2, 18, 12]),
    ('K', [17, 18, 20, 24, 20, 18, 17]),
    ('L', [16, 16, 16, 16, 16, 16, 31]),
    ('M', [17, 27, 21, 21, 17, 17, 17]),
    ('N', [17, 25, 21, 19, 17, 17, 17]),
    ('O', [14, 17, 17, 17, 17, 17, 14]),
    ('P', [30, 17, 17, 30, 16, 16, 16]),
    ('Q', [14, 17, 17, 17, 21, 18, 13]),
    ('R', [30, 17, 17, 30, 20, 18, 17]),
    ('S', [15, 16, 16, 14, 1, 1, 30]),
    ('T', [31, 4, 4, 4, 4, 4, 4]),
    ('U', [17, 17, 17, 17, 17, 17, 14]),
    ('V', [17, 17, 17, 17, 17, 10, 4]),
    ('W', [17, 17, 17, 17, 21, 21, 10]),
    ('X', [17, 17, 10, 4, 10, 17, 17]),
    ('Y', [17, 17, 10, 4, 4, 4, 4]),
    ('Z', [31, 1, 2, 4, 8, 16, 31]),
    ('-', [0, 0, 0, 31, 0, 0, 0]),
    ('+', [0, 4, 4, 31, 4, 4, 0]),
    ('%', [25, 25, 2, 4, 8, 19, 19]),
    ('=', [0, 0, 31, 0, 31, 0, 0]),
    ('.', [0, 0, 0, 0, 0, 12, 12]),
    (',', [0, 0, 0, 0, 12, 4, 8]),
    ('/', [1, 1, 2, 4, 8, 16, 16]),
    ('?', [14, 17, 1, 2, 4, 0, 4]),
    (PASS, [0, 1, 1, 2, 18, 20, 8]),
    (FAIL, [17, 10, 10, 4, 10, 10, 17]),
];

/// Rows of a character. Anything outside the font shows as a question mark.
pub fn rows(c: char) -> [u8; 7] {
    let find = |c| GLYPHS.iter().find(|g| g.0 == c).map(|g| g.1);
    find(c).or_else(|| find('?')).unwrap_or([0; 7])
}

/// Draw one character, filling its background, with its top left at a pixel.
pub fn glyph<P: Panel>(screen: &mut Display<P>, left: i16, top: i16, scale: i16, c: char) {
    for (row, bits) in rows(c).into_iter().enumerate() {
        for x in 0..5 * scale {
            let black = bits & (16 >> (x / scale)) != 0;
            for dy in 0..scale {
                let color = if black { Color::Black } else { Color::White };
                screen.pixel(left + x, top + row as i16 * scale + dy, color);
            }
        }
    }
}

/// Draw one line of text, clipped at the edge of the glass.
pub fn text<P: Panel>(screen: &mut Display<P>, left: i16, top: i16, scale: i16, line: &str) {
    for (i, c) in line.chars().enumerate() {
        glyph(screen, left + i as i16 * ADVANCE * scale, top, scale, c);
    }
}

/// Draw an unsigned number right-aligned in `width` characters.
pub fn number<P: Panel>(screen: &mut Display<P>, left: i16, top: i16, scale: i16, width: i16, value: u32) {
    let mut rest = value;
    for i in (0..width).rev() {
        let digit = (rest % 10) as u8 + b'0';
        let blank = rest == 0 && i != width - 1;
        let c = if blank { ' ' } else { char::from(digit) };
        glyph(screen, left + i * ADVANCE * scale, top, scale, c);
        rest /= 10;
    }
}
