//! A virtual D2 with the actual installer, journal, signature check and display
//! code. It signs a fixed test payload. No user images or keys enter this lab.
use std::{cell::RefCell, convert::Infallible};
use w1_bsp::{
    display::{Color, Display, Panel},
    face, qr,
};
use w1_recovery::{
    boot, confirm, enroll, next_slot, request_wipe, sign_header, transport::Session, version_floor,
    Action, Boot, Confirmation, Error, SimFlash,
};

struct Watch {
    flash: SimFlash,
    running: Option<Boot>,
    seed: [u8; 32],
    previous: [u8; 32],
    pixels: [u8; 128 * 128],
}

struct Screen;
impl Panel for Screen {
    type Error = Infallible;
    fn select(&mut self, _: bool) {}
    fn delay_us(&mut self, _: u16) {}
    fn write(&mut self, _: &[u8]) -> Result<(), Self::Error> {
        Ok(())
    }
    fn enable(&mut self, _: u16) -> Result<(), Self::Error> {
        Ok(())
    }
}

impl Watch {
    fn new() -> Self {
        let seed = std::array::from_fn(|n| n as u8);
        let mut flash = SimFlash::default();
        enroll(&mut flash, &seed).unwrap();
        Self {
            flash,
            running: None,
            seed,
            previous: [0xa5; 32],
            pixels: [0; 128 * 128],
        }
    }

    fn reset(&mut self, held: bool) -> Result<(), Error> {
        self.running = match boot(&mut self.flash, held)? {
            Action::Boot(app) => Some(app),
            _ => None,
        };
        Ok(())
    }

    fn transfer(&mut self, fault: u32) -> Result<u32, Error> {
        let slot = next_slot(&self.flash)?;
        let rev = version_floor(&self.flash)? + 1;
        let mut app = [0u8; 2048];
        app[..4].copy_from_slice(&0x20040000u32.to_le_bytes());
        app[4..8].copy_from_slice(&(slot.vectors() + 9).to_le_bytes());
        app[8..10].copy_from_slice(&[0xfe, 0xe7]);
        let key = if fault == 3 {
            &self.previous
        } else {
            &self.seed
        };
        let header = sign_header(key, slot, rev, &app)?;
        if fault == 2 {
            app[137] ^= 1;
        }
        let mut transfer = Session::new(&mut self.flash);
        let mut image = header.to_vec();
        image.extend(app);
        for (index, bytes) in image.chunks(20).enumerate() {
            transfer.write(bytes)?;
            if fault == 1 && index == 63 {
                transfer.abort();
                self.reset(false)?;
                return Ok(1);
            }
        }
        transfer.finish()?;
        self.reset(false)?;
        Ok(0)
    }

    fn act(&mut self, cmd: u32) -> Result<u32, Error> {
        match cmd {
            0..=3 => return self.transfer(cmd),
            4 => {
                let trial = self.running.ok_or(Error::NoTrial)?;
                confirm(&mut self.flash, trial.slot, trial.version)?;
                self.reset(false)?;
            }
            5 => self.reset(false)?,
            6 => self.reset(true)?,
            7 => {
                if self.running.is_some() {
                    return Err(Error::Pending);
                }
                request_wipe(
                    &mut self.flash,
                    Confirmation::from_hold(true, 5000).unwrap(),
                )?;
                self.previous = self.seed;
                let mut n = u32::from_le_bytes(self.seed[..4].try_into().unwrap());
                n = n.wrapping_add(1);
                self.seed[..4].copy_from_slice(&n.to_le_bytes());
                enroll(&mut self.flash, &self.seed)?;
                self.reset(false)?;
            }
            _ => return Err(Error::Format),
        }
        Ok(0)
    }
}

thread_local! { static WATCH: RefCell<Watch> = RefCell::new(Watch::new()); }

#[no_mangle]
pub extern "C" fn act(cmd: u32) -> u32 {
    WATCH.with(|cell| match cell.borrow_mut().act(cmd) {
        Ok(code) => code,
        Err(Error::Digest) => 2,
        Err(Error::Signature) => 3,
        Err(_) => 255,
    })
}

#[no_mangle]
pub extern "C" fn state() -> u32 {
    WATCH.with(|cell| {
        let w = cell.borrow();
        match w.running {
            Some(app) => {
                if app.trial {
                    1
                } else {
                    2
                }
            }
            None => 0,
        }
    })
}

#[no_mangle]
pub extern "C" fn version() -> u32 {
    WATCH.with(|cell| cell.borrow().running.map_or(0, |a| a.version))
}

#[no_mangle]
pub extern "C" fn floor() -> u32 {
    WATCH.with(|cell| version_floor(&cell.borrow().flash).unwrap())
}

#[no_mangle]
pub extern "C" fn bank() -> u32 {
    WATCH.with(|cell| {
        let w = cell.borrow();
        let slot = w
            .running
            .map(|a| a.slot)
            .unwrap_or_else(|| next_slot(&w.flash).unwrap());
        (slot == w1_recovery::Slot::B) as u32
    })
}

#[no_mangle]
pub extern "C" fn frame(seconds: u32) -> *const u8 {
    WATCH.with(|cell| {
        let mut w = cell.borrow_mut();
        let mut panel = Screen;
        let mut screen = Display::start(&mut panel).unwrap();
        if w.running.is_some() {
            face::draw(
                &mut screen,
                ((seconds / 3600) % 24) as u8,
                ((seconds / 60) % 60) as u8,
                (seconds % 60) as u8,
            );
        } else if version_floor(&w.flash).unwrap() == 0 {
            qr::draw(&mut screen, &w.seed);
        } else {
            // Recovery must never redisplay an enrolled owner's credential.
            for x in 27..101 {
                for y in 23..105 {
                    let body = y >= 54 && !((61..67).contains(&x) && (72..89).contains(&y));
                    let shackle = (43..85).contains(&x) && (y < 30 || !(50..78).contains(&x));
                    if body || shackle {
                        screen.pixel(x, y, Color::Black);
                    }
                }
            }
        }
        screen.flush().unwrap();
        for (i, px) in w.pixels.iter_mut().enumerate() {
            *px = u8::from(screen.get((i % 128) as i16, (i / 128) as i16) == Some(Color::Black));
        }
        w.pixels.as_ptr()
    })
}
