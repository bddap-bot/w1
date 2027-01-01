//! Standard 8-bit address NEC remote control frames.
//!
//! [Timing reference](https://docs.espressif.com/projects/esp-idf/en/stable/esp32p4/api-reference/peripherals/rmt.html#customize-rmt-encoder-for-nec-protocol).
//! A timer must gate the carrier and return the emitter to idle after the last
//! mark. The receiver supplies demodulated pulse lengths.

/// Nominal carrier of the emitter and the VSOP38338 receiver.
pub const CARRIER_HZ: u32 = 38_000;

/// A complete frame of alternating mark and space durations in microseconds.
/// Index zero starts the carrier and index 66 is the final mark.
pub type Pulses = [u16; 67];

/// A single key on an NEC-compatible device.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Command {
    /// Device address.
    pub address: u8,
    /// Button code.
    pub command: u8,
}

impl Command {
    /// Encode one full frame. Half-microsecond timings are rounded to whole
    /// microseconds. The trailing quiet interval is a caller decision.
    pub fn encode(self) -> Pulses {
        let bits = u32::from_le_bytes([self.address, !self.address, self.command, !self.command]);
        let mut pulses = [562; 67];
        pulses[..2].copy_from_slice(&[9000, 4500]);
        for bit in 0..32 {
            pulses[3 + 2 * bit] = if bits & (1 << bit) == 0 { 563 } else { 1688 };
        }
        pulses
    }

    /// Decode a complete frame. Reject noise, repeat-only frames, wrong
    /// lengths and invalid complement bytes. The tolerance covers a remote's
    /// own error plus the six carrier cycles (158 µs) by which the VSOP38338
    /// may stretch a mark and shorten the next space.
    pub fn decode(pulses: &[u16]) -> Option<Self> {
        let close = |actual: u16, target: u16| actual.abs_diff(target) <= target / 4 + 60;
        if pulses.len() != 67 || !close(pulses[0], 9000) || !close(pulses[1], 4500) {
            return None;
        }
        if !pulses[2..].iter().step_by(2).all(|&n| close(n, 562)) {
            return None;
        }
        let mut bits = 0u32;
        for (i, &space) in pulses[3..].iter().step_by(2).enumerate() {
            if close(space, 1688) {
                bits |= 1 << i;
            } else if !close(space, 563) {
                return None;
            }
        }
        let [address, inv_a, command, inv_c] = bits.to_le_bytes();
        (address == !inv_a && command == !inv_c).then_some(Self { address, command })
    }
}
