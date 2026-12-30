use ed25519_dalek::{Signature, SigningKey, VerifyingKey};
use sha2::{Digest, Sha256};

use crate::{Error, Slot};

/// The vector table begins here, aligned for VTOR.
pub const HEADER: usize = 512;
/// Largest linked app binary that fits an image.
pub const MAX_PAYLOAD: usize = crate::SLOT_SIZE - HEADER;
const MAGIC: &[u8; 8] = b"W1D-APP1";

/// The reset handler is a Thumb address. Only `boot` decides trial status.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct Boot {
    /// Application location.
    pub slot: Slot,
    /// Positive signed image version.
    pub version: u32,
    /// Initial eight-byte-aligned stack pointer.
    pub sp: u32,
    /// Thumb entry point with bit zero set.
    pub pc: u32,
    /// A watchdog and explicit health confirmation are required.
    pub trial: bool,
}

pub(crate) fn word(bytes: &[u8], offset: usize) -> u32 {
    u32::from_le_bytes(bytes[offset..offset + 4].try_into().unwrap())
}

fn vectors(payload: &[u8], slot: Slot, version: u32) -> Result<Boot, Error> {
    if !(10..=MAX_PAYLOAD).contains(&payload.len()) {
        return Err(Error::Length);
    }
    let sp = word(payload, 0);
    let pc = word(payload, 4);
    let base = slot.vectors();
    if sp <= 0x20000000
        || sp > 0x20040000
        || sp & 7 != 0
        || pc & 1 == 0
        || pc < base + 9
        || pc >= base + payload.len() as u32
    {
        return Err(Error::Vector);
    }
    Ok(Boot {
        slot,
        version,
        sp,
        pc,
        trial: false,
    })
}

/// Derive the only key material persisted by the loader.
pub fn owner(seed: &[u8; 32]) -> [u8; 32] {
    SigningKey::from_bytes(seed).verifying_key().to_bytes()
}

/// Host-side signer. Concatenate this header and the original, unpadded binary.
#[cfg(any(test, feature = "signing"))]
pub fn sign_header(
    seed: &[u8; 32],
    slot: Slot,
    version: u32,
    payload: &[u8],
) -> Result<[u8; HEADER], Error> {
    use ed25519_dalek::Signer;

    if version == 0 {
        return Err(Error::Version);
    }
    vectors(payload, slot, version)?;
    let mut h = [0; HEADER];
    h[64..72].copy_from_slice(MAGIC);
    h[72..76].copy_from_slice(&(payload.len() as u32).to_le_bytes());
    h[76..80].copy_from_slice(&version.to_le_bytes());
    h[80..84].copy_from_slice(&slot.vectors().to_le_bytes());
    h[84..116].copy_from_slice(&Sha256::digest(payload));
    let signature = SigningKey::from_bytes(seed).sign(&h[64..]);
    h[..64].copy_from_slice(&signature.to_bytes());
    Ok(h)
}

pub(crate) fn payload_len(header: &[u8]) -> Result<usize, Error> {
    if header.len() != HEADER {
        return Err(Error::Length);
    }
    let len = word(header, 72) as usize;
    if !(10..=MAX_PAYLOAD).contains(&len) {
        return Err(Error::Length);
    }
    Ok(len)
}

/// Unauthenticated metadata for display. Never use these fields for dispatch.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub struct ImageInfo {
    /// Application location.
    pub slot: Slot,
    /// Positive signed image version.
    pub version: u32,
    /// Number of bytes after the header.
    pub payload_len: usize,
}

fn parse(header: &[u8]) -> Result<ImageInfo, Error> {
    let payload_len = payload_len(header)?;
    if &header[64..72] != MAGIC || header[116..].iter().any(|b| *b != 0) {
        return Err(Error::Format);
    }
    let version = word(header, 76);
    if version == 0 {
        return Err(Error::Version);
    }
    let slot = [Slot::A, Slot::B]
        .into_iter()
        .find(|s| s.vectors() == word(header, 80))
        .ok_or(Error::Slot)?;
    Ok(ImageInfo {
        slot,
        version,
        payload_len,
    })
}

/// Read the declared target, length and version without verifying the signature.
pub fn inspect(image: &[u8]) -> Result<ImageInfo, Error> {
    let info = parse(image.get(..HEADER).ok_or(Error::Length)?)?;
    if image.len() != HEADER + info.payload_len {
        return Err(Error::Length);
    }
    Ok(info)
}

pub(crate) fn authenticate(
    header: &[u8],
    owner: &[u8; 32],
    slot: Slot,
    floor: u32,
) -> Result<usize, Error> {
    let info = parse(header)?;
    if info.version <= floor {
        return Err(Error::Version);
    }
    if info.slot != slot {
        return Err(Error::Slot);
    }
    let key = VerifyingKey::from_bytes(owner).map_err(|_| Error::Signature)?;
    let signature = Signature::from_bytes(header[..64].try_into().unwrap());
    key.verify_strict(&header[64..], &signature)
        .map_err(|_| Error::Signature)?;
    Ok(info.payload_len)
}

/// Verify exactly one D2 package, requiring a version strictly above `version_floor`.
/// A successful result alone does not authorize a jump. Use [crate::boot] for that.
pub fn verify(
    image: &[u8],
    owner: &[u8; 32],
    slot: Slot,
    version_floor: u32,
) -> Result<Boot, Error> {
    let h = image.get(..HEADER).ok_or(Error::Length)?;
    let len = authenticate(h, owner, slot, version_floor)?;
    let payload = &image[HEADER..];
    if payload.len() != len {
        return Err(Error::Length);
    }
    if Sha256::digest(payload)[..] != h[84..116] {
        return Err(Error::Digest);
    }
    vectors(payload, slot, word(h, 76))
}
