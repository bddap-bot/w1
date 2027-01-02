//! Legacy connectable advertising, CSA #1 and one packet pair per event.
//! Bluetooth Core, Vol 6 Part B, sections 2 and 4.
use super::{att, Service};

fn le(b: &[u8]) -> u16 {
    u16::from_le_bytes([b[0], b[1]])
}

#[derive(Clone, Copy)]
struct Map {
    bits: u64,
    used: u32,
}

impl Map {
    fn parse(bytes: &[u8]) -> Option<Self> {
        let mut full = [0; 8];
        full[..5].copy_from_slice(bytes);
        let bits = u64::from_le_bytes(full);
        let used = bits.count_ones();
        (bits >> 37 == 0 && used >= 2).then_some(Self { bits, used })
    }

    fn channel(self, unmapped: u8) -> u8 {
        if self.bits & (1 << unmapped) != 0 {
            return unmapped;
        }
        let mut bits = self.bits;
        for _ in 0..u32::from(unmapped) % self.used {
            bits &= bits - 1;
        }
        bits.trailing_zeros() as u8
    }
}

#[derive(Clone, Copy)]
struct Timing {
    offset: u32,
    window: u32,
    interval: u32,
    timeout: u32,
}

impl Timing {
    fn parse(data: &[u8]) -> Option<Self> {
        let window = u32::from(data[0]);
        let offset = u32::from(le(&data[1..]));
        let interval = u32::from(le(&data[3..]));
        let latency = u32::from(le(&data[5..]));
        let timeout = u32::from(le(&data[7..]));
        if !(6..=3200).contains(&interval)
            || !(1..=8).contains(&window)
            || window >= interval
            || offset > interval
            || latency > 499
            || !(10..=3200).contains(&timeout)
            || timeout * 4 <= interval * (latency + 1)
        {
            return None;
        }
        Some(Self {
            window: window * 1250,
            offset: offset * 1250,
            interval: interval * 1250,
            timeout: timeout * 10000,
        })
    }
}

pub(super) struct Link {
    pub address: u32,
    pub crc: u32,
    pub anchor: u32,
    pub window: u32,
    pub last: u32,
    map: Map,
    hop: u8,
    channel: u8,
    timing: Timing,
    event: u16,
    map_change: Option<(u16, Map)>,
    update: Option<(u16, Timing)>,
    established: bool,
}

impl Link {
    pub fn connect(p: &[u8], own: &[u8], end: u32) -> Option<Self> {
        if p.len() != 36 || p[0] & 0x8f != 0x85 || &p[8..14] != own {
            return None;
        }
        let timing = Timing::parse(&p[21..30])?;
        let hop = p[35] & 31;
        if !(5..=16).contains(&hop) {
            return None;
        }
        Some(Self {
            address: u32::from_le_bytes(p[14..18].try_into().ok()?),
            crc: u32::from_le_bytes([p[18], p[19], p[20], 0]),
            anchor: end.wrapping_add(1250 + timing.offset),
            window: timing.window,
            last: end,
            map: Map::parse(&p[30..35])?,
            hop,
            channel: 0,
            timing,
            event: 0,
            map_change: None,
            update: None,
            established: false,
        })
    }

    pub fn next(&mut self, now: u32) -> Option<u8> {
        if now.wrapping_sub(self.last) >= self.timing.timeout
            || (!self.established && self.event >= 6)
        {
            return None;
        }
        if self.event != 0 || self.established {
            self.anchor = self.anchor.wrapping_add(self.timing.interval);
        }
        if let Some((instant, map)) = self.map_change {
            if self.event == instant {
                self.map = map;
                self.map_change = None;
            }
        }
        if let Some((instant, timing)) = self.update {
            if self.event == instant {
                self.timing = timing;
                self.anchor = self.anchor.wrapping_add(timing.offset);
                self.window = timing.window;
                self.update = None;
            }
        }
        self.channel = (self.channel + self.hop) % 37;
        Some(self.map.channel(self.channel))
    }

    pub fn received(&mut self, end: u32, len: usize) {
        self.established = true;
        self.last = end;
        // Preamble + access address + PDU + CRC, LE 1M.
        self.anchor = end.wrapping_sub(8 * (8 + len as u32));
        self.window = 0;
    }

    pub fn advance(&mut self) {
        self.event = self.event.wrapping_add(1);
    }

    fn instant(&self, b: &[u8]) -> Option<u16> {
        let at = le(b);
        (1..=32767)
            .contains(&at.wrapping_sub(self.event))
            .then_some(at)
    }

    fn control(&mut self, p: &[u8], out: &mut [u8]) -> Option<usize> {
        let response: &[u8] = match *p.first()? {
            0 if p.len() == 12 => {
                self.update = Some((self.instant(&p[10..])?, Timing::parse(&p[1..10])?));
                return Some(0);
            }
            1 if p.len() == 8 => {
                self.map_change = Some((self.instant(&p[6..])?, Map::parse(&p[1..6])?));
                return Some(0);
            }
            2 => return None,
            7 | 13 | 17 => return Some(0),
            8 if p.len() == 9 => &[9, p[1] & 0x20, 0, 0, 0, 0, 0, 0, 0], // data length
            12 => &[12, 8, 0xff, 0xff, 0, 0],                            // Core 4.2
            18 => &[19],                                                 // ping
            20 if p.len() == 9 => &[21, 251, 0, 0x48, 8, 251, 0, 0x48, 8],
            op => &[7, op],
        };
        out[..response.len()].copy_from_slice(response);
        Some(response.len())
    }
}

// LL payload starts at byte 2. Replies are queued after TX completes.
// Keeping the last transmitted PDU separate makes retransmission idempotent.
pub(super) struct Bearer {
    sdu: [u8; 251],
    len: usize,
    mtu: usize,
    pub queued: [u8; 29],
}

impl Bearer {
    pub fn new() -> Self {
        Self {
            sdu: [0; 251],
            len: 0,
            mtu: 23,
            queued: [0; 29],
        }
    }

    pub fn accept(
        &mut self,
        link: &mut Link,
        packet: &[u8],
        service: &mut impl Service,
    ) -> Option<()> {
        let body = &packet[2..];
        let out = &mut self.queued;
        match packet[0] & 3 {
            3 => {
                let n = link.control(body, &mut out[2..])?;
                if n > 0 {
                    out[0] = 3;
                    out[1] = n as u8;
                }
                return Some(());
            }
            2 if body.len() >= 4 && self.len == 0 => (),
            1 if body.is_empty() => return Some(()),
            1 if self.len > 0 => (),
            _ => return None,
        }
        let end = self.len + body.len();
        self.sdu.get_mut(self.len..end)?.copy_from_slice(body);
        self.len = end;
        let total = usize::from(le(&self.sdu)) + 4;
        if total > self.sdu.len() || end > total {
            return None;
        }
        if end < total {
            return Some(());
        }
        self.len = 0;
        let cid = le(&self.sdu[2..]);
        let n = match cid {
            4 => att::reply(service, &mut self.mtu, &self.sdu[4..end], &mut out[6..]),
            6 => {
                out[6..8].copy_from_slice(&[5, 5]);
                2
            } // pairing not supported
            _ => 0,
        };
        if n != 0 {
            out[..6].copy_from_slice(&[2, n as u8 + 4, n as u8, 0, cid as u8, 0]);
        }
        Some(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Sink(usize);
    impl Service for Sink {
        fn uuid(&self) -> [u8; 16] {
            [0; 16]
        }
        fn read(&self, _: bool) -> [u8; 16] {
            [1; 16]
        }
        fn write(&mut self, bytes: &[u8]) -> bool {
            assert!(bytes.iter().copied().eq(0..244));
            self.0 += bytes.len();
            true
        }
        fn expired(&self) -> bool {
            false
        }
    }

    fn request() -> [u8; 36] {
        let mut p = [0; 36];
        p[..2].copy_from_slice(&[0x85, 34]);
        p[21..].copy_from_slice(&[1, 0, 0, 12, 0, 0, 0, 200, 0, 255, 255, 255, 255, 31, 5]);
        p
    }

    #[test]
    fn hopping_instant_wrap_and_supervision() {
        let mut p = request();
        let mut l = Link::connect(&p, &[0; 6], u32::MAX - 500).unwrap();
        assert_eq!(l.next(0), Some(5));
        assert_eq!(l.anchor, 749);
        l.received(1000, 2);
        l.control(&[1, 3, 0, 0, 0, 0, 2, 0], &mut []).unwrap();
        l.advance();
        assert_eq!(l.next(15000), Some(10));
        assert_eq!(l.anchor, 15920);
        l.advance();
        assert_eq!(l.next(30000), Some(1));
        assert_eq!(l.next(2_001_000), None);
        for i in [21, 24, 28, 35] {
            p = request();
            p[i] = 0;
            assert!(Link::connect(&p, &[0; 6], 0).is_none());
        }
        assert!(Map::parse(&[0; 5]).is_none());
    }

    #[test]
    fn reassemble_only_complete_acknowledged_writes() {
        let mut link = Link::connect(&request(), &[0; 6], 0).unwrap();
        let mut sink = Sink(0);
        let mut b = Bearer::new();
        b.accept(&mut link, &[2, 7, 3, 0, 4, 0, 2, 5, 2], &mut sink)
            .unwrap();
        assert_eq!(&b.queued[..9], &[2, 7, 3, 0, 4, 0, 3, 247, 0]);
        b.queued[1] = 0;
        b.accept(&mut link, &[2, 7, 247, 0, 4, 0, 18, 13, 0], &mut sink)
            .unwrap();
        assert_eq!((b.queued[1], sink.0), (0, 0));
        let mut last = [1; 246];
        last[1] = 244;
        for (byte, n) in last[2..].iter_mut().zip(0..) { *byte = n; }
        b.accept(&mut link, &last, &mut sink).unwrap();
        assert_eq!(&b.queued[..7], &[2, 5, 1, 0, 4, 0, 19]);
        assert_eq!(sink.0, 244);
        assert!(b.accept(&mut link, &last, &mut sink).is_none());
        assert!(b
            .accept(&mut link, &[2, 4, 0, 1, 4, 0], &mut sink)
            .is_none());
        assert_eq!(sink.0, 244);
    }
}
