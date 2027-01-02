use std::convert::Infallible;
use w1_bsp::display::Panel;

#[derive(Default)]
pub struct Bench {
    pub bytes: usize,
}

impl Panel for Bench {
    type Error = Infallible;
    fn select(&mut self, _high: bool) {}
    fn display(&mut self, _on: bool) {}
    fn await_com_rise(&mut self) -> bool {
        true
    }
    fn com(&mut self) -> bool {
        true
    }
    fn delay_us(&mut self, _micros: u16) {}
    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error> {
        self.bytes += bytes.len();
        Ok(())
    }
}
