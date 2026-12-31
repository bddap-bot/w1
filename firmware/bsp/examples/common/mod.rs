use std::convert::Infallible;
use w1_bsp::display::Panel;

#[derive(Default)]
pub struct Bench {
    pub bytes: usize,
}

impl Panel for Bench {
    type Error = Infallible;
    fn select(&mut self, _high: bool) -> Result<(), Self::Error> {
        Ok(())
    }
    fn delay_us(&mut self, _micros: u16) {}
    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        self.bytes += bytes.len();
        Ok(())
    }
    fn enable(&mut self, _vcom_hz: u16) -> Result<(), Self::Error> {
        Ok(())
    }
}
