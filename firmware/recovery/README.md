# W1 D2 recovery core

This `no_std` Rust crate implements enrollment, signed installation, one trial boot, confirmation, rollback and physical reset. The default build uses no heap and forbids unsafe code. Implement [Flash](src/flash.rs) to supply memory-mapped reads, blocking page erase and aligned word writes. The `sim` feature supplies an in-memory model. The `signing` feature enables the [host signer](../cli/README.md).

**Simulation only.** The [loader programs flash write protection](../nvm/README.md#application-write-protection) in simulation. The board and physical isolation remain unverified. An adapter must keep recovery code, journals, wipe intent and signed slots out of application control. A privileged app that can write those regions or reconfigure reset could disable recovery. A signature identifies the owner's image and says nothing about how well it behaves.

## Loader contract

1. On every reset call `boot`. Honor only `Action::Boot` as permission to launch. Set VTOR to `slot.vectors()`, initialize the stack and enter the verified Thumb reset handler. Any error stays in the loader. In particular, a flash error requires restarting recovery and reading durable state again.
2. For `Enroll`, first require [local activation](#private-first-boot). For `ResumeWipe`, physical authorization is already durable. After authorization supply 32 fresh bytes from a trusted local cryptographic random source to `enroll`. Only the public key is persisted. After success show the seed locally as a one-time QR and clear the display and sensitive RAM before dispatch. Losing power between enrollment and scanning requires another physical wipe. **Anyone who copies that QR can sign images** until a physical wipe replaces the key. Never send the seed over the update channel.
3. In recovery ask for `next_slot` and `version_floor`. Link for that slot, sign a higher version and transfer the package. A lost connection restarts at byte zero. A fresh package never overwrites the confirmed slot.
4. Before trial dispatch the loader records that the candidate has spent its single attempt. The [test loader](../nrf/README.md#trial-watchdog) arms the nRF52840 watchdog before dispatch. A trusted health path calls `confirm` with that precise slot and version after startup succeeds. The next reset without confirmation selects the previous verified image, or returns to recovery if there was none. The attempt record alone cannot prove startup succeeded. The loader can still fail while protecting flash or arming the watchdog before any app instruction. A retained running watchdog blocks confirmation until reset. Entering physical recovery cancels the trial even with a matching report. Failed trials still consume their versions. Sign a new, higher version to retry.
5. The [D2 adapter](../nrf/src/recovery.rs) samples the keys after reset release. Hold only the middle button through reset to cancel an unconfirmed trial and bypass the app. Release all keys. Tap the middle button again to stay in recovery without wiping, or wait until the 15-second window expires. To **erase the watch**, press the two outer buttons together, hold both continuously for just over five seconds, then release both within that window. Wait for a fresh enrollment QR. The loader passes the measured duration to `Confirmation::from_hold` and uses the resulting token for `request_wipe`. There is no wipe command on the update link. These controls have only been exercised in simulation.

### Interrupted factory reset

A fresh physical confirmation copies both 32-byte public key fields from the journal pages, even if one record is corrupt. Those bytes can only **reject** a repeated candidate. They never authorize enrollment or dispatch. If neither copy survives, the loader cannot recognize a repeated key from that lost history. A qualified independent random source is essential.

The wipe page holds a 4-byte intent word, the two fields in page order, and a 32-byte SHA-256 checksum of ASCII `W1D-WIPE1` followed by those 64 bytes. The loader writes the zero intent word last. Before that point the existing journal still governs. A committed intent takes precedence over retained upload and confirmation commands and blocks all app dispatch. A partially programmed marker or a damaged committed record blocks automatic erasure too. Re-enter physical recovery and explicitly confirm another wipe. The checksum detects accidental damage. Hardware isolation is still required.

While a valid wipe is pending, `enroll` rejects either saved key before touching app or user data. A fresh candidate erases both slots, both journal pages and all modeled user data, then commits a new owner before clearing intent. This unshipped format replaces the earlier simulator record. Recreate old test fixtures from blank flash. Validate entropy, reset routing, key timing and flash behavior on silicon. Sensitive memory clearing, protected storage, watchdog isolation and BLE access control remain open.

## Private first boot

The D2 loader leaves blank storage untouched on incidental power. Hold the center key through reset release, release all keys, then hold the center key for a fresh full second after debounce and release it. This is separate from a wipe. Software cannot establish who pressed the buttons or that nobody saw the display. Keep the device out of public view.

Factory diagnostics must not enroll a watch. Before storing a new owner the simulated loader checks the crystal, clears the display, waits for the first inversion tick and rechecks write power. Startup failure leaves an unowned watch unclaimed or a committed wipe pending. Retry first activation with the original gesture. A pending wipe resumes on reset. Only after saving the owner does the loader send the QR pixels. A failure at this later stage requires a new physical wipe. The LCD is write-only, so successful transfers cannot prove that a code was visible. The [simulation](../device/handoff.py) checks an unpowered unit's modeled flash and both reset selections against the expected blank build. It rejects leftover data anywhere in flash, a missed QR and a completed wipe. The test reads simulated state only. Follow the [acceptance plan](../../studies/W1D/electrical/first-article.md#private-first-boot) for outstanding production and shipping requirements.

## Transfer paths

Use the [GATT receiver](../ble/README.md) for connection-bound authorization and ordered writes. It calls the same underlying [Session](src/transport.rs) used for local simulations. The local API on its own does not check freshness, offsets, timing, or power. Keep that API off the radio.

Authenticate before erasing the first page. Erase subsequent pages just before programming their first word, including a short padded final word. A partial transfer never erases the remainder of the slot. Bytes beyond the last touched page can retain old contents. Exclude that space from application access when implementing isolation. Only the exact signed length participates in verification. A factory wipe still clears the entire app and user areas.

Header and body fragments may share a packet. The last data fragment writes the final word with erased-byte padding, even if that word starts another page. Its acknowledgement leaves the old journal authoritative. An incomplete session is discarded on disconnect. Only explicit completion reads back the image, verifies it and commits a trial.

## Memory and package format

The model follows the [nRF52840 memory geometry](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/memory.html) and [NVMC programming constraints](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nvmc.html). All ranges below include both endpoints.

| Flash region | Purpose |
| --- | --- |
| 0x00000–0x3ffff | Reserved loader and services, untouched by updates and wipes |
| 0x40000–0x8ffff | Slot A, vector table at 0x40200 |
| 0x90000–0xdffff | Slot B, vector table at 0x90200 |
| 0xe0000–0xe1fff | Two alternating 4 KiB recovery journal pages |
| 0xe2000–0xe2fff | Wipe intent, two public key exclusions and checksum |
| 0xe3000–0xfffff | 116 KiB user data |

Each 320 KiB slot holds a 512-byte header followed by the exact binary, at most 327,168 bytes. Integer fields are unsigned little-endian. Version zero is reserved. Rebuild the app for the selected slot.

| Bytes | Field |
| --- | --- |
| 0–63 | Ed25519 signature over bytes 64–511 using [ed25519-dalek](https://docs.rs/ed25519-dalek/2.2.0/ed25519_dalek/) |
| 64–71 | ASCII `W1D-APP1` |
| 72–75 | Payload length in bytes |
| 76–79 | Version |
| 80–83 | Slot-specific vector table address |
| 84–115 | SHA-256 digest of the exact binary |
| 116–511 | Reserved, all zero |
| 512 onward | Binary beginning with initial SP and Thumb reset vector |

The loader verifies the signature with `verify_strict` and checks the digest at installation, dispatch and confirmation. The next journal entry is written on the older page. Sequence, state, public key, versions and SHA-256 checksum are read back before programming the commit word last. The checksum only detects accidental corruption. Protect that state against writes and rollback before relying on the version policy.

## Reproduce

Run from `firmware/`.

```sh
cargo test --locked --release -p w1-recovery -- --nocapture
cargo build --locked --release -p w1-recovery --target thumbv7em-none-eabihf
```

[Tests](src/tests.rs) simulate a cut at every erase and word-program boundary in seven short traces, including completion. They also stream a maximum-length image, reject malformed packages and exercise recovery after corruption. Additional tests damage one journal copy at a time and try every possible single-bit erase in one pending wipe record. These are selected fault patterns. Validate torn erases, partial words, repeated brownouts and wear on silicon.
