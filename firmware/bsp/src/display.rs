//! Sharp LS013B7DH03, external inversion mode, as mounted on D2.
//!
//! See [Sharp LD-2023X05](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf)
//! §§6-2, 6-3, 6-6 and 6-8 for timing, transfer format and scan direction.

/// Width and height of the active area in pixels.
pub const SIDE: usize = 128;
/// Target EXTCOMIN frequency. Keep this running even when the image is static.
pub const VCOM_HZ: u16 = 64;
const LINE_BYTES: usize = SIDE / 8;

/// Reflective LCD color. White is the cleared state.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Color {
    /// Dark pixel.
    Black,
    /// Reflective pixel.
    White,
}

/// Low-level operations on a dedicated panel. EXTMODE is strapped high.
///
/// Begin with stable power and DISP, EXTCOMIN, SCS, SCLK and SI low. Keep
/// EXTCOMIN running independently of the app after enable, even if the display
/// handle is dropped. Physical shutdown needs its own board-level sequence.
pub trait Panel {
    /// Transport or clock startup error.
    type Error;
    /// Drive SCS directly. High selects the LCD.
    fn select(&mut self, high: bool);
    /// Wait at least this long.
    fn delay_us(&mut self, micros: u16);
    /// Send MSB first, mode 0, 1 MHz. Wait for the last bit before returning.
    /// Leave SI and SCLK low when idle, including after a transport error.
    fn write(&mut self, bytes: &[u8]) -> Result<(), Self::Error>;
    /// Raise DISP and start the independent 50% duty EXTCOMIN clock together.
    /// On failure leave both low.
    fn enable(&mut self, vcom_hz: u16) -> Result<(), Self::Error>;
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

fn transaction<P: Panel>(
    panel: &mut P,
    send: impl FnOnce(&mut P) -> Result<(), P::Error>,
) -> Result<(), P::Error> {
    panel.select(true);
    panel.delay_us(8);
    let result = send(panel);
    panel.delay_us(3);
    panel.select(false);
    panel.delay_us(8);
    result
}

impl<'a, P: Panel> Display<'a, P> {
    /// Clear the panel, start EXTCOMIN and DISP, and return a white canvas.
    /// Call once per power-up, after satisfying the [`Panel`] preconditions.
    pub fn start(panel: &'a mut P) -> Result<Self, P::Error> {
        panel.delay_us(30);
        transaction(panel, |bus| bus.write(&[0x20, 0]))?;
        panel.delay_us(30);
        panel.enable(VCOM_HZ)?;
        panel.delay_us(60);
        Ok(Self {
            panel,
            lines: [[0xff; LINE_BYTES]; SIDE],
            dirty: 0,
        })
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

    /// Send dirty lines in a single transaction. Returns the number of lines
    /// sent, including zero when the bus was left idle. After a transfer
    /// error the next flush repaints the entire image.
    pub fn flush(&mut self) -> Result<usize, P::Error> {
        if self.dirty == 0 {
            return Ok(0);
        }
        let count = self.dirty.count_ones() as usize;
        let result = transaction(self.panel, |bus| {
            bus.write(&[0x80])?;
            let mut remaining = self.dirty;
            while remaining != 0 {
                let n = remaining.trailing_zeros() as usize;
                remaining &= remaining - 1;
                let mut packet = [0; LINE_BYTES + 2];
                packet[0] = (n as u8 + 1).reverse_bits();
                packet[1..=LINE_BYTES].copy_from_slice(&self.lines[n]);
                bus.write(&packet)?;
            }
            bus.write(&[0])
        });
        self.dirty = if result.is_ok() { 0 } else { u128::MAX };
        result.map(|_| count)
    }
}
