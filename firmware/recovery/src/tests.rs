extern crate std;

use super::*;
use std::{vec, vec::Vec};

const KEY: [u8; 32] = [42; 32];
const NEW: [u8; 32] = [43; 32];

fn payload(slot: Slot, size: usize) -> Vec<u8> {
    let mut app = vec![0xa5; size];
    app[..4].copy_from_slice(&0x20040000u32.to_le_bytes());
    app[4..8].copy_from_slice(&(slot.vectors() + 9).to_le_bytes());
    app
}

fn package(seed: &[u8; 32], slot: Slot, version: u32, size: usize) -> Vec<u8> {
    let app = payload(slot, size);
    let mut bytes = sign_header(seed, slot, version, &app).unwrap().to_vec();
    bytes.extend_from_slice(&app);
    bytes
}

fn assert_boot(f: &mut SimFlash, slot: Slot, version: u32, trial: bool) {
    let expected = Boot {
        slot,
        version,
        sp: 0x20040000,
        pc: slot.vectors() + 9,
        trial,
    };
    assert_eq!(boot(f, false), Ok(Action::Boot(expected)));
}

fn blank() -> SimFlash {
    let mut f = SimFlash::default();
    assert_eq!(boot(&mut f, false), Ok(Action::Enroll));
    enroll(&mut f, &KEY).unwrap();
    f
}

fn stable() -> SimFlash {
    let mut f = blank();
    install(&mut f, &package(&KEY, Slot::A, 1, 15)).unwrap();
    assert_boot(&mut f, Slot::A, 1, true);
    confirm(&mut f, Slot::A, 1).unwrap();
    f
}

fn gesture() -> Confirmation {
    Confirmation::from_hold(true, 5000).unwrap()
}

#[test]
fn check_wire_format_and_vectors() {
    let image = package(&KEY, Slot::A, 1, 15);
    let public = owner(&KEY);
    assert_eq!(&image[64..72], b"W1D-APP1");
    assert_eq!(&image[72..84], &[15, 0, 0, 0, 1, 0, 0, 0, 0, 2, 4, 0]);
    assert_eq!(verify(&image, &public, Slot::A, 0).unwrap().version, 1);
    assert_eq!(verify(&image, &public, Slot::A, 1), Err(Error::Version));
    assert_eq!(verify(&image, &public, Slot::B, 0), Err(Error::Slot));
    assert_eq!(
        verify(&image, &owner(&NEW), Slot::A, 0),
        Err(Error::Signature)
    );
    for n in 0..image.len() {
        assert!(verify(&image[..n], &public, Slot::A, 0).is_err());
    }
    for i in 0..image.len() {
        let mut bad = image.clone();
        bad[i] ^= 0x80;
        assert!(verify(&bad, &public, Slot::A, 0).is_err());
    }
    for (offset, value) in [
        (0, 0x20000000u32),
        (0, 0x20040008),
        (0, 0x20000007),
        (4, 0x40207),
        (4, 0x40208),
        (4, 0x4020f),
        (4, 0x90209),
    ] {
        let mut bad = payload(Slot::A, 15);
        bad[offset..offset + 4].copy_from_slice(&value.to_le_bytes());
        assert_eq!(sign_header(&KEY, Slot::A, 1, &bad), Err(Error::Vector));
    }
    assert_eq!(sign_header(&KEY, Slot::A, 0, &image), Err(Error::Version));
    assert_eq!(sign_header(&KEY, Slot::A, 1, &[0; 9]), Err(Error::Length));
    assert_eq!(
        sign_header(&KEY, Slot::A, 1, &payload(Slot::A, MAX_PAYLOAD + 1)),
        Err(Error::Length)
    );
}

#[test]
fn authenticate_before_erasure_and_verify_before_trial() {
    let mut f = stable();
    let mut bad = package(&NEW, Slot::B, 2, 15);
    let snapshot = f.clone();
    assert_eq!(install(&mut f, &bad), Err(Error::Signature));
    bad[0] ^= 1;
    assert_eq!(install(&mut f, &bad), Err(Error::Signature));
    let mut bytes = package(&KEY, Slot::B, 2, 15);
    bytes.push(0);
    assert_eq!(install(&mut f, &bytes), Err(Error::Length));
    assert_eq!(f.bytes(), snapshot.bytes());
    bytes.pop();
    bytes[HEADER + 8] ^= 1;
    assert_eq!(install(&mut f, &bytes), Err(Error::Digest));
    assert_eq!(version_floor(&f), Ok(1));
    assert_boot(&mut f, Slot::A, 1, false);
}

#[test]
fn streaming_minimum_to_maximum() {
    let mut f = blank();
    for (i, (len, chunk)) in [(10, 1), (17, 7), (4181, 20), (MAX_PAYLOAD, 251)]
        .into_iter()
        .enumerate()
    {
        let slot = next_slot(&f).unwrap();
        let version = i as u32 + 1;
        let img = package(&KEY, slot, version, len);
        let mut partial = begin(&mut f, &img[..HEADER]).unwrap();
        partial.write(&img[HEADER..HEADER + 5]).unwrap();
        assert_eq!(partial.finish(), Err(Error::Length));
        assert_eq!(version_floor(&f), Ok(version - 1));
        let mut upload = begin(&mut f, &img[..HEADER]).unwrap();
        upload.write(&[]).unwrap();
        for piece in img[HEADER..].chunks(chunk) {
            upload.write(piece).unwrap();
        }
        assert_eq!(upload.write(&[0]), Err(Error::Length));
        upload.finish().unwrap();
        assert_eq!(next_slot(&f), Err(Error::Pending));
        assert_eq!(confirm(&mut f, slot, version), Err(Error::NoTrial));
        assert_boot(&mut f, slot, version, true);
        assert_eq!(confirm(&mut f, slot, version + 1), Err(Error::NoTrial));
        confirm(&mut f, slot, version).unwrap();
        assert_boot(&mut f, slot, version, false);
        assert_eq!(version_floor(&f), Ok(version));
    }
}

#[test]
fn failed_trial_cannot_repeat_or_advance_without_confirmation() {
    let mut f = stable();
    let b = package(&KEY, Slot::B, 7, 24);
    install(&mut f, &b).unwrap();
    assert_boot(&mut f, Slot::B, 7, true);
    assert_eq!(confirm(&mut f, Slot::A, 7), Err(Error::NoTrial));
    let mut restored = SimFlash::from_bytes(f.bytes()).unwrap();
    assert_boot(&mut restored, Slot::A, 1, false);
    assert_eq!(confirm(&mut restored, Slot::B, 7), Err(Error::NoTrial));
    assert_eq!(install(&mut restored, &b), Err(Error::Version));
    assert_eq!(next_slot(&restored), Ok(Slot::B));
    install(&mut restored, &package(&KEY, Slot::B, 8, 19)).unwrap();
    assert_eq!(boot(&mut restored, true), Ok(Action::Recover));
    assert_eq!(version_floor(&restored), Ok(8));
    assert_boot(&mut restored, Slot::A, 1, false);
}

#[test]
fn recheck_each_image_and_reject_corrupt_journal() {
    let mut f = stable();
    let b = package(&KEY, Slot::B, 2, 15);
    install(&mut f, &b).unwrap();
    let mut changed = f.clone();
    changed.0[Slot::B.start() + HEADER] ^= 1;
    assert_boot(&mut changed, Slot::A, 1, false);
    changed.0[Slot::A.start()] ^= 1;
    assert_eq!(boot(&mut changed, false), Ok(Action::Recover));
    assert_boot(&mut f, Slot::B, 2, true);
    f.0[Slot::B.start() + HEADER] ^= 1;
    assert_eq!(confirm(&mut f, Slot::B, 2), Err(Error::Digest));
    assert_boot(&mut f, Slot::A, 1, false);
    f.0[JOURNAL + 16] ^= 1;
    assert_eq!(boot(&mut f, false), Err(Error::Journal));
    assert_eq!(boot(&mut f, true), Ok(Action::Recover));
    request_wipe(&mut f, gesture()).unwrap();
    enroll(&mut f, &NEW).unwrap();
    assert_eq!(boot(&mut f, false), Ok(Action::Recover));
}

#[test]
fn physical_confirmation_revokes_owner_and_erases_user_data() {
    let mut f = stable();
    f.0[0x30000] = 0x12;
    f.0[USER_DATA] = 0;
    assert!(Confirmation::from_hold(false, 6000).is_none());
    assert!(Confirmation::from_hold(true, 4999).is_none());
    assert_eq!(enroll(&mut f, &NEW), Err(Error::AlreadyEnrolled));
    assert_eq!(boot(&mut f, true), Ok(Action::Recover));
    assert_boot(&mut f, Slot::A, 1, false);
    request_wipe(&mut f, gesture()).unwrap();
    assert_eq!(boot(&mut f, true), Ok(Action::ResumeWipe));
    assert_eq!(
        install(&mut f, &package(&KEY, Slot::B, 2, 11)),
        Err(Error::Wiping)
    );
    for key in [[0; 32], [0xff; 32], KEY] {
        assert_eq!(enroll(&mut f, &key), Err(Error::Seed));
    }
    enroll(&mut f, &NEW).unwrap();
    assert_eq!(f.0[0x30000], 0x12);
    assert!(f.0[Slot::A.start()..JOURNAL].iter().all(|b| *b == 255));
    assert!(f.0[WIPE..].iter().all(|b| *b == 255));
    assert!(!f.0.windows(32).any(|w| w == NEW));
    assert_eq!(
        install(&mut f, &package(&KEY, Slot::A, 1, 18)),
        Err(Error::Signature)
    );
    install(&mut f, &package(&NEW, Slot::A, 1, 18)).unwrap();
    assert_boot(&mut f, Slot::A, 1, true);
}

struct Cut {
    flash: SimFlash,
    remaining: usize,
}

impl Cut {
    fn step(&mut self) -> Result<(), Error> {
        self.remaining = self.remaining.checked_sub(1).ok_or(Error::Flash)?;
        Ok(())
    }
}

impl Flash for Cut {
    fn read(&self, addr: usize, len: usize) -> Result<&[u8], Error> {
        self.flash.read(addr, len)
    }

    fn erase_page(&mut self, addr: usize) -> Result<(), Error> {
        self.step()?;
        self.flash.erase_page(addr)
    }

    fn program_word(&mut self, addr: usize, word: u32) -> Result<(), Error> {
        self.step()?;
        self.flash.program_word(addr, word)
    }
}

fn every_cut(
    start: &SimFlash,
    run: impl Fn(&mut Cut) -> Result<(), Error>,
    reboot: impl Fn(&mut SimFlash, bool),
) -> usize {
    for operations in 0..1000 {
        let mut model = Cut {
            flash: start.clone(),
            remaining: operations,
        };
        let completed = match run(&mut model) {
            Ok(()) => true,
            Err(Error::Flash) => false,
            other => panic!("unexpected outcome {other:?} at cut {operations}"),
        };
        assert_eq!(model.remaining, 0);
        reboot(&mut model.flash, completed);
        if completed {
            return operations + 1;
        }
    }
    panic!("operation limit exceeded")
}

#[test]
fn power_cut_before_every_page_erase_and_word_program() {
    let initial = every_cut(
        &SimFlash::default(),
        |f| enroll(f, &KEY),
        |f, done| {
            assert_eq!(
                boot(f, false),
                Ok(if done {
                    Action::Recover
                } else {
                    Action::Enroll
                })
            );
        },
    );
    let mut a = stable();
    let b = package(&KEY, Slot::B, 2, 15);
    let upload = every_cut(
        &a,
        |f| install(f, &b),
        |f, done| {
            if done {
                assert_boot(f, Slot::B, 2, true);
            }
            assert_boot(f, Slot::A, 1, false);
        },
    );
    let mut staged = a.clone();
    install(&mut staged, &b).unwrap();
    let trial = every_cut(
        &staged,
        |f| boot(f, false).map(|_| ()),
        |f, done| {
            if !done {
                assert_boot(f, Slot::B, 2, true);
            }
            assert_boot(f, Slot::A, 1, false);
        },
    );
    assert_boot(&mut staged, Slot::B, 2, true);
    let commit = every_cut(
        &staged,
        |f| confirm(f, Slot::B, 2),
        |f, done| {
            if done {
                assert_boot(f, Slot::B, 2, false);
            } else {
                assert_boot(f, Slot::A, 1, false);
            }
        },
    );
    let rollback = every_cut(
        &staged,
        |f| boot(f, false).map(|_| ()),
        |f, _| {
            assert_boot(f, Slot::A, 1, false);
            assert_eq!(version_floor(f), Ok(2));
        },
    );
    a.0[USER_DATA] = 0;
    let intent = every_cut(
        &a,
        |f| request_wipe(f, gesture()),
        |f, done| {
            if done {
                assert_eq!(boot(f, false), Ok(Action::ResumeWipe));
            } else {
                assert_boot(f, Slot::A, 1, false);
            }
        },
    );
    request_wipe(&mut a, gesture()).unwrap();
    let wipe = every_cut(
        &a,
        |f| enroll(f, &NEW),
        |f, done| {
            if !done {
                assert_eq!(boot(f, false), Ok(Action::ResumeWipe));
                assert_eq!(next_slot(f), Err(Error::Wiping));
                enroll(f, &NEW).unwrap();
            }
            assert_eq!(boot(f, false), Ok(Action::Recover));
            assert_eq!(f.0[USER_DATA], 0xff);
            assert_eq!(Journal::current(f).unwrap().owner, owner(&NEW));
        },
    );
    std::println!("Power-cut boundaries: enrollment {initial}, upload {upload}, trial {trial}, confirm {commit}, rollback {rollback}, intent {intent}, wipe {wipe}");
}

#[test]
fn ordered_sessions_report_progress_and_never_commit_on_disconnect() {
    use transport::Session;

    let mut f = stable();
    let package = package(&KEY, Slot::B, 2, 45);
    let total = package.len() as u32;
    let mut rx = Session::new(&mut f);
    assert_eq!(rx.status(), [0; 9]);
    rx.write(&package[..511]).unwrap();
    assert_eq!(rx.status(), [0, 255, 1, 0, 0, 0, 0, 0, 0]);
    rx.write(&package[511..531]).unwrap();
    let status = rx.status();
    assert_eq!(status[0], 1);
    assert_eq!(&status[1..5], &531u32.to_le_bytes());
    assert_eq!(&status[5..], &total.to_le_bytes());
    rx.abort();
    assert_boot(&mut f, Slot::A, 1, false);

    let mut rx = Session::new(&mut f);
    rx.write(&package[..50]).unwrap();
    assert_eq!(rx.finish(), Err(Error::Length));
    let mut rx = Session::new(&mut f);
    rx.write(&package).unwrap();
    assert_eq!(rx.write(&[0]), Err(Error::Length));
    assert_eq!(rx.status()[0], 2);
    assert_eq!(rx.write(&[]), Err(Error::Length));
    assert_eq!(rx.finish(), Err(Error::Length));
    assert_boot(&mut f, Slot::A, 1, false);

    let mut rx = Session::new(&mut f);
    let mut bad = package.clone();
    bad[3] ^= 1;
    assert_eq!(rx.write(&bad), Err(Error::Signature));
    assert_eq!(rx.status()[0], 2);
    assert_eq!(rx.finish(), Err(Error::Signature));
    let mut rx = Session::new(&mut f);
    for chunk in package.chunks(20) {
        rx.write(chunk).unwrap();
    }
    rx.finish().unwrap();
    assert_boot(&mut f, Slot::B, 2, true);
}

#[test]
fn ambiguous_commit_words_neither_launch_nor_erase() {
    for marker in [WIPE, JOURNAL + 96, JOURNAL + PAGE + 96] {
        let mut f = stable();
        f.0[marker] ^= 1;
        let original = f.clone();
        assert_eq!(boot(&mut f, false), Err(Error::Journal));
        assert_eq!(boot(&mut f, true), Ok(Action::Recover));
        assert_eq!(enroll(&mut f, &NEW), Err(Error::Journal));
        assert_eq!(f.bytes(), original.bytes());
        request_wipe(&mut f, gesture()).unwrap();
        assert_eq!(boot(&mut f, false), Ok(Action::ResumeWipe));
        assert_eq!(enroll(&mut f, &KEY), Err(Error::Seed));
        enroll(&mut f, &NEW).unwrap();
        assert_eq!(boot(&mut f, false), Ok(Action::Recover));
    }
}

#[test]
fn a_damaged_journal_cannot_hide_the_other_owner_during_wipe() {
    let mut base = stable();
    base.0[USER_DATA] = 0;
    for page in [JOURNAL, JOURNAL + PAGE] {
        for offset in [0, 8, 16, 47, 64, 96] {
            let mut f = base.clone();
            f.0[page + offset] ^= 1;
            assert_eq!(boot(&mut f, false), Err(Error::Journal));
            assert_eq!(boot(&mut f, true), Ok(Action::Recover));
            request_wipe(&mut f, gesture()).unwrap();
            let pending = f.clone();
            assert_eq!(enroll(&mut f, &KEY), Err(Error::Seed));
            assert_eq!(pending.bytes(), f.bytes());
            assert_eq!(boot(&mut f, false), Ok(Action::ResumeWipe));
            enroll(&mut f, &NEW).unwrap();
            assert_eq!(f.0[USER_DATA], 0xff);
            assert_eq!(Journal::current(&f).unwrap().owner, owner(&NEW));
        }
    }
    // Neither raw field may authorize anything. Reject both candidates.
    base.0[JOURNAL + 16..JOURNAL + 48].copy_from_slice(&owner(&NEW));
    request_wipe(&mut base, gesture()).unwrap();
    for seed in [&KEY, &NEW] {
        assert_eq!(enroll(&mut base, seed), Err(Error::Seed));
    }
    enroll(&mut base, &[44; 32]).unwrap();
}

#[test]
fn partial_erase_of_wipe_record_cannot_trigger_another_automatic_wipe() {
    let mut pending = stable();
    assert_eq!(wipe_pending(&pending), Ok(false));
    request_wipe(&mut pending, gesture()).unwrap();
    assert_eq!(wipe_pending(&pending), Ok(true));
    let mut last = pending.clone();
    enroll(&mut last, &NEW).unwrap();
    assert_eq!(wipe_pending(&last), Ok(false));
    // Immediately before the last erase, the new journal is already
    // committed. Restore the original intent page to model this point.
    last.0[WIPE..USER_DATA].copy_from_slice(&pending.0[WIPE..USER_DATA]);
    assert_eq!(boot(&mut last, false), Ok(Action::ResumeWipe));
    // Try every single bit that can still rise during a page erase.
    let mut tested = 0;
    for addr in WIPE..WIPE + 100 {
        for bit in 0..8 {
            let mask = 1u8 << bit;
            if last.0[addr] & mask != 0 {
                continue;
            }
            let mut torn = last.clone();
            torn.0[addr] |= mask;
            assert_eq!(wipe_pending(&torn), Err(Error::Journal));
            assert_eq!(boot(&mut torn, false), Err(Error::Journal));
            assert_eq!(boot(&mut torn, true), Ok(Action::Recover));
            assert_eq!(enroll(&mut torn, &[44; 32]), Err(Error::Journal));
            torn.0[addr] ^= mask;
            assert_eq!(torn.bytes(), last.bytes());
            tested += 1;
        }
    }
    std::println!("Partial wipe erase: {tested} distinct single-bit faults held");
    // A new physical gesture can recover an interrupted final erase.
    last.0[WIPE + 4] ^= 1;
    request_wipe(&mut last, gesture()).unwrap();
    assert_eq!(enroll(&mut last, &NEW), Err(Error::Seed));
    enroll(&mut last, &[44; 32]).unwrap();
    assert_eq!(boot(&mut last, false), Ok(Action::Recover));
}

fn wire(challenge: [u8; 16], version: u32) -> Vec<u8> {
    let bytes = package(&KEY, Slot::A, version, 387);
    let signature = gatt::authorize(&KEY, &challenge, bytes[..HEADER].try_into().unwrap());
    [signature.as_slice(), &bytes].concat()
}

fn send(
    rx: &mut gatt::Receiver<'_, SimFlash>,
    bytes: &[u8],
    size: usize,
) -> Result<(), gatt::Reject> {
    for (i, data) in bytes.chunks(size).enumerate() {
        rx.write(
            &[&((i * size) as u32).to_le_bytes()[..], data].concat(),
            10_000 + i as u64,
            true,
        )?;
        assert_eq!(
            image::word(&rx.status(), 8) as usize,
            (i * size) + data.len()
        );
    }
    Ok(())
}

#[test]
fn gatt_split_challenge_signature_header_and_final_word() {
    for size in [1, 16, 63, 64, 197, 240] {
        let mut f = blank();
        let mut gate = gatt::Gate::default();
        let mut rx = gate.open(&mut f, [7; 16], 0).unwrap();
        assert_eq!(&rx.status()[..4], b"W1\x01a");
        let data = wire(rx.challenge(), 1);
        send(&mut rx, &data, size).unwrap();
        let finish = (data.len() as u32).to_le_bytes();
        rx.write(&finish, 20_000, true).unwrap();
        assert_eq!(rx.status()[12], 1);
        assert_eq!(rx.write(&finish, 20_000, true), Err(gatt::Reject::Closed));
        assert_boot(&mut f, Slot::A, 1, true);
    }
}

#[test]
fn gatt_replay_and_spliced_manifest_do_not_erase() {
    let mut f = blank();
    // Detect even an erase of the unconfirmed destination.
    f.program_word(Slot::A.start(), 0x12345678).unwrap();
    let original = f.clone();
    let mut gate = gatt::Gate::default();
    let mut bytes = wire([8; 16], 1);
    for (i, nonce) in [7, 8].into_iter().enumerate() {
        if i == 1 {
            bytes[64..].copy_from_slice(&wire([8; 16], 2)[64..]);
        }
        let mut rx = gate.open(&mut f, [nonce; 16], 10_000 * i as u64).unwrap();
        assert_eq!(
            send(&mut rx, &bytes, 16),
            Err(gatt::Reject::Recovery(Error::Signature))
        );
        assert_eq!(rx.status()[12], 2);
        assert_eq!(rx.write(&[0; 5], 20_000, true), Err(gatt::Reject::Closed));
        assert_eq!(f.bytes(), original.bytes());
    }
}

#[test]
fn gatt_requires_fresh_gate_correct_offsets_and_qualified_supply() {
    use gatt::Reject::*;
    let mut gate = gatt::Gate::default();
    let mut f = blank();
    assert!(matches!(gate.open(&mut f, [0; 16], 0), Err(Entropy)));
    assert!(matches!(gate.open(&mut f, [255; 16], 0), Err(Entropy)));
    for (i, (packet, elapsed, qualified, expected)) in [
        (vec![0; 3], 1, true, Frame),
        (vec![0; 245], 2, true, Frame),
        (vec![1, 0, 0, 0, 0], 0, true, Frame),
        (vec![0; 5], 1, false, Power),
        (vec![0; 5], 30_000, true, Closed),
        (vec![0; 4], 1, true, Recovery(Error::Length)),
    ]
    .into_iter()
    .enumerate()
    {
        let nonce = [i as u8 + 1; 16];
        let t = i as u64 * 40_000;
        let mut rx = gate.open(&mut f, nonce, t).unwrap();
        assert_eq!(rx.write(&packet, t + elapsed, qualified), Err(expected));
        assert!(matches!(gate.open(&mut f, [42; 16], t + 1), Err(Cooldown)));
        assert!(matches!(gate.open(&mut f, nonce, t + 30_001), Err(Entropy)));
    }
}

#[test]
fn gatt_never_commits_on_disconnect_or_low_power() {
    for disconnect in [true, false] {
        let mut f = blank();
        let mut gate = gatt::Gate::default();
        let data = wire([5; 16], 1);
        {
            let mut rx = gate.open(&mut f, [5; 16], 0).unwrap();
            send(&mut rx, &data, 16).unwrap();
            if !disconnect {
                assert_eq!(
                    rx.write(&(data.len() as u32).to_le_bytes(), 20_000, false),
                    Err(gatt::Reject::Power)
                );
            }
        }
        assert_eq!(boot(&mut f, false), Ok(Action::Recover));
        assert_eq!(version_floor(&f), Ok(0));
    }
}

#[test]
fn erase_only_pages_reached_even_across_a_partial_word() {
    for extra in [0, 1, 2, 3, 4, 5] {
        let mut f = stable();
        let base = Slot::B.start();
        f.0[base..base + SLOT_SIZE].fill(0x44);
        let data = package(&KEY, Slot::B, 2, PAGE - HEADER + extra);
        {
            let mut upload = begin(&mut f, &data[..HEADER]).unwrap();
            assert_eq!(upload.flash.0[base + PAGE], 0x44);
            upload.write(&data[HEADER..PAGE]).unwrap();
            assert_eq!(upload.flash.0[base + PAGE], 0x44);
            upload.write(&data[PAGE..]).unwrap();
            assert_eq!(upload.used, 0);
            assert_eq!(&upload.flash.0[base..base + data.len()], data.as_slice());
            assert_eq!(version_floor(upload.flash), Ok(1));
            upload.finish().unwrap();
        }
        let next = if extra == 0 { PAGE } else { PAGE * 2 };
        assert!(f.0[base + PAGE + extra..base + next]
            .iter()
            .all(|b| *b == 0xff));
        assert!(f.0[base + next..base + SLOT_SIZE]
            .iter()
            .all(|b| *b == 0x44));
        assert_boot(&mut f, Slot::B, 2, true);
        assert_boot(&mut f, Slot::A, 1, false);
    }
}

#[test]
fn a_cut_in_the_final_padded_word_cannot_publish_a_trial() {
    for extra in 1..=3 {
        let data = package(&KEY, Slot::B, 2, PAGE - HEADER + extra);
        for allowed in 0..=2 {
            let mut f = Cut {
                flash: stable(),
                remaining: usize::MAX,
            };
            let mut upload = begin(&mut f, &data[..HEADER]).unwrap();
            upload.write(&data[HEADER..PAGE]).unwrap();
            // Erase, padded word, then the journal page on finish.
            upload.flash.remaining = allowed;
            let result = upload.write(&data[PAGE..]);
            assert_eq!(result.is_ok(), allowed == 2);
            assert_eq!(upload.finish(), Err(Error::Flash));
            assert_eq!(version_floor(&f.flash), Ok(1));
            assert_boot(&mut f.flash, Slot::A, 1, false);
        }
    }
}

#[test]
fn dispatch_check_preserves_trial_and_skips_recovery() {
    let mut f = stable();
    install(&mut f, &package(&KEY, Slot::B, 2, 15)).unwrap();
    let staged = f.clone();
    assert_eq!(boot_if(&mut f, false, || false), Ok(Action::Recover));
    assert_eq!(f.bytes(), staged.bytes());
    assert_boot(&mut f, Slot::B, 2, true);
    // A failed clear on the fallback path must still retire the trial.
    assert_eq!(boot_if(&mut f, false, || false), Ok(Action::Recover));
    assert_eq!(confirm(&mut f, Slot::B, 2), Err(Error::NoTrial));
    assert_boot(&mut f, Slot::A, 1, false);
    let mut f = staged;
    let skip = || -> bool { panic!("no app dispatch") };
    assert_eq!(boot_if(&mut f, true, skip), Ok(Action::Recover));
    request_wipe(&mut f, gesture()).unwrap();
    assert_eq!(boot_if(&mut f, false, skip), Ok(Action::ResumeWipe));
}

#[test]
fn signed_clock_once_before_data() {
    let nonce = [7; 16];
    let valid = gatt::clock_frame(&KEY, &nonce, 86399).unwrap();
    assert!(gatt::clock_frame(&KEY, &nonce, 86400).is_err());
    let mut modified = valid;
    modified[4] ^= 1;
    for packet in [
        modified,
        gatt::clock_frame(&NEW, &nonce, 0).unwrap(),
        gatt::clock_frame(&KEY, &[8; 16], 0).unwrap(),
    ] {
        let mut flash = blank();
        let mut gate = gatt::Gate::default();
        let mut rx = gate.open(&mut flash, nonce, 0).unwrap();
        assert_eq!(
            rx.write(&packet, 1, true),
            Err(gatt::Reject::Recovery(Error::Signature))
        );
        assert_eq!(rx.time(), None);
        assert_eq!(rx.write(&valid, 2, true), Err(gatt::Reject::Closed));
    }
    for first in [valid.as_slice(), &[0; 5]] {
        let mut flash = blank();
        let mut gate = gatt::Gate::default();
        let mut rx = gate.open(&mut flash, nonce, 0).unwrap();
        rx.write(first, 1, true).unwrap();
        assert_eq!(rx.time(), (first.len() == 72).then_some(86399));
        assert_eq!(rx.write(&valid, 2, true), Err(gatt::Reject::Frame));
    }
}
