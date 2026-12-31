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
    /// Begin or finish one transaction. On true, select directly or arm a
    /// hardware pulse around the following write. False must release SCS
    /// safely even after a failed selection or write.
    fn select(&mut self, high: bool) -> Result<(), Self::Error>;
    /// Wait at least this long.
    fn delay_us(&mut self, micros: u16);
    /// Send one 2- or 20-byte command MSB first, mode 0, 500 kHz. When
    /// pulsing SCS in hardware, include the setup and hold time inside
    /// the pulse. Wait for the last bit before returning.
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

fn transaction<P: Panel>(panel: &mut P, bytes: &[u8]) -> Result<(), P::Error> {
    let result = panel.select(true).and_then(|()| {
        panel.delay_us(8);
        panel.write(bytes)
    });
    // A failed assertion might still have moved the pin. Always release
    // it and retain the first error if cleanup fails too.
    panel.delay_us(3);
    let released = panel.select(false);
    panel.delay_us(8);
    result.and(released)
}

/// Clear memory on a stable supply with SCS idle. Hold DISP and EXTCOMIN
/// low for startup or handoff. For the final T5 clear of an active display,
/// keep DISP high and inversion running throughout this call. The caller
/// must then bring all controls low and wait T6 separately before power loss.
/// SPI completion cannot prove the glass received the clear.
pub fn clear_memory<P: Panel>(panel: &mut P) -> Result<(), P::Error> {
    panel.delay_us(30);
    transaction(panel, &[0x20, 0])?;
    panel.delay_us(30);
    Ok(())
}

impl<'a, P: Panel> Display<'a, P> {
    /// Clear the panel, start EXTCOMIN and DISP, and return a white canvas.
    /// Call once per power-up, after satisfying the [`Panel`] preconditions.
    pub fn start(panel: &'a mut P) -> Result<Self, P::Error> {
        clear_memory(panel)?;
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

    /// Rewrite all 128 native lines, including unchanged pixels. Use for
    /// periodic static refresh or to recover after a suspected panel upset.
    /// Keep the independent inversion clock running throughout.
    pub fn refresh(&mut self) -> Result<usize, P::Error> {
        self.dirty = u128::MAX;
        self.flush()
    }

    /// Send each dirty line in its own transaction. Returns the number of lines
    /// sent, including zero when the bus was left idle. After a transfer
    /// error the next flush repaints the entire image.
    pub fn flush(&mut self) -> Result<usize, P::Error> {
        // Sharp §6-6-5 forbids multiple EXTCOMIN transitions while SCS is high.
        // One 20-byte line takes 320 us on the wire, vs 7812.5 us per edge.
        let count = self.dirty.count_ones() as usize;
        while self.dirty != 0 {
            let n = self.dirty.trailing_zeros() as usize;
            let mut packet = [0; LINE_BYTES + 4];
            packet[0] = 0x80;
            packet[1] = (n as u8 + 1).reverse_bits();
            packet[2..2 + LINE_BYTES].copy_from_slice(&self.lines[n]);
            if let Err(error) = transaction(self.panel, &packet) {
                self.dirty = u128::MAX;
                return Err(error);
            }
            self.dirty &= self.dirty - 1;
        }
        Ok(count)
    }
}
