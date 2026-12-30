//! Debounce the three app keys independently. Hardware reset is separate.

/// The three right-hand keys, ordered from twelve to six o'clock.
#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum Key {
    /// Upper button. Double-press toggles the flashlight in the reference app.
    One,
    /// Center button.
    Two,
    /// Lower button.
    Three,
}

/// Changed edges and recognized gestures for one sample.
#[derive(Default, Debug, Clone, Copy)]
pub struct Events {
    pressed: u8,
    released: u8,
    double: u8,
}

impl Events {
    /// A new debounced press, including the second press in a pair.
    pub fn pressed(self, key: Key) -> bool {
        self.pressed & (1 << key as u8) != 0
    }

    /// A new debounced release.
    pub fn released(self, key: Key) -> bool {
        self.released & (1 << key as u8) != 0
    }

    /// Two distinct presses of the same key within 400 ms, consumed as a pair.
    pub fn double_pressed(self, key: Key) -> bool {
        self.double & (1 << key as u8) != 0
    }
}

#[derive(Default)]
struct Switch {
    stable: bool,
    raw: bool,
    changed_at: u32,
    first: Option<u32>,
}

/// Time in milliseconds that a raw key level must remain stable.
pub const DEBOUNCE_MS: u32 = 20;
/// Maximum time between debounced press edges in a pair, in milliseconds.
pub const DOUBLE_MS: u32 = 400;

/// Filter for timestamped GPIO samples. Starts with every key released.
#[derive(Default)]
pub struct Buttons([Switch; 3]);

impl Buttons {
    /// Use a wrapping, monotonic millisecond timer. Pass `true` for pressed in
    /// [`Key`] order. Sample on each edge and again after [`DEBOUNCE_MS`] of
    /// quiet, or poll every few milliseconds. Reset the filter if a full timer
    /// wrap (about 49 days) can elapse without a sample.
    pub fn sample(&mut self, now_ms: u32, down: [bool; 3]) -> Events {
        let mut events = Events::default();
        for (i, key) in self.0.iter_mut().enumerate() {
            if key
                .first
                .is_some_and(|t| now_ms.wrapping_sub(t) > DOUBLE_MS)
            {
                key.first = None;
            }
            if down[i] != key.raw {
                key.raw = down[i];
                key.changed_at = now_ms;
            }
            if key.stable == key.raw || now_ms.wrapping_sub(key.changed_at) < DEBOUNCE_MS {
                continue;
            }
            key.stable = key.raw;
            if key.stable {
                events.pressed |= 1 << i;
                if key.first.take().is_some() {
                    events.double |= 1 << i;
                } else {
                    key.first = Some(now_ms);
                }
            } else {
                events.released |= 1 << i;
            }
        }
        events
    }

    /// The current debounced level, including a sustained hold.
    pub fn held(&self, key: Key) -> bool {
        self.0[key as usize].stable
    }
}
