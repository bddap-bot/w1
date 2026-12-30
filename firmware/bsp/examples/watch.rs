//! Run `cargo run -p w1-bsp --example watch > face.pbm` on the host.
use std::convert::Infallible;
use w1_bsp::{
    buttons::{Buttons, Key},
    display::{Color, Display, SIDE},
    face,
};

mod common;
use common::Bench;

fn main() -> Result<(), Infallible> {
    let mut keys = Buttons::default();
    let mut light = false;
    for (ms, down) in [
        (0, true),
        (20, true),
        (80, false),
        (100, false),
        (240, true),
        (260, true),
    ] {
        if keys
            .sample(ms, [down, false, false])
            .double_pressed(Key::One)
        {
            light = !light;
        }
    }
    let mut bench = Bench::default();
    let mut screen = Display::start(&mut bench)?;
    if std::env::args().nth(1).as_deref() == Some("qr") {
        let fixture = core::array::from_fn(|i| i as u8);
        w1_bsp::qr::draw(&mut screen, &fixture);
        screen.flush()?;
    } else {
        for second in [31, 32] {
            face::draw(&mut screen, 10, 8, second);
            let sent = screen.flush()?;
            eprintln!("10:08:{second} · {sent} lines updated");
        }
    }
    println!("P1\n{SIDE} {SIDE}");
    for y in 0..SIDE as i16 {
        for x in 0..SIDE as i16 {
            print!("{} ", u8::from(screen.get(x, y) == Some(Color::Black)));
            if x % 32 == 31 {
                println!();
            }
        }
    }
    eprintln!(
        "{} simulated SPI bytes · flashlight on = {light}",
        bench.bytes
    );
    Ok(())
}
