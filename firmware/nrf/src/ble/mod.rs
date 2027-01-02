//! A polling LE 1M peripheral for one central. No pairing or link encryption.
//! Authenticate privileged writes in the service. See the firmware radio guide.
mod att;
mod link;

use crate::{
    adapter::{event, start_hfxo, start_lfxo, MAX_POLLS},
    power,
    stopwatch::Stopwatch,
    Error, Io,
};
use core::{
    ptr,
    sync::atomic::{fence, Ordering},
};
use link::{Bearer, Link};

/// A service with two 16-byte reads and an acknowledged write.
/// The three characteristic UUIDs increment byte 12 of the service UUID.
pub trait Service {
    /// 128-bit UUID, least significant byte first.
    fn uuid(&self) -> [u8; 16];
    /// First or second readable value.
    fn read(&self, second: bool) -> [u8; 16];
    /// Accept up to 244 bytes. False returns an application error.
    fn write(&mut self, value: &[u8]) -> bool;
    /// End a session even if the peer keeps sending empty packets.
    fn expired(&self) -> bool;
}

const RADIO: u32 = 0x4000_1000;
const TIMER: u32 = 0x4000_8000;
const PPI: u32 = 0x4001_f000;
const DISABLED: u32 = RADIO + 0x110;
const END: u32 = RADIO + 0x10c;
const SHORTS: u32 = RADIO + 0x200;
const PTR: u32 = RADIO + 0x504;
const READY_START_END_DISABLE: u32 = 3;
const TURN_RX: u32 = 1 << 3;
const TURN_TX: u32 = 1 << 2;

// Static even if a peripheral stops responding. RX covers the full length byte.
static mut RX: [u8; 257] = [0; 257];
static mut TX: [u8; 39] = [0; 39];

/// Exclusive radio and event clock. Leave interrupts masked while in use.
pub struct Peripheral {
    io: Io,
    timer: Stopwatch,
    own: [u8; 6],
    failed: bool,
}

impl Peripheral {
    /// # Safety
    /// Claim once after reset, with exclusive RADIO, TIMER0, PPI 6 and
    /// crystal startup. Do not stop either clock while serving a connection.
    /// Never combine with the board-test beacon. Reset on hardware error.
    pub unsafe fn claim() -> Result<Self, Error> {
        let mut io = Io::default();
        power::efficient(&mut io);
        start_lfxo(&mut io)?;
        start_hfxo(&mut io)?;
        let mut own = [0; 6];
        own[..4].copy_from_slice(&io.read(0x1000_00a4).to_le_bytes());
        own[4..].copy_from_slice(&(io.read(0x1000_00a8) as u16 | 0xc000).to_le_bytes());
        let timer = Stopwatch::new(&mut io, TIMER);
        timer.start(&mut io);
        // Capture the last bit time before software processing or a flash stall.
        io.write(PPI + 0x540, END);
        io.write(PPI + 0x544, TIMER + 0x044);
        io.write(PPI + 0x504, 1 << 6);
        for (reg, value) in [
            (0xffc, 1),
            (0x510, 3),
            (0x50c, 0),
            (0x514, 0x108),
            (0x518, 255 | 3 << 16 | 1 << 25),
            (0x52c, 0),
            (0x530, 1),
            (0x534, 0x103),
            (0x538, 0x65b),
            (0x544, 150),
        ] {
            io.write(RADIO + reg, value);
        }
        Ok(Self {
            io,
            timer,
            own,
            failed: false,
        })
    }

    fn now(&mut self) -> u32 {
        self.timer.micros(&mut self.io)
    }

    fn address(&mut self, aa: u32, crc: u32) {
        self.io.write(RADIO + 0x51c, aa << 8);
        self.io.write(RADIO + 0x524, aa >> 24);
        self.io.write(RADIO + 0x53c, crc);
    }

    fn channel(&mut self, ch: u8) {
        let mhz = match ch {
            37 => 2,
            38 => 26,
            39 => 80,
            0..=10 => 4 + 2 * ch,
            _ => 6 + 2 * ch,
        };
        self.io.write(RADIO + 0x508, mhz.into());
        self.io.write(RADIO + 0x554, ch.into());
    }

    fn stage(&mut self, data: &[u8]) {
        assert!(data.len() <= 39);
        // SAFETY: no TX is in progress. Complete before READY starts EasyDMA.
        unsafe {
            ptr::copy_nonoverlapping(data.as_ptr(), ptr::addr_of_mut!(TX).cast(), data.len());
        }
        fence(Ordering::SeqCst);
        self.io.write(PTR, ptr::addr_of_mut!(TX) as u32);
    }

    fn begin(&mut self, transmitting: bool) {
        self.io.write(DISABLED, 0);
        self.io.write(END, 0);
        self.io.write(
            SHORTS,
            READY_START_END_DISABLE | if transmitting { TURN_RX } else { TURN_TX },
        );
        if !transmitting {
            self.io.write(PTR, ptr::addr_of_mut!(RX) as u32);
        }
        self.io.write(RADIO + if transmitting { 0 } else { 4 }, 1);
    }

    fn disabled(&mut self) -> Result<(), Error> {
        if !event(&self.io, DISABLED, MAX_POLLS) {
            return Err(Error::Stalled);
        }
        self.io.write(DISABLED, 0);
        Ok(())
    }

    // For ADV_IND the hardware turns TX into RX. For a connection event
    // it turns RX into TX, leaving just TIFS to select the next packet.
    fn receive(&mut self, until: u32) -> Result<Option<u32>, Error> {
        while self.io.read(END) == 0 {
            if self.now().wrapping_sub(until) as i32 >= 0 {
                self.io.write(SHORTS, 0);
                self.io.write(RADIO + 0x010, 1);
                self.disabled()?;
                return Ok(None);
            }
        }
        self.disabled()?;
        self.io.write(SHORTS, READY_START_END_DISABLE);
        if self.io.read(RADIO + 0x400) & 1 == 0 {
            if self.io.read(RADIO + 0x550) != 0 {
                self.io.write(RADIO + 0x010, 1);
                self.disabled()?;
            }
            return Ok(None);
        }
        fence(Ordering::SeqCst);
        Ok(Some(self.io.read(TIMER + 0x544)))
    }

    /// Send one advertising event. On connection, run the service until
    /// timeout or disconnect and return true. Space calls at least 20 ms apart.
    pub fn advertise(&mut self, service: &mut impl Service) -> Result<bool, Error> {
        if self.failed {
            return Err(Error::Stalled);
        }
        self.failed = true;
        let mut adv = [0; 33];
        adv[..2].copy_from_slice(&[0x40, 31]);
        adv[2..8].copy_from_slice(&self.own);
        adv[8..13].copy_from_slice(&[2, 1, 6, 17, 7]);
        adv[13..29].copy_from_slice(&service.uuid());
        adv[29..].copy_from_slice(b"\x03\x09W1");
        self.address(0x8e89_bed6, 0x555555);
        for ch in 37..=39 {
            self.channel(ch);
            self.stage(&adv);
            self.begin(true);
            self.disabled()?;
            self.io.write(PTR, ptr::addr_of_mut!(RX) as u32);
            self.io.write(SHORTS, READY_START_END_DISABLE);
            self.io.write(END, 0);
            let until = self.now().wrapping_add(650);
            if let Some(end) = self.receive(until)? {
                // SAFETY: RX stopped, no other owner or transfer.
                let rx = unsafe { &*ptr::addr_of!(RX) };
                if let Some(link) = Link::connect(&rx[..2 + usize::from(rx[1])], &self.own, end) {
                    self.connected(link, service)?;
                    self.failed = false;
                    return Ok(true);
                }
            }
        }
        self.failed = false;
        Ok(false)
    }

    fn connected(&mut self, mut link: Link, service: &mut impl Service) -> Result<(), Error> {
        self.address(link.address, link.crc);
        let mut bearer = Bearer::new();
        let mut tx = [0u8; 29];
        let (mut sn, mut nesn, mut sent) = (0, 0, false);
        while let Some(channel) = link.next(self.now()) {
            if service.expired() {
                break;
            }
            // Start early for RX ramp-up, polling latency and clock error.
            let margin = 400 + link.anchor.wrapping_sub(link.last) / 1000;
            let until = link.anchor.wrapping_add(link.window + margin + 2200);
            self.channel(channel);
            while (self.now().wrapping_sub(link.anchor.wrapping_sub(margin)) as i32) < 0 {}
            if (self
                .now()
                .wrapping_sub(link.anchor.wrapping_add(link.window + margin))
                as i32)
                < 0
            {
                self.begin(false);
                if let Some(end) = self.receive(until)? {
                    // SAFETY: DISABLED ended RX, TX uses separate memory.
                    let rx = unsafe { &*ptr::addr_of!(RX) };
                    let fresh = (rx[0] >> 3) & 1 == nesn;
                    if fresh {
                        nesn ^= 1;
                    }
                    if !sent || (rx[0] >> 2) & 1 != sn {
                        if sent {
                            sn ^= 1;
                        }
                        sent = true;
                        tx = bearer.queued;
                        bearer.queued[1] = 0;
                        if tx[1] == 0 {
                            tx[0] = 1;
                        }
                    }
                    tx[0] = (tx[0] & 3) | sn << 3 | nesn << 2;
                    self.stage(&tx);
                    self.disabled()?;
                    let len = 2 + usize::from(rx[1]);
                    link.received(end, len);
                    if fresh
                        && (bearer.queued[1] != 0
                            || bearer.accept(&mut link, &rx[..len], service).is_none())
                    {
                        break;
                    }
                }
            }
            link.advance();
        }
        Ok(())
    }
}
