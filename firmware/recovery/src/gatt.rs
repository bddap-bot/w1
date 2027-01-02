//! Single-use, owner-authorized GATT writes. The radio adapter owns the
//! monotonic clock, entropy, physical recovery entry and measured power gate.
//! See the [transport guide](https://github.com/bddap-bot/w1/blob/main/firmware/ble/README.md).
use crate::{transport::Session, Error, Flash, Journal, Phase, Slot, HEADER};
use ed25519_dalek::{Signature, VerifyingKey};
use sha2::{Digest, Sha256};

/// Service advertised by the loader. Characteristic UUIDs replace the
/// first group’s final digit with 1 (nonce), 2 (status) and 3 (write).
pub const SERVICE: &str = "e78304a0-6724-4f1a-8c3d-257e6ac05694";

/// Derive the public connection challenge without publishing raw RNG bytes.
/// Each call needs an independent block, separate from any enrollment seed.
/// Repeating the input also repeats the challenge, including across resets.
pub fn challenge(entropy: &[u8; 32]) -> [u8; 16] {
    let digest = Sha256::new()
        .chain_update(b"W1D-CHALLENGE-1\0")
        .chain_update(entropy)
        .finalize();
    let mut out = [0; 16];
    out.copy_from_slice(&digest[..16]);
    out
}

fn transcript(challenge: &[u8; 16], header: &[u8; HEADER]) -> [u8; 32] {
    Sha256::new()
        .chain_update(b"W1D-GATT-1\0")
        .chain_update(challenge)
        .chain_update(header)
        .finalize()
        .into()
}

/// Host authorization for one connection and one signed image header.
/// The owner credential stays off the wire.
#[cfg(any(test, feature = "signing"))]
pub fn authorize(seed: &[u8; 32], challenge: &[u8; 16], header: &[u8; HEADER]) -> [u8; 64] {
    use ed25519_dalek::{Signer, SigningKey};
    SigningKey::from_bytes(seed)
        .sign(&transcript(challenge, header))
        .to_bytes()
}

fn clock_digest(nonce: &[u8; 16], seconds: u32) -> [u8; 32] {
    Sha256::new()
        .chain_update(b"W1D-TIME-1\0")
        .chain_update(nonce)
        .chain_update(seconds.to_le_bytes())
        .finalize()
        .into()
}

/// A single acknowledged write before the image, or on its own.
#[cfg(any(test, feature = "signing"))]
pub fn clock_frame(seed: &[u8; 32], nonce: &[u8; 16], seconds: u32) -> Result<[u8; 72], Error> {
    use ed25519_dalek::{Signer, SigningKey};
    if seconds >= 86400 {
        return Err(Error::Format);
    }
    let mut frame = [255; 72];
    frame[4..8].copy_from_slice(&seconds.to_le_bytes());
    let signature = SigningKey::from_bytes(seed).sign(&clock_digest(nonce, seconds));
    frame[8..].copy_from_slice(&signature.to_bytes());
    Ok(frame)
}

/// One gate per watch, retained across disconnects. A fresh unpredictable
/// challenge for every attempt, including after reboot, is mandatory.
#[derive(Default)]
pub struct Gate {
    after: u64,
    last: [u8; 16],
}

/// The radio adapter must terminate failed connections and discard all state.
#[derive(Debug, PartialEq, Eq)]
pub enum Reject {
    /// Not enough time between connection attempts.
    Cooldown,
    /// Invalid or repeated challenge supplied by platform.
    Entropy,
    /// Platform has not qualified supply for flash writes.
    Power,
    /// Timeout, non-monotonic platform time or closed connection.
    Closed,
    /// Packet size or absolute offset incorrect.
    Frame,
    /// The recovery engine refused the request.
    Recovery(Error),
}

impl From<Error> for Reject {
    fn from(e: Error) -> Self {
        Self::Recovery(e)
    }
}

impl Gate {
    /// Call only in the trusted loader. Keep one gate alive across connections.
    /// On disconnect or timeout, drop the receiver. Elapsed times are milliseconds.
    pub fn open<'a, F: Flash>(
        &'a mut self,
        flash: &'a mut F,
        challenge: [u8; 16],
        now: u64,
    ) -> Result<Receiver<'a, F>, Reject> {
        if now < self.after {
            return Err(Reject::Cooldown);
        }
        if challenge == [0; 16] || challenge == [255; 16] || self.last == challenge {
            return Err(Reject::Entropy);
        }
        let journal = Journal::current(flash)?;
        if journal.phase != Phase::Ready {
            return Err(Error::Pending.into());
        }
        self.after = now.saturating_add(10_000);
        self.last = challenge;
        let mut status = [0; 16];
        status[..3].copy_from_slice(b"W1\x01");
        status[3] = match journal.next_slot() {
            Slot::A => b'a',
            Slot::B => b'b',
        };
        status[4..8].copy_from_slice(&journal.floor.to_le_bytes());
        Ok(Receiver {
            stream: Some(Session::new(flash)),
            challenge,
            owner: journal.owner,
            time: None,
            proof: [0; 64],
            received: 0,
            first: now,
            last: now,
            status,
        })
    }
}

/// Receiver for exactly one connection and a single package. No heap.
/// Process acknowledged writes in order, outside the radio interrupt.
pub struct Receiver<'a, F> {
    stream: Option<Session<'a, F>>,
    challenge: [u8; 16],
    owner: [u8; 32],
    time: Option<u32>,
    proof: [u8; 64],
    received: usize,
    first: u64,
    last: u64,
    status: [u8; 16],
}

impl<F: Flash> Receiver<'_, F> {
    /// Read-only nonce characteristic.
    pub fn challenge(&self) -> [u8; 16] {
        self.challenge
    }

    /// Read-only status. Magic, slot, floor, accepted wire bytes and phase.
    pub fn status(&self) -> [u8; 16] {
        self.status
    }

    /// A platform timer must close idle links even if no more writes arrive.
    pub fn expired(&self, now: u64) -> bool {
        now < self.last || now - self.last >= 30_000 || now - self.first >= 900_000
    }

    /// Authenticated local seconds since midnight, latched once per link.
    pub fn time(&self) -> Option<u32> {
        self.time
    }

    /// Each write begins with the absolute little-endian u32 offset. Empty
    /// data requests final verification. A failed write poisons the transfer.
    /// Sample the power gate locally before each write, never from a peer.
    pub fn write(&mut self, packet: &[u8], now: u64, power_ok: bool) -> Result<(), Reject> {
        let mut stream = self.stream.take().ok_or(Reject::Closed)?;
        self.status[12] = 2;
        if self.expired(now) {
            return Err(Reject::Closed);
        }
        if !power_ok {
            return Err(Reject::Power);
        }
        if packet.len() == 72 && packet[..4] == [255; 4] {
            let seconds = crate::image::word(packet, 4);
            if self.received != 0 || self.time.is_some() || seconds >= 86400 {
                return Err(Reject::Frame);
            }
            let key = VerifyingKey::from_bytes(&self.owner).map_err(|_| Error::Signature)?;
            key.verify_strict(
                &clock_digest(&self.challenge, seconds),
                &Signature::from_bytes(packet[8..].try_into().unwrap()),
            )
            .map_err(|_| Error::Signature)?;
            self.time = Some(seconds);
            self.last = now;
            self.status[12] = 0;
            self.stream = Some(stream);
            return Ok(());
        }
        if !(4..=244).contains(&packet.len()) || packet[..4] != (self.received as u32).to_le_bytes()
        {
            return Err(Reject::Frame);
        }
        let mut data = &packet[4..];
        if data.is_empty() {
            stream.finish()?;
            self.status[12] = 1;
            return Ok(());
        }
        if self.received < 64 {
            let n = data.len().min(64 - self.received);
            self.proof[self.received..self.received + n].copy_from_slice(&data[..n]);
            data = &data[n..];
        }
        if !data.is_empty() {
            stream.write_if(data, |flash, header| {
                let owner = Journal::current(flash)?.owner;
                let key = VerifyingKey::from_bytes(&owner).map_err(|_| Error::Signature)?;
                key.verify_strict(
                    &transcript(&self.challenge, header),
                    &Signature::from_bytes(&self.proof),
                )
                .map_err(|_| Error::Signature)
            })?;
        }
        self.last = now;
        self.received += packet.len() - 4;
        self.status[8..12].copy_from_slice(&(self.received as u32).to_le_bytes());
        self.status[12] = 0;
        self.stream = Some(stream);
        Ok(())
    }
}
