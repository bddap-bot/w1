//! Enrollment display for the fixed `w1d:` plus 64 lowercase hex digit payload.
//!
//! The QR is a secret. Use only inside physical enrollment. The trusted loader
//! must clear the panel, framebuffer, stack and other working RAM before app
//! handoff. Never log the payload or let arbitrary firmware read a live code.

use crate::display::{Color, Display, Panel};

const N: usize = 33;
type Matrix = [u64; N];

fn multiply(mut a: u8, mut b: u8) -> u8 {
    let mut result = 0;
    for _ in 0..8 {
        if b & 1 != 0 {
            result ^= a;
        }
        b >>= 1;
        a = (a << 1) ^ if a >= 128 { 0x1d } else { 0 };
    }
    result
}

fn codewords(seed: &[u8; 32]) -> [u8; 100] {
    const HEX: &[u8] = b"0123456789abcdef";
    let payload = b"w1d:".iter().copied().chain(
        seed.iter()
            .flat_map(|&v| [HEX[(v >> 4) as usize], HEX[(v & 15) as usize]]),
    );
    // Version 4-L byte mode. The 12-bit header puts each byte across two words.
    let mut words = [0u8; 100];
    words[0] = 0x40 | (68 >> 4);
    words[1] = (68u8 & 15) << 4;
    for (i, b) in payload.enumerate() {
        words[i + 1] |= b >> 4;
        words[i + 2] = b << 4;
    }
    for pair in words[70..80].chunks_exact_mut(2) {
        pair.copy_from_slice(&[0xec, 0x11]);
    }

    // Single Reed-Solomon block over GF(256), 80 data and 20 parity words.
    let mut generator = [0u8; 21];
    generator[0] = 1;
    let mut root = 1;
    for degree in 1..=20 {
        for i in (1..=degree).rev() {
            generator[i] ^= multiply(generator[i - 1], root);
        }
        root = multiply(root, 2);
    }
    let (data, parity) = words.split_at_mut(80);
    for &byte in data.iter() {
        let factor = byte ^ parity[0];
        parity.copy_within(1.., 0);
        parity[19] = 0;
        for (c, &g) in parity.iter_mut().zip(&generator[1..]) {
            *c ^= multiply(factor, g);
        }
    }
    words
}

fn invert(x: usize, y: usize, mask: usize) -> bool {
    let product = x * y;
    match mask {
        0 => (x + y) % 2 == 0,
        1 => y % 2 == 0,
        2 => x % 3 == 0,
        3 => (x + y) % 3 == 0,
        4 => (x / 3 + y / 2) % 2 == 0,
        5 => product % 2 + product % 3 == 0,
        6 => (product % 2 + product % 3) % 2 == 0,
        _ => ((x + y) % 2 + product % 3) % 2 == 0,
    }
}

fn symbol(words: &[u8; 100], mask: usize) -> Matrix {
    let mut cells = [0u64; N];
    let mut fixed = [0u64; N];
    let mut place = |x: usize, y: usize, dark: bool| {
        fixed[y] |= 1 << x;
        cells[y] |= (dark as u64) << x;
    };
    for (cx, cy) in [(3, 3), (29, 3), (3, 29)] {
        for y in 0..N {
            for x in 0..N {
                let radius = x.abs_diff(cx).max(y.abs_diff(cy));
                if radius <= 4 {
                    place(x, y, radius <= 1 || radius == 3);
                }
            }
        }
    }
    for y in 24usize..=28 {
        for x in 24usize..=28 {
            place(x, y, x.abs_diff(26).max(y.abs_diff(26)) != 1);
        }
    }
    for n in 8..=24 {
        place(n, 6, n % 2 == 0);
        place(6, n, n % 2 == 0);
    }
    // Format words include the L correction level and the chosen mask.
    let format = [
        0x77c4, 0x72f3, 0x7daa, 0x789d, 0x662f, 0x6318, 0x6c41, 0x6976,
    ][mask];
    let bit = |i: usize| format & (1 << i) != 0;
    for (i, y) in [0, 1, 2, 3, 4, 5, 7, 8].into_iter().enumerate() {
        place(8, y, bit(i));
        place(32 - i, 8, bit(i));
    }
    for (i, x) in [7, 5, 4, 3, 2, 1, 0].into_iter().enumerate() {
        place(x, 8, bit(i + 8));
        place(8, 26 + i, bit(i + 8));
    }
    place(8, 25, true);

    let mut pos = 0;
    for column in 0..16 {
        let right = 32 - 2 * column - usize::from(column >= 13);
        for row in 0..N {
            let y = if column % 2 == 0 { 32 - row } else { row };
            for x in [right, right - 1] {
                if fixed[y] & (1 << x) == 0 {
                    let dark = pos < 800 && words[pos / 8] & (0x80 >> (pos % 8)) != 0;
                    cells[y] |= ((dark ^ invert(x, y, mask)) as u64) << x;
                    pos += 1;
                }
            }
        }
    }
    debug_assert_eq!(pos, 807);
    cells
}

fn penalty(cells: &Matrix) -> usize {
    let dark = |x: usize, y: usize| (cells[y] >> x) & 1;
    let mut score = 0;
    for row in 0..N {
        for vertical in [false, true] {
            let (mut run, mut window) = (0, 0u64);
            for col in 0..N {
                let pixel = if vertical {
                    dark(row, col)
                } else {
                    dark(col, row)
                };
                run = if pixel == window & 1 { run + 1 } else { 1 };
                score += match run {
                    5 => 3,
                    6.. => 1,
                    _ => 0,
                };
                window = (window << 1 | pixel) & 0x7ff;
                if col >= 10 && matches!(window, 0b00001011101 | 0b10111010000) {
                    score += 40;
                }
            }
        }
        if row > 0 {
            for x in 1..N {
                let sum = dark(x, row) + dark(x - 1, row) + dark(x, row - 1) + dark(x - 1, row - 1);
                if sum == 0 || sum == 4 {
                    score += 3;
                }
            }
        }
    }
    let count: usize = cells.iter().map(|v| v.count_ones() as usize).sum();
    score + (20 * count).abs_diff(10 * N * N) / (N * N) * 10
}

/// Replace the canvas with a version 4-L QR, scaled to three pixels per
/// module and surrounded by at least 14 white pixels. Call [`Display::flush`]
/// to show it. Use only public test seeds in previews and emulators.
pub fn draw<P: Panel>(screen: &mut Display<P>, seed: &[u8; 32]) {
    draw_alternate(screen, seed, 0);
}

/// Redraw the same credential after a physical scan retry. Use 0 for the
/// preferred mask, 1 for the next-lowest penalty, and so on modulo eight.
/// Changing the mask never changes ownership or generates a new seed.
pub fn draw_alternate<P: Panel>(screen: &mut Display<P>, seed: &[u8; 32], attempt: u8) {
    let words = codewords(seed);
    let mut scores: [(usize, usize); 8] =
        core::array::from_fn(|mask| (penalty(&symbol(&words, mask)), mask));
    scores.sort_unstable();
    let best = symbol(&words, scores[usize::from(attempt) % 8].1);
    screen.fill(Color::White);
    for (y, row) in best.iter().enumerate() {
        for x in 0..N {
            if row & (1 << x) != 0 {
                for j in 0..3 {
                    for i in 0..3 {
                        screen.pixel(14 + 3 * x as i16 + i, 14 + 3 * y as i16 + j, Color::Black);
                    }
                }
            }
        }
    }
}
