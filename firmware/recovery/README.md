# W1 D2 recovery core

This `no_std` Rust crate implements enrollment, signed installation, one trial boot, confirmation, rollback and physical reset. The default build uses no heap and forbids unsafe code. Implement [Flash](src/flash.rs) to supply memory-mapped reads, blocking page erase and aligned word writes. The `sim` feature supplies an in-memory model. The `signing` feature enables the [host signer](../cli/README.md).

**Simulation only.** The board and storage protections are unbuilt. An adapter must keep recovery code, journals, wipe intent and signed slots out of application control. A privileged app that can write those regions or reconfigure reset could disable recovery. A signature identifies the owner's image and says nothing about how well it behaves.

## Loader contract

1. On every reset call `boot`. Honor only `Action::Boot` as permission to launch. Set VTOR to `slot.vectors()`, initialize the stack and enter the verified Thumb reset handler. Any error stays in the loader. In particular, a flash error requires restarting recovery and reading durable state again.
2. For `Enroll` or `ResumeWipe` supply 32 fresh bytes from a trusted local cryptographic random source to `enroll`. Only the public key is persisted. After success show the seed locally as a one-time QR and clear the display and sensitive RAM before dispatch. Losing power between enrollment and scanning requires another physical wipe. **Anyone who copies that QR can sign images** until a physical wipe replaces the key. Never send the seed over the update channel.
3. In recovery ask for `next_slot` and `version_floor`. Link for that slot, sign a higher version and transfer the package. A lost connection restarts at byte zero. A fresh package never overwrites the confirmed slot.
4. Before trial dispatch the loader records that the candidate has spent its single attempt. Arm a watchdog. A trusted health path calls `confirm` with that precise slot and version after startup succeeds. The next reset without confirmation selects the previous verified image, or returns to recovery if there was none. Failed trials still consume their versions. Sign a new, higher version to retry.
5. Latch deliberate physical recovery entry at reset release. For example, sample a held user key after releasing the reset pin. This cancels an unconfirmed trial and bypasses the app. To wipe, separately require a new continuous hold of keys 1 and 3 for five seconds in recovery. Pass the measured duration to `Confirmation::from_hold` and the resulting token to `request_wipe`. Those inputs must come from a trusted adapter. The token guards API usage. Physical presence depends on that adapter.

An interrupted wipe blocks all dispatch once its intent word is durable. The previous owner remains active if the cut precedes that point. An ambiguous, partially programmed wipe or journal commit word blocks dispatch and automatic erasure. Re-enter physical recovery and explicitly confirm the wipe again. The next `enroll` erases both slots, the two journal pages and all modeled user data, then commits a new owner before clearing the intent. Actual random generation, key handling and zeroization, controls, flash protection, watchdog, BLE access control and MCU flash timing still require a hardware implementation and tests.

## Ordered transfer

Bind one [Session](src/transport.rs) to an authorized connection. Start at offset zero and pass only contiguous bytes via `write`. A 20-byte write may contain the tail of the 512-byte header and the first payload bytes. The receiver buffers the header and a partial word. It checks the signature, target and version before erasing the inactive slot. Apply backpressure while the flash adapter is busy. On disconnect, timeout or write error call `abort` or drop the session. Call `finish` explicitly and report its result before rebooting. The loader rereads the entire image from flash and verifies the digest and vectors before staging.

A future GATT status characteristic can return `status()` as nine bytes. Byte 0 is 0 for header, 1 for payload or 2 for failure. The next two little-endian u32 values count bytes received and total bytes including the header. The total stays zero until header verification. Counts describe stream progress, never a durable resume offset. A fully received image still needs a successful `finish`.

This adapter assumes reliable ordered delivery. It provides neither link authentication nor confidentiality. A captured header for an uncommitted update could trigger repeated erases. Require authenticated session establishment with freshness, rate limits, timeout, bounded connection ownership and a safe power check before exposing installation to radio traffic. Keep activation, confirmation and wipe under loader control.

## Memory and package format

The model follows the [nRF52840 memory geometry](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/memory.html) and [NVMC programming constraints](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nvmc.html). All ranges below include both endpoints.

| Flash region | Purpose |
| --- | --- |
| 0x00000–0x3ffff | Reserved loader and services, untouched by updates and wipes |
| 0x40000–0x8ffff | Slot A, vector table at 0x40200 |
| 0x90000–0xdffff | Slot B, vector table at 0x90200 |
| 0xe0000–0xe1fff | Two alternating 4 KiB recovery journal pages |
| 0xe2000–0xe2fff | Independent wipe intent and previous public key when available |
| 0xe3000–0xfffff | 116 KiB user data |

Each 320 KiB slot holds a 512-byte header followed by the exact binary, at most 327,168 bytes. Integer fields are unsigned little-endian. Version zero is reserved. Rebuild the app for the selected slot. Rev C images have a different format.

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

[Tests](src/tests.rs) simulate a cut at every erase and word-program boundary in seven short traces, including completion. They also stream a maximum-length image, reject malformed packages and exercise recovery after corruption. The model assumes atomic successful operations between cuts. It does not establish behavior under torn erases, partial words, repeated brownouts, wear, physical tampering or power loss on silicon.
