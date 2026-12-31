use sha2::{Digest, Sha256};

use crate::image::word;
use crate::{Error, Slot, FLASH_SIZE, JOURNAL, PAGE, USER_DATA, WIPE};

/// Reads must cover exactly the requested range. Each mutation must complete
/// before returning. A failed operation requires the caller to restart recovery.
pub trait Flash {
    /// Borrow a contiguous range of memory-mapped flash.
    fn read(&self, addr: usize, len: usize) -> Result<&[u8], Error>;
    /// Restore one aligned page to all ones.
    fn erase_page(&mut self, addr: usize) -> Result<(), Error>;
    /// Program one aligned little-endian word without raising any bit.
    fn program_word(&mut self, addr: usize, word: u32) -> Result<(), Error>;
}

pub(crate) fn read(f: &impl Flash, addr: usize, len: usize) -> Result<&[u8], Error> {
    let data = f.read(addr, len)?;
    if data.len() != len {
        return Err(Error::Flash);
    }
    Ok(data)
}

fn empty(data: &[u8]) -> bool {
    data.iter().all(|&b| b == 0xff)
}

pub(crate) fn clear(f: &mut impl Flash, start: usize, end: usize) -> Result<(), Error> {
    for addr in (start..end).step_by(PAGE) {
        f.erase_page(addr)?;
        if !empty(read(f, addr, PAGE)?) {
            return Err(Error::Flash);
        }
    }
    Ok(())
}

pub(crate) fn write(f: &mut impl Flash, addr: usize, bytes: &[u8]) -> Result<(), Error> {
    debug_assert_eq!(bytes.len() % 4, 0);
    for i in (0..bytes.len()).step_by(4) {
        let value = word(bytes, i);
        if value != u32::MAX {
            f.program_word(addr + i, value)?;
        }
    }
    if read(f, addr, bytes.len())? != bytes {
        return Err(Error::Flash);
    }
    Ok(())
}

fn committed(marker: u32) -> Result<bool, Error> {
    match marker {
        0 => Ok(true),
        u32::MAX => Ok(false),
        _ => Err(Error::Journal),
    }
}

// The two journal pages can disagree or one can be torn. Preserve both
// owner fields only as exclusions. Never grant authority from these bytes.
const OWNER: core::ops::Range<usize> = 16..48;
const EXCLUSIONS: usize = 64;

fn wipe_digest(keys: &[u8]) -> [u8; 32] {
    Sha256::new()
        .chain_update(b"W1D-WIPE1")
        .chain_update(keys)
        .finalize()
        .into()
}

/// None means no durable request. A damaged commit or incomplete erase
/// with the zero marker still present requires a new physical gesture.
pub(crate) fn wipe_keys(f: &impl Flash) -> Result<Option<&[u8]>, Error> {
    if !committed(word(read(f, WIPE, 4)?, 0))? {
        return Ok(None);
    }
    let (keys, check) = read(f, WIPE + 4, EXCLUSIONS + 32)?.split_at(EXCLUSIONS);
    if wipe_digest(keys) != check {
        return Err(Error::Journal);
    }
    Ok(Some(keys))
}

/// Only called with fresh physical authorization. Read both fields before
/// erasing anything, even if a commit word or checksum is inconsistent.
pub(crate) fn mark_wipe(f: &mut impl Flash) -> Result<(), Error> {
    let mut keys = [0xff; EXCLUSIONS];
    for (dest, addr) in keys.chunks_exact_mut(32).zip([JOURNAL, JOURNAL + PAGE]) {
        dest.copy_from_slice(read(f, addr + OWNER.start, dest.len())?);
    }
    clear(f, WIPE, USER_DATA)?;
    write(f, WIPE + 4, &keys)?;
    write(f, WIPE + 4 + EXCLUSIONS, &wipe_digest(&keys))?;
    write(f, WIPE, &0u32.to_le_bytes())?;
    if wipe_keys(f)? != Some(keys.as_slice()) {
        return Err(Error::Flash);
    }
    Ok(())
}

#[derive(Clone, Copy, Eq, PartialEq)]
pub(crate) enum Phase {
    Ready = 0,
    Staged = 1,
    Trying = 2,
}

#[derive(Clone, Copy)]
pub(crate) struct Journal {
    pub seq: u64,
    pub owner: [u8; 32],
    pub stable: Option<Slot>,
    pub version: u32,
    pub floor: u32,
    pub phase: Phase,
}

const MAGIC: &[u8; 8] = b"W1D-JNL1";
const COMMIT: usize = 96;

impl Journal {
    pub fn next_slot(&self) -> Slot {
        match self.stable {
            Some(Slot::A) => Slot::B,
            _ => Slot::A,
        }
    }

    fn page(seq: u64) -> usize {
        JOURNAL + if seq & 1 == 1 { 0 } else { PAGE }
    }

    fn load_page(f: &impl Flash, addr: usize) -> Result<Option<Self>, Error> {
        let buf = read(f, addr, COMMIT + 4)?;
        if !committed(word(buf, COMMIT))? {
            return Ok(None);
        }
        if &buf[..8] != MAGIC || Sha256::digest(&buf[..64])[..] != buf[64..COMMIT] {
            return Err(Error::Journal);
        }
        let seq = u64::from_le_bytes(buf[8..16].try_into().unwrap());
        let version = word(buf, 52);
        let floor = word(buf, 56);
        let stable = match word(buf, 48) {
            0 if version == 0 => None,
            1 if version > 0 => Some(Slot::A),
            2 if version > 0 => Some(Slot::B),
            _ => return Err(Error::Journal),
        };
        let phase = match word(buf, 60) {
            0 => Phase::Ready,
            1 if floor > version => Phase::Staged,
            2 if floor > version => Phase::Trying,
            _ => return Err(Error::Journal),
        };
        if seq == 0 || Self::page(seq) != addr || version > floor {
            return Err(Error::Journal);
        }
        Ok(Some(Self {
            seq,
            owner: buf[OWNER].try_into().unwrap(),
            stable,
            version,
            floor,
            phase,
        }))
    }

    pub fn load(f: &impl Flash) -> Result<Option<Self>, Error> {
        if wipe_keys(f)?.is_some() {
            return Err(Error::Wiping);
        }
        let a = Self::load_page(f, JOURNAL)?;
        let b = Self::load_page(f, JOURNAL + PAGE)?;
        match (a, b) {
            (Some(a), Some(b)) => {
                if a.seq.abs_diff(b.seq) != 1 || a.owner != b.owner {
                    return Err(Error::Journal);
                }
                Ok(Some(if a.seq > b.seq { a } else { b }))
            }
            (None, None) => {
                if !empty(read(f, Slot::A.start(), JOURNAL - Slot::A.start())?)
                    || !empty(read(f, USER_DATA, FLASH_SIZE - USER_DATA)?)
                {
                    return Err(Error::Journal);
                }
                Ok(None)
            }
            _ => Ok(a.or(b)),
        }
    }

    pub fn current(f: &impl Flash) -> Result<Self, Error> {
        Self::load(f)?.ok_or(Error::Unenrolled)
    }

    pub fn save(&self, f: &mut impl Flash) -> Result<(), Error> {
        let seq = self.seq.checked_add(1).ok_or(Error::Journal)?;
        let addr = Self::page(seq);
        let mut buf = [0; COMMIT];
        buf[..8].copy_from_slice(MAGIC);
        buf[8..16].copy_from_slice(&seq.to_le_bytes());
        buf[OWNER].copy_from_slice(&self.owner);
        let slot: u32 = match self.stable {
            None => 0,
            Some(Slot::A) => 1,
            Some(Slot::B) => 2,
        };
        buf[48..52].copy_from_slice(&slot.to_le_bytes());
        buf[52..56].copy_from_slice(&self.version.to_le_bytes());
        buf[56..60].copy_from_slice(&self.floor.to_le_bytes());
        buf[60..64].copy_from_slice(&(self.phase as u32).to_le_bytes());
        let digest = Sha256::digest(&buf[..64]);
        buf[64..].copy_from_slice(&digest);
        clear(f, addr, addr + PAGE)?;
        write(f, addr, &buf)?;
        write(f, addr + COMMIT, &0u32.to_le_bytes())
    }
}
