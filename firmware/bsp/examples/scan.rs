//! Host helper for tests/scan.py. Synthetic test fixtures only.
use std::io::{self, Read, Write};
use w1_bsp::{
    display::{Color, Display, SIDE},
    qr,
};

mod common;

fn main() -> io::Result<()> {
    let mut panel = common::Bench::default();
    let mut screen = Display::start(&mut panel).unwrap();
    let mut bytes = [0; SIDE * SIDE];
    let mut input = io::stdin().lock();
    let mut output = io::stdout().lock();
    let mut seed = [0; 32];
    for _ in 0..256 {
        input.read_exact(&mut seed)?;
        for retry in 0..2 {
            qr::draw_alternate(&mut screen, &seed, retry);
            for (index, gray) in bytes.iter_mut().enumerate() {
                let point = screen.get((index % SIDE) as i16, (index / SIDE) as i16);
                *gray = if point == Some(Color::Black) { 0 } else { 255 };
            }
            output.write_all(&bytes)?;
        }
    }
    Ok(())
}
