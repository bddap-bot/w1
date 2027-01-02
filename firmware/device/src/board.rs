//! Supply admission and the receiver for the board.
use w1_bsp::battery::{self, CUTOFF_MV};
use w1_nrf::{off_until_usb, usb_power, wait_ms, SensorBus};
use w1_recovery::{Error, Flash};

/// Progress has no reader here.
pub fn status(_: usize, _: u32) {}

/// The flash driver checks the processor itself.
pub fn permitted() -> bool {
    true
}

/// Return once the supply can finish a flash operation: USB power, or a pack
/// above the cutoff. Without either for two seconds, turn off until USB power
/// arrives. Every flash operation already survives a power cut.
pub fn write_power() -> bool {
    // SAFETY: the loader sets the pins first and uses the sensor bus nowhere
    // else.
    let mut bus = unsafe { SensorBus::claim() };
    for _ in 0..8 {
        if usb_power() || battery::read(&mut bus).is_ok_and(|pack| pack.millivolts >= CUTOFF_MV) {
            return true;
        }
        wait_ms(250);
    }
    off_until_usb()
}

/// No request can arrive.
pub fn command() -> u32 {
    0
}

/// Continue to the app.
pub fn serve<F: Flash>(_: &mut F, _: u32) -> Result<bool, Error> {
    Ok(false)
}

use w1_nrf::{
    ble::{Peripheral, Service},
    RandomBlock, Ticker,
};
use w1_recovery::gatt::{challenge, Gate, Receiver};

struct Upload<'a, 'b, F> {
    rx: Receiver<'a, F>,
    ticker: &'b Ticker,
    start: u32,
    now: u64,
    finished: Option<u64>,
}

impl<F: Flash> Upload<'_, '_, F> {
    fn millis(&self) -> u64 {
        self.now + u64::from(self.ticker.now().wrapping_sub(self.start) & 0xffffff) * 1000 / 128
    }
}

impl<F: Flash> Service for Upload<'_, '_, F> {
    fn uuid(&self) -> [u8; 16] {
        0xe78304a067244f1a8c3d257e6ac05694u128.to_le_bytes()
    }
    fn read(&self, second: bool) -> [u8; 16] {
        if second {
            self.rx.status()
        } else {
            self.rx.challenge()
        }
    }
    fn write(&mut self, value: &[u8]) -> bool {
        if self.finished.is_some() {
            return false;
        }
        let ok = self.rx.write(value, self.millis(), write_power()).is_ok();
        if !ok || self.rx.status()[12] == 1 {
            self.finished = Some(self.millis());
        }
        ok
    }
    fn expired(&self) -> bool {
        let now = self.millis();
        self.finished
            .map_or_else(|| self.rx.expired(now), |start| now >= start + 5000)
    }
}

/// Reset only after giving the central time to read the staging receipt.
fn reset() -> ! {
    unsafe {
        core::arch::asm!("dsb");
        core::ptr::write_volatile(0xe000_ed0c as *mut u32, 0x05fa_0004);
        core::arch::asm!("dsb");
    }
    crate::stop()
}

/// Serve uploads until reset.
///
/// # Safety
/// Enter once from the loader with exclusive radio, TIMER0, PPI channel 6,
/// RNG and crystal control. No interrupts or other flash users.
pub unsafe fn listen(flash: &mut impl Flash, mut ticker: Ticker) -> Result<(), Error> {
    // SAFETY: called only by the loader, no other radio, TIMER0 or PPI user.
    let mut radio = unsafe { Peripheral::claim() }.map_err(|_| Error::Flash)?;
    let mut gate = Gate::default();
    let mut now = 0;
    loop {
        // SAFETY: enrollment stopped the RNG, radio DMA is idle and PPI
        // routes only RADIO.END to TIMER0. No entropy is used in advertising.
        let random = unsafe { RandomBlock::generate() }.map_err(|_| Error::Seed)?;
        let nonce = challenge(random.as_bytes());
        drop(random);
        let mut jitter = u32::from_le_bytes(nonce[..4].try_into().unwrap());
        let mut rx = gate.open(flash, nonce, now).map_err(|_| Error::Format)?;
        // Gate time counts connections and cooldowns only. Freeze it during
        // discovery, so even after hours the peer gets the full idle window.
        loop {
            ticker.wait_ticks(13 + (jitter >> 31));
            jitter = jitter.wrapping_mul(1664525).wrapping_add(1013904223);
            if !write_power() {
                return Err(Error::Flash);
            }
            let mut upload = Upload {
                rx,
                ticker: &ticker,
                start: ticker.now(),
                now,
                finished: None,
            };
            let connected = radio.advertise(&mut upload).map_err(|_| Error::Flash)?;
            if upload.rx.status()[12] == 1 {
                reset();
            }
            if connected {
                let end = upload.millis();
                now = end.max(now + 10_000);
                ticker.wait_ticks(((now - end) * 128).div_ceil(1000) as u32);
                break;
            }
            rx = upload.rx;
        }
    }
}
