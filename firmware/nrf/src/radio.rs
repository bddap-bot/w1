//! A test beacon, to show that the antenna radiates. This is no Bluetooth
//! stack: it only repeats one advertisement that a phone's scanner lists.
use crate::{
    adapter::{event, start_hfxo, MAX_POLLS},
    Error, Io,
};

const RADIO: u32 = 0x4000_1000;
const DISABLED: u32 = RADIO + 0x110;
const NAME: &[u8] = b"W1 TEST";
pub(crate) const PACKET: usize = 2 + 6 + 3 + 2 + NAME.len();

/// The radio as an advertiser.
pub struct Beacon {
    pub(crate) io: Io,
    packet: u32,
}

fn packet(address: [u32; 2]) -> [u8; PACKET] {
    let mut bytes = [0; PACKET];
    bytes[0] = 0x42; // ADV_NONCONN_IND from a random address
    bytes[1] = (PACKET - 2) as u8;
    bytes[2..6].copy_from_slice(&address[0].to_le_bytes());
    bytes[6..8].copy_from_slice(&(address[1] as u16 | 0xc000).to_le_bytes());
    bytes[8..11].copy_from_slice(&[2, 0x01, 0x04]); // Flags: no classic Bluetooth
    bytes[11] = NAME.len() as u8 + 1;
    bytes[12] = 0x09; // Complete name
    bytes[13..].copy_from_slice(NAME);
    bytes
}

impl Beacon {
    /// Start the crystal and prepare the advertisement at +8 dBm.
    ///
    /// # Safety
    ///
    /// Call once. Owns RADIO.
    pub unsafe fn claim() -> Result<Self, Error> {
        Self::configure(Io::default())
    }

    pub(crate) fn configure(mut io: Io) -> Result<Self, Error> {
        start_hfxo(&mut io)?;
        let address = [io.read(0x1000_00a4), io.read(0x1000_00a8)];
        let packet = io.stage_radio(&packet(address));
        for (register, value) in [
            (0xffc, 1),                        // POWER
            (0x200, 0b11),                     // READY starts, END disables.
            (0x510, 3),                        // 1 Mbit/s Bluetooth LE
            (0x50c, 8),                        // dBm
            (0x514, 1 << 8 | 8),               // one header byte, 8-bit length
            (0x518, 37 | 3 << 16 | 1 << 25),   // whitened, 4-byte address
            (0x51c, 0x89be_d600),              // the advertising address
            (0x524, 0x8e),
            (0x52c, 0),
            (0x534, 3 | 1 << 8),               // 24-bit CRC without the address
            (0x538, 0x65b),
            (0x53c, 0x55_5555),
            (0x504, packet),
        ] {
            io.write(RADIO + register, value);
        }
        Ok(Self { io, packet })
    }

    /// Send the advertisement once on each of the three channels.
    pub fn advertise(&mut self) -> Result<(), Error> {
        let io = &mut self.io;
        for (channel, offset) in [(37, 2), (38, 26), (39, 80)] {
            io.write(RADIO + 0x504, self.packet);
            io.write(RADIO + 0x508, offset);
            io.write(RADIO + 0x554, channel);
            io.write(DISABLED, 0);
            io.write(RADIO, 1);
            if !event(io, DISABLED, MAX_POLLS) {
                io.write(RADIO + 0x010, 1);
                return Err(Error::Transfer);
            }
        }
        Ok(())
    }
}
