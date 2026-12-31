//! D2 recovery core. The hardware adapter must protect loader state, obtain
//! physical inputs and entropy and run the watchdog. See the crate README.
#![no_std]
#![forbid(unsafe_code)]
#![deny(missing_docs)]

mod flash;
pub mod gatt;
mod image;
#[cfg(any(test, feature = "sim"))]
mod sim;
pub mod transport;

pub use flash::Flash;
use flash::{clear, mark_wipe, read, wipe_keys, write, Journal, Phase};
#[cfg(any(test, feature = "signing"))]
pub use image::sign_header;
pub use image::{inspect, owner, verify, Boot, ImageInfo, HEADER, MAX_PAYLOAD};
#[cfg(any(test, feature = "sim"))]
pub use sim::SimFlash;

/// Total modeled nRF52840 flash bytes.
pub const FLASH_SIZE: usize = 1024 * 1024;
/// Flash erase granularity in bytes.
pub const PAGE: usize = 4096;
/// Package capacity of each execute-in-place slot, including header.
pub const SLOT_SIZE: usize = 320 * 1024;
/// Start of two alternating journal pages.
pub const JOURNAL: usize = 0xe0000;
/// Durable wipe marker on its own erase page.
pub const WIPE: usize = JOURNAL + 2 * PAGE;
/// Start of app storage erased by factory reset.
pub const USER_DATA: usize = WIPE + PAGE;

/// An independently linked, executable application region.
#[derive(Debug, Eq, PartialEq, Clone, Copy)]
pub enum Slot {
    /// Lower slot, chosen first.
    A,
    /// Upper slot.
    B,
}

impl Slot {
    /// Flash offset of the signed header.
    pub const fn start(self) -> usize {
        match self {
            Slot::A => 0x40000,
            Slot::B => 0x90000,
        }
    }

    /// Absolute vector table address for linking and VTOR.
    pub const fn vectors(self) -> u32 {
        (self.start() + HEADER) as u32
    }
}

/// Reasons to refuse a request. No error authorizes an app jump.
#[derive(Debug, Eq, PartialEq, Clone, Copy)]
pub enum Error {
    /// Flash access failed or readback differed.
    Flash,
    /// Inconsistent or corrupt durable state.
    Journal,
    /// The device must finish its wipe.
    Wiping,
    /// Enroll an owner before installing.
    Unenrolled,
    /// Replacing the owner requires a physical reset.
    AlreadyEnrolled,
    /// Seed rejected as invalid or reused.
    Seed,
    /// Another trial still needs resolution.
    Pending,
    /// Confirmation did not match the active trial.
    NoTrial,
    /// The signature or public key is invalid.
    Signature,
    /// Payload does not match the signed digest.
    Digest,
    /// Header tag or reserved bytes are invalid.
    Format,
    /// Wrong slot or unsupported vector address.
    Slot,
    /// Truncated, oversized or incomplete image.
    Length,
    /// Invalid initial SP or reset handler.
    Vector,
    /// Version does not satisfy boot or upload policy.
    Version,
}

impl core::fmt::Display for Error {
    fn fmt(&self, fmt: &mut core::fmt::Formatter<'_>) -> core::fmt::Result {
        fmt.write_str(match self {
            Error::Flash => "flash operation or readback failed",
            Error::Journal => "invalid recovery journal",
            Error::Wiping => "factory reset must finish first",
            Error::Unenrolled => "no owner enrolled",
            Error::AlreadyEnrolled => "physical wipe required to replace the owner",
            Error::Seed => "invalid or reused enrollment seed",
            Error::Pending => "another trial is pending",
            Error::NoTrial => "no matching trial to confirm",
            Error::Signature => "signature does not match the supplied owner key",
            Error::Digest => "payload differs from the signed image digest",
            Error::Format => "invalid W1D-APP1 header",
            Error::Slot => "wrong application slot",
            Error::Length => "invalid or incomplete image length",
            Error::Vector => "invalid initial stack or reset vector for this slot",
            Error::Version => "version must exceed the current floor",
        })
    }
}

impl core::error::Error for Error {}

/// Loader decision after one reset.
#[derive(Debug, Eq, PartialEq, Clone, Copy)]
pub enum Action {
    /// Blank board. Generate a fresh seed locally.
    Enroll,
    /// The wipe is irrevocable. Resume with a fresh seed.
    ResumeWipe,
    /// Stay in the loader, accepting signed updates or physical reset.
    Recover,
    /// Launch exactly this verified app, arming a watchdog for trials.
    Boot(Boot),
}

/// Evidence of an independent, sustained gesture *inside* physical recovery.
/// The trusted input adapter must supply measured values, never radio messages.
pub struct Confirmation(());

impl Confirmation {
    /// Require a latched physical recovery entry followed by a distinct five-second hold.
    pub fn from_hold(physical_recovery: bool, keys_1_and_3_ms: u32) -> Option<Self> {
        (physical_recovery && keys_1_and_3_ms >= 5000).then_some(Self(()))
    }
}

/// Check for committed physical authorization before handling a link request.
/// A damaged record requires a new physical gesture and returns an error.
pub fn wipe_pending(f: &impl Flash) -> Result<bool, Error> {
    Ok(wipe_keys(f)?.is_some())
}

/// Commit the destructive intent before touching any app, data or journal page.
/// Once committed, only a complete wipe and new enrollment clear the intent.
pub fn request_wipe(f: &mut impl Flash, _: Confirmation) -> Result<(), Error> {
    match wipe_keys(f) {
        Ok(Some(_)) => Ok(()),
        Ok(None) | Err(Error::Journal) => mark_wipe(f),
        Err(e) => Err(e),
    }
}

/// Accept a seed from a trusted, local CSPRNG. On success the caller displays it
/// once as a QR and erases its RAM copy before any application runs. This code
/// only persists the public key. A power cut before display needs another wipe.
pub fn enroll(f: &mut impl Flash, fresh_seed: &[u8; 32]) -> Result<(), Error> {
    if *fresh_seed == [0; 32] || *fresh_seed == [0xff; 32] {
        return Err(Error::Seed);
    }
    let owner = owner(fresh_seed);
    let wipe = wipe_keys(f)?;
    let pending = wipe.is_some();
    if let Some(keys) = wipe {
        if keys.chunks_exact(32).any(|key| key == owner) {
            return Err(Error::Seed);
        }
        clear(f, Slot::A.start(), WIPE)?;
        clear(f, USER_DATA, FLASH_SIZE)?;
    } else if Journal::load(f)?.is_some() {
        return Err(Error::AlreadyEnrolled);
    }
    Journal {
        seq: 0,
        owner,
        stable: None,
        version: 0,
        floor: 0,
        phase: Phase::Ready,
    }
    .save(f)?;
    if pending {
        clear(f, WIPE, USER_DATA)?;
    }
    Ok(())
}

/// Slot for a new upload. A pending trial must resolve first.
pub fn next_slot(f: &impl Flash) -> Result<Slot, Error> {
    let j = Journal::current(f)?;
    if j.phase != Phase::Ready {
        return Err(Error::Pending);
    }
    Ok(j.next_slot())
}

/// The next upload must exceed this even if the last trial failed.
pub fn version_floor(f: &impl Flash) -> Result<u32, Error> {
    Ok(Journal::current(f)?.floor)
}

fn stored(f: &impl Flash, j: &Journal, slot: Slot, version: u32) -> Result<Boot, Error> {
    let addr = slot.start();
    let len = image::payload_len(read(f, addr, HEADER)?)?;
    let image = read(f, addr, HEADER + len)?;
    let app = verify(image, &j.owner, slot, 0)?;
    if app.version != version {
        return Err(Error::Version);
    }
    Ok(app)
}

/// Run on every reset. Neither a failed check nor a flash error grants dispatch.
/// A failed trial rolls back on the next reset without requiring app cooperation.
/// Physical recovery cancels an unconfirmed trial. Latch a deliberate control
/// at reset release. The chip cannot sample keys while nRESET is asserted.
pub fn boot(f: &mut impl Flash, physical_recovery: bool) -> Result<Action, Error> {
    boot_if(f, physical_recovery, || true)
}

/// As in [`boot`], with a final board check before dispatch. Called only for
/// a verified app. A refusal selects recovery without spending a staged
/// trial. Rollback of a previous attempt still takes effect.
pub fn boot_if(
    f: &mut impl Flash,
    physical_recovery: bool,
    prepare: impl FnOnce() -> bool,
) -> Result<Action, Error> {
    let mut j = match Journal::load(f) {
        Err(Error::Wiping) => return Ok(Action::ResumeWipe),
        Ok(Some(j)) => j,
        Ok(None) => return Ok(Action::Enroll),
        Err(Error::Journal) if physical_recovery => return Ok(Action::Recover),
        Err(e) => return Err(e),
    };
    if !physical_recovery && j.phase == Phase::Staged {
        match stored(f, &j, j.next_slot(), j.floor) {
            Ok(mut app) => {
                if !prepare() {
                    return Ok(Action::Recover);
                }
                j.phase = Phase::Trying;
                j.save(f)?;
                app.trial = true;
                return Ok(Action::Boot(app));
            }
            Err(Error::Flash) => return Err(Error::Flash),
            Err(_) => {}
        }
    }
    if j.phase != Phase::Ready {
        j.phase = Phase::Ready;
        j.save(f)?;
    }
    if physical_recovery {
        return Ok(Action::Recover);
    }
    let Some(slot) = j.stable else {
        return Ok(Action::Recover);
    };
    match stored(f, &j, slot, j.version) {
        Ok(app) => Ok(if prepare() {
            Action::Boot(app)
        } else {
            Action::Recover
        }),
        Err(Error::Flash) => Err(Error::Flash),
        Err(_) => Ok(Action::Recover),
    }
}

/// Accept a health report only for the exact outstanding trial.
pub fn confirm(f: &mut impl Flash, slot: Slot, version: u32) -> Result<(), Error> {
    let mut j = Journal::current(f)?;
    if j.phase != Phase::Trying || j.next_slot() != slot || j.floor != version {
        return Err(Error::NoTrial);
    }
    stored(f, &j, slot, version)?;
    j.stable = Some(slot);
    j.version = version;
    j.phase = Phase::Ready;
    j.save(f)
}

/// An ordered transfer into the inactive slot. Dropping the upload leaves the
/// confirmed image untouched. Restart an interrupted transfer with `begin`.
#[must_use]
pub struct Upload<'f, F> {
    flash: &'f mut F,
    journal: Journal,
    addr: usize,
    remaining: usize,
    pending: [u8; 4],
    used: usize,
    failed: bool,
}

/// Authenticate the manifest before the first erase. The transport must also
/// rate-limit access and prevent replay of interrupted upload requests.
pub fn begin<'f, F: Flash>(f: &'f mut F, header: &[u8]) -> Result<Upload<'f, F>, Error> {
    let mut journal = Journal::current(f)?;
    if journal.phase != Phase::Ready {
        return Err(Error::Pending);
    }
    let slot = journal.next_slot();
    let remaining = image::authenticate(header, &journal.owner, slot, journal.floor)?;
    journal.floor = image::word(header, 76);
    let start = slot.start();
    clear(f, start, start + PAGE)?;
    write(f, start, header)?;
    Ok(Upload {
        flash: f,
        journal,
        addr: start + HEADER,
        remaining,
        pending: [0xff; 4],
        used: 0,
        failed: false,
    })
}

impl<F: Flash> Upload<'_, F> {
    fn flush(&mut self) -> Result<(), Error> {
        let result = if self.addr % PAGE == 0 {
            clear(self.flash, self.addr, self.addr + PAGE)
        } else {
            Ok(())
        };
        if let Err(e) = result.and_then(|_| write(self.flash, self.addr, &self.pending)) {
            self.failed = true;
            return Err(e);
        }
        self.addr += 4;
        self.pending = [0xff; 4];
        self.used = 0;
        Ok(())
    }

    /// Append the next contiguous payload fragment. Arbitrary chunk sizes are
    /// accepted. Only a partial flash word is buffered between calls.
    pub fn write(&mut self, chunk: &[u8]) -> Result<(), Error> {
        if self.failed {
            return Err(Error::Flash);
        }
        if chunk.len() > self.remaining {
            return Err(Error::Length);
        }
        for &byte in chunk {
            self.pending[self.used] = byte;
            self.used += 1;
            if self.used == 4 {
                self.flush()?;
            }
        }
        self.remaining -= chunk.len();
        // Finish the inactive slot under this fragment's power admission.
        // A 1..3 byte tail can itself start a new erase page. Never defer
        // that erase to the request that also has to rotate the journal.
        if self.remaining == 0 && self.used != 0 {
            self.flush()?;
        }
        Ok(())
    }

    /// Read back and authenticate the whole image before publishing a trial.
    pub fn finish(self) -> Result<(), Error> {
        if self.failed {
            return Err(Error::Flash);
        }
        if self.remaining != 0 || self.used != 0 {
            return Err(Error::Length);
        }
        let mut j = self.journal;
        stored(self.flash, &j, j.next_slot(), j.floor)?;
        j.phase = Phase::Staged;
        j.save(self.flash)
    }
}

/// Convenience wrapper for hosts with an entire image in memory.
pub fn install(f: &mut impl Flash, image: &[u8]) -> Result<(), Error> {
    let header = image.get(..HEADER).ok_or(Error::Length)?;
    if image.len() != HEADER + image::payload_len(header)? {
        return Err(Error::Length);
    }
    let mut upload = begin(f, header)?;
    upload.write(&image[HEADER..])?;
    upload.finish()
}

#[cfg(test)]
mod tests;
