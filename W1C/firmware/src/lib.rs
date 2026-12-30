//! Simulation-only policy for a 128-byte signed header followed by a Thumb image.
//! Test control flags take priority over boot. This module never modifies flash.

#![no_std]
use ed25519_dalek::{Signature, VerifyingKey};
pub const BASE: u32 = 0x40000;
pub const HEADER: usize = 128;
pub const MAX: usize = 320 * 1024 - HEADER;
#[derive(Debug, PartialEq, Copy, Clone)]
#[repr(u32)]
pub enum Action {
    Recover = 1,
    Boot = 2,
    Reject = 3,
    ResumeWipe = 4,
    Wipe = 5,
    Enroll = 6,
    Rollback = 7,
}
pub fn decide(image: &[u8], owner: &[u8; 32], floor: u32, flags: u32) -> Action {
    if flags & 1 != 0 {
        return Action::ResumeWipe;
    }
    if flags & 2 != 0 {
        return Action::Wipe;
    }
    if flags & 4 != 0 {
        return Action::Recover;
    }
    if flags & 8 != 0 {
        return Action::Enroll;
    }
    if flags & 16 != 0 {
        return Action::Rollback;
    }
    if image.len() < HEADER + 8 || &image[64..72] != b"W1C-APP1" {
        return Action::Reject;
    }
    let read = |p: usize| u32::from_le_bytes(image[p..p + 4].try_into().unwrap());
    let n = read(72) as usize;
    if !(8..=MAX).contains(&n) || image.len() < HEADER + n || read(76) < floor || read(80) != BASE {
        return Action::Reject;
    }
    let sp = read(128);
    let pc = read(132);
    if sp <= 0x20000000
        || sp > 0x20040000
        || sp & 7 != 0
        || pc & 1 == 0
        || pc < BASE + 136
        || pc >= BASE + (HEADER + n) as u32
    {
        return Action::Reject;
    }
    let Ok(key) = VerifyingKey::from_bytes(owner) else {
        return Action::Reject;
    };
    let sig = Signature::from_bytes(image[..64].try_into().unwrap());
    if key.verify_strict(&image[64..128 + n], &sig).is_ok() {
        Action::Boot
    } else {
        Action::Reject
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use ed25519_dalek::{Signer, SigningKey};
    #[test]
    fn fixture_integrity() {
        let key = SigningKey::from_bytes(&[42; 32]);
        let owner = key.verifying_key().to_bytes();
        let mut b = [0u8; 156];
        b[64..72].copy_from_slice(b"W1C-APP1");
        for (p, v) in [
            (72, 28u32),
            (76, 7),
            (80, BASE),
            (128, 0x20040000),
            (132, BASE + 137),
        ] {
            b[p..p + 4].copy_from_slice(&v.to_le_bytes())
        }
        let s = key.sign(&b[64..]);
        b[..64].copy_from_slice(&s.to_bytes());
        assert_eq!(decide(&b, &owner, 7, 0), Action::Boot);
        for i in 0..b.len() {
            assert_eq!(decide(&b[..i], &owner, 7, 0), Action::Reject);
            for j in 0..8 {
                let mut x = b;
                x[i] ^= 1 << j;
                assert_eq!(decide(&x, &owner, 7, 0), Action::Reject)
            }
        }
        for i in 1..32 {
            assert_ne!(decide(&b, &owner, 7, i), Action::Boot)
        }
        assert_eq!(decide(&b, &owner, 8, 0), Action::Reject);
        assert_eq!(
            decide(
                &b,
                &SigningKey::from_bytes(&[12; 32]).verifying_key().to_bytes(),
                7,
                0
            ),
            Action::Reject
        );
    }
}
