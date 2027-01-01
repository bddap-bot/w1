//! The board itself. It has no link yet, so it serves no requests.
use w1_bsp::battery::{self, Charger, CUTOFF_MV};
use w1_nrf::{off_until_usb, wait_ms, Controls, SensorBus};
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
    // SAFETY: the loader sets the pins first, and uses the keys, the lights
    // and the sensor bus nowhere else while this runs.
    let (controls, mut bus) = unsafe { (Controls::claim(), SensorBus::claim()) };
    for _ in 0..8 {
        if controls.charger() != Charger::Unplugged
            || battery::read(&mut bus).is_ok_and(|pack| pack.millivolts >= CUTOFF_MV)
        {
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
