//! Sharp LS013B7DH03 in external inversion mode, as mounted on W1.
//!
//! Timing and transfer format follow Sharp LD-26X06A §§6-2 to 6-6. The COM
//! clock comes from an oscillator on the board that runs while DISP is high.
//! SCS reaches the glass through a capacitor, so that no select can hold COM
//! off for long.

/// Width and height of the active area in pixels.
pub const SIDE: usize = 128;
const LINE_BYTES: usize = SIDE / 8;

/// Serial clock. At 1 MHz the nominal half period would be 500 ns, below the
/// 525 ns that SI must be held.
pub const SCLK_HZ: u32 = 500_000;
const SETUP_US: u16 = 10;
const HOLD_US: u16 = 5;
const SETTLE_US: u16 = 1000;
/// Lets the capacitor on SCS discharge after a select of unknown length.
const RECOVER_US: u16 = 12_000;

/// A supply that keeps failing leaves the repaint to the next flush.
const MAX_STOPS: u8 = 3;

/// Lines in one select. They take 7.5 ms, half of the shortest COM period.
const BATCH: usize = 26;
/// Largest transfer: mode byte, then address, pixels and padding of each
/// line, then a last padding byte.
pub const MAX_WRITE: usize = 2 + BATCH * (LINE_BYTES + 2);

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
    /// Wait for COM to rise. If it has stopped, return after 40 ms or more.
    /// False means that COM had stopped since the last wait and now runs again:
    /// its supply monitor held the panel's inputs, so earlier data may be lost.
    fn await_com_rise(&mut self) -> bool;
    /// Whether COM is high.
    fn com(&mut self) -> bool;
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
    if result.is_err() {
        panel.delay_us(RECOVER_US);
    }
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
        // The first rise after a stop can follow DISP too closely for a select.
        if !self.panel.await_com_rise() {
            self.panel.await_com_rise();
        }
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

    /// Send the dirty lines and return how many.
    /// After a transfer error the next flush repaints the entire image. If the
    /// supply monitor held the panel's inputs, this flush does.
    ///
    /// Each select starts as COM rises, so within one flush COM inverts at most
    /// once between selects, and never within a select unless the monitor let go
    /// just before a fall. SCS stays low for at least the 7.7 ms that its coupling
    /// needs. Table 6-3-2 also asks for a COM slower than the selects, which no
    /// still image can satisfy.
    pub fn flush(&mut self) -> Result<usize, P::Error> {
        let count = self.dirty.count_ones() as usize;
        let mut stops = 0;
        while self.dirty != 0 && stops <= MAX_STOPS {
            let mut packet = [0; MAX_WRITE];
            packet[0] = 0x80;
            let mut end = 1;
            for slot in packet[1..].chunks_exact_mut(LINE_BYTES + 2) {
                if self.dirty == 0 {
                    break;
                }
                let n = self.dirty.trailing_zeros() as usize;
                slot[0] = (n as u8 + 1).reverse_bits();
                slot[1..=LINE_BYTES].copy_from_slice(&self.lines[n]);
                self.dirty &= self.dirty - 1;
                end += slot.len();
            }
            // After a stop, the next rise also gives DISP its 30 µs before a select.
            if !self.panel.await_com_rise() {
                self.dirty = u128::MAX;
                stops += 1;
                continue;
            }
            if let Err(error) = transaction(self.panel, &packet[..=end]) {
                self.dirty = u128::MAX;
                return Err(error);
            }
            // A stop during this select shows at the next wait, or here after the
            // last one. COM may also be low because its high half was short.
            if self.dirty == 0 && !self.panel.com() && !self.panel.await_com_rise() {
                self.dirty = u128::MAX;
                stops += 1;
            }
        }
        Ok(count)
    }
}
