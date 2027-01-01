//! Sharp LS013B7DH03 in external inversion mode, as mounted on W1.
//!
//! Timing and transfer format follow Sharp LD-26X06A §§6-2 to 6-6. The COM
//! clock comes from an oscillator on the board that runs while DISP is high.
//! SCS reaches the glass through a capacitor that ends a select after about
//! 5 ms, so each select carries one line and a pause lets the coupling recover.

/// Width and height of the active area in pixels.
pub const SIDE: usize = 128;
const LINE_BYTES: usize = SIDE / 8;

/// Serial clock. At 1 MHz the nominal half period would be 500 ns, below the
/// 525 ns that SI must be held.
pub const SCLK_HZ: u32 = 500_000;
/// Time SCS stays low between selects.
pub const GAP_US: u16 = 100;
const SETUP_US: u16 = 10;
const HOLD_US: u16 = 5;
const SETTLE_US: u16 = 60;

/// Largest transfer: mode byte, address, pixels of one line, two padding bytes.
pub const MAX_WRITE: usize = LINE_BYTES + 4;

/// Reflective LCD color. White is the cleared state.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Color {
    /// Dark pixel.
    Black,
    /// Reflective pixel.
    White,
}

/// Low-level operations on a dedicated panel.
///
/// Begin with settled power and DISP, SCS, SCLK and SI low.
pub trait Panel {
    /// Transport error.
    type Error;
    /// Drive SCS.
    fn select(&mut self, high: bool);
    /// Drive DISP, which also gates the COM oscillator.
    fn display(&mut self, on: bool);
    /// Wait at least this long.
    fn delay_us(&mut self, micros: u16);
    /// Send up to [`MAX_WRITE`] bytes MSB first in mode 0 at [`SCLK_HZ`] and
    /// wait for the last bit. Leave SI and SCLK low, also after an error.
    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error>;
}

/// A 2 KiB pixel buffer with one dirty bit per native gate line.
///
/// The glass is rotated counterclockwise, with its flex at three o'clock.
/// A watch column therefore maps to one gate line. Each byte holds eight
/// pixels, starting at the bottom of that column and running upwards.
pub struct Display<'a, P: Panel> {
    panel: &'a mut P,
    lines: [[u8; LINE_BYTES]; SIDE],
    dirty: u128,
}

fn transaction<P: Panel>(panel: &mut P, bytes: &[u8]) -> Result<(), P::Error> {
    panel.select(true);
    panel.delay_us(SETUP_US);
    let result = panel.write(bytes);
    panel.delay_us(HOLD_US);
    panel.select(false);
    panel.delay_us(GAP_US);
    result
}

/// Clear the pixel memory. It survives a low DISP and a processor reset, so
/// the loader also calls this before starting an app.
pub fn clear_memory<P: Panel>(panel: &mut P) -> Result<(), P::Error> {
    transaction(panel, &[0x20, 0])
}

impl<'a, P: Panel> Display<'a, P> {
    /// Clear the panel, raise DISP and return a white canvas.
    /// Call once per power-up, after satisfying the [`Panel`] preconditions.
    pub fn start(panel: &'a mut P) -> Result<Self, P::Error> {
        clear_memory(panel)?;
        panel.delay_us(SETTLE_US);
        panel.display(true);
        panel.delay_us(SETTLE_US);
        Ok(Self {
            panel,
            lines: [[0xff; LINE_BYTES]; SIDE],
            dirty: 0,
        })
    }

    /// Run Sharp's off sequence. Power may be removed on return, and DISP is
    /// low even after an error.
    pub fn power_off(self) -> Result<(), P::Error> {
        let cleared = clear_memory(self.panel);
        self.panel.delay_us(SETTLE_US);
        self.panel.display(false);
        self.panel.delay_us(SETTLE_US);
        cleared
    }

    fn address(x: i16, y: i16) -> Option<(usize, usize, u8)> {
        let (x, y) = (x as usize, y as usize);
        if x >= SIDE || y >= SIDE {
            return None;
        }
        Some((x, LINE_BYTES - 1 - y / 8, 1 << (y % 8)))
    }

    /// Set a pixel in upright watch coordinates, clipping at the edges.
    /// The origin is the top left. X increases rightwards, Y downwards.
    pub fn pixel(&mut self, x: i16, y: i16, color: Color) {
        let Some((line, offset, mask)) = Self::address(x, y) else {
            return;
        };
        let byte = &mut self.lines[line][offset];
        if (*byte & mask != 0) != (color == Color::White) {
            *byte ^= mask;
            self.dirty |= 1 << line;
        }
    }

    /// Read the local image, including changes pending transmission.
    pub fn get(&self, x: i16, y: i16) -> Option<Color> {
        let (line, offset, mask) = Self::address(x, y)?;
        Some(if self.lines[line][offset] & mask == 0 {
            Color::Black
        } else {
            Color::White
        })
    }

    /// Fill the image, leaving unchanged lines alone.
    pub fn fill(&mut self, color: Color) {
        let value = if color == Color::White { 0xff } else { 0 };
        for (n, line) in self.lines.iter_mut().enumerate() {
            if *line != [value; LINE_BYTES] {
                line.fill(value);
                self.dirty |= 1 << n;
            }
        }
    }

    /// Rewrite all 128 lines, including unchanged pixels. Sharp asks for this
    /// at least every two hours on a still image.
    pub fn refresh(&mut self) -> Result<usize, P::Error> {
        self.dirty = u128::MAX;
        self.flush()
    }

    /// Send each dirty line in its own select and return how many.
    /// After a transfer error the next flush repaints the entire image.
    pub fn flush(&mut self) -> Result<usize, P::Error> {
        let count = self.dirty.count_ones() as usize;
        while self.dirty != 0 {
            let n = self.dirty.trailing_zeros() as usize;
            let mut packet = [0; MAX_WRITE];
            packet[0] = 0x80;
            packet[1] = (n as u8 + 1).reverse_bits();
            packet[2..2 + LINE_BYTES].copy_from_slice(&self.lines[n]);
            self.dirty &= self.dirty - 1;
            if let Err(error) = transaction(self.panel, &packet) {
                self.dirty = u128::MAX;
                return Err(error);
            }
        }
        Ok(count)
    }
}
