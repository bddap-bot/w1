//! Supply admission and the receiver for the board.
use core::sync::atomic::{AtomicU32, Ordering};
use w1_bsp::battery::{self, CUTOFF_MV};
use w1_nrf::{off_until_usb, usb_power, wait_ms, SensorBus};
use w1_recovery::{Error, Flash};

/// Progress has no reader here.
pub fn status(_: usize, _: u32) {}

/// The flash driver checks the processor itself.
pub fn permitted() -> bool {
    true
}

// During a single acknowledged write the NVMC driver checks admission
// three times per word. Reuse a battery reading only within the same
// 1/128 s tick (the gauge updates at most every 250 ms). Always recheck
// after an erase, on a new frame and on loss of USB.
const OFF: u32 = 0;
const SAMPLE: u32 = u32::MAX;
static BATTERY_TICK: AtomicU32 = AtomicU32::new(OFF);

#[inline(never)]
fn tick() -> u32 {
    // SAFETY: read-only RTC2 counter while the radio service owns its ticker.
    unsafe { core::ptr::read_volatile(0x4002_4504 as *const u32) + 1 }
}

/// Return once the supply can finish a flash operation: USB power, or a pack
/// above the cutoff. Without either for two seconds, turn off until USB power
/// arrives. Every flash operation already survives a power cut.
pub fn write_power() -> bool {
    if usb_power() {
        return true;
    }
    let cached = BATTERY_TICK.load(Ordering::Relaxed);
    if cached != OFF && cached == tick() {
        return true;
    }
    // SAFETY: the loader sets the pins first and uses the sensor bus nowhere
    // else.
    let mut bus = unsafe { SensorBus::claim() };
    for _ in 0..8 {
        if usb_power() {
            return true;
        }
        if battery::read(&mut bus).is_ok_and(|pack| pack.millivolts >= CUTOFF_MV) {
            if cached != OFF {
                BATTERY_TICK.store(tick(), Ordering::Relaxed);
            }
            return true;
        }
        wait_ms(250);
    }
    off_until_usb()
}

/// An app can request the same signed service as physical recovery.
pub fn command() -> u32 {
    u32::from(w1_nrf::upload_requested())
}

/// Serve an app request or continue to the app.
///
/// # Safety
/// Same exclusive startup resources as [listen], plus unclaimed RTC2.
pub unsafe fn serve<F: Flash>(flash: &mut F, command: u32) -> Result<bool, Error> {
    if command == 1 && w1_recovery::next_slot(flash).is_ok() {
        // SAFETY: before handoff, same resources as physical recovery.
        unsafe {
            listen(flash, Ticker::claim().map_err(|_| Error::Flash)?, true)?;
        }
        return Ok(true);
    }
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
    clock: &'b mut w1_nrf::retained::UploadClock,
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
        BATTERY_TICK.store(SAMPLE, Ordering::Relaxed);
        let unset = self.rx.time().is_none();
        let ok = self.rx.write(value, self.millis(), write_power()).is_ok();
        BATTERY_TICK.store(OFF, Ordering::Relaxed);
        self.clock
            .sample(self.ticker, if unset { self.rx.time() } else { None });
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

/// Serve uploads until reset.
///
/// # Safety
/// Enter once from the loader with exclusive radio, TIMER0, PPI channel 6,
/// RNG, crystal control and the image.x reservation for retained words. No interrupts or other flash users.
pub unsafe fn listen(
    flash: &mut impl Flash,
    mut ticker: Ticker,
    temporary: bool,
) -> Result<(), Error> {
    // SAFETY: called only by the loader, no other radio, TIMER0 or PPI user.
    let mut radio = unsafe { Peripheral::claim() }.map_err(|_| Error::Flash)?;
    let entered = ticker.now();
    ticker.wait_ticks(13);
    if !write_power() {
        return Err(Error::Flash);
    }
    let mut gate = Gate::default();
    // SAFETY: exclusive loader startup with the reserved clock words.
    let mut clock = unsafe { w1_nrf::retained::UploadClock::start() };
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
            clock.sample(&ticker, None);
            if temporary && ticker.now().wrapping_sub(entered) & 0xffffff >= 120 * 128 {
                w1_nrf::restart();
            }
            jitter = jitter.wrapping_mul(1664525).wrapping_add(1013904223);
            if !write_power() {
                return Err(Error::Flash);
            }
            let mut upload = Upload {
                rx,
                ticker: &ticker,
                clock: &mut clock,
                start: ticker.now(),
                now,
                finished: None,
            };
            let connected = radio.advertise(&mut upload).map_err(|_| Error::Flash)?;
            upload.clock.sample(&ticker, None);
            if upload.rx.status()[12] == 1 || upload.rx.time().is_some() {
                w1_nrf::restart();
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
