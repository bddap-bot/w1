# Recovery upload over BLE

**Development protocol.** The desktop client, signer, and embedded GATT write handler are implemented. The radio stack, connection callbacks and power measurement are still missing from the watch. No wireless transfer has been demonstrated. The [Renode test](../device/run.py) feeds the same framed writes into the Cortex-M4 recovery image via a mailbox.

## Host

Run `make simulate` at the repository root to exercise both ends without Bluetooth, including acknowledged-write client tests and real Thumb execution. Use Python 3.12. The optional [Bleak client](https://bleak.readthedocs.io/en/latest/api/client.html) sends a package when connected to a compatible development endpoint. From `firmware/` with a private test credential on stdin and binaries linked for both slots, the interface is

```sh
cargo build --release --locked -p w1
python3 -m pip install bleak==3.1.0
python3 ble/upload.py 12 path/to/a.bin path/to/b.bin < private-test-credential
```

The uploader looks for the recovery service, requires a unique match or an explicit `--device`, reads the inactive slot and checks your chosen version against the reported floor. The Rust tool checks the vectors, builds the package and signs the connection authorization locally. Keep credentials out of process arguments and the checkout. This prototype cannot guarantee memory erasure. The client does not request pairing. OS permissions and the eventual device security configuration still apply.

Default to 20-byte acknowledged writes. Increase `--write-size` only after validating both ends and ATT capacity. **100% sent** counts payload and authentication bytes. A separate final write asks the loader to stage the trial. The client never retries that request. If the final write or receipt fails or you interrupt the client while either is pending, the CLI reports the slot and version as uncertain and exits with status 3. Check the watch before retrying. A separate disconnect warning preserves the original outcome, including a receipt already received. An earlier disconnect cannot stage the trial. Reconnect and start at byte zero with a fresh nonce. The owner must confirm the trial through the trusted local path.

## Test the client against the loader

After `make arm`, run `python3 firmware/device/interactive.py` from the project root. The test scans the simulated LCD and uses the ordinary uploader. The simulator pauses the Cortex-M4 after each receiver step. A mailbox supplies the characteristic values and transports each write. The client gets its inactive slot, version floor, challenge and receipt from the embedded receiver. Losing the last acknowledgement or cancelling the client after the final write leaves the client uncertain even when a trial is already staged. The test boots both trials and checks rollback after each unconfirmed reset.

All test credentials are public fixtures. The simulator supplies time, power, RNG peripheral responses and reset events. The embedded loader derives each challenge. The test independently calculates the expected bytes and checks that a proof from a different boot with a different stream fails before any flash erase. This test has no radio, pairing, camera optics or physical power detection.

## Bind the service

Expose the service only from trusted recovery. A single [Gate](../recovery/src/gatt.rs) persists across connections. On each accepted connection create a new 16-byte challenge from a trusted local CSPRNG. Pass that challenge and monotonic milliseconds to `open`. Never reuse challenges across resets. Reject other connections while a receiver exists, and discard it on disconnect, error, timeout or loss of power qualification.

The simulator handles one connection per boot. It uses the first 16 bytes of SHA-256 over ASCII `W1D-CHALLENGE-1`, one zero byte and a new 32-byte block from the RNG adapter. These inputs are separate from enrollment. A repeated RNG stream after reset would repeat the challenge. Verify the hardware entropy source and radio coexistence before relying on this path.

The service UUID is `e78304a0-6724-4f1a-8c3d-257e6ac05694`. Replace the last digit of the first group with 1, 2 or 3 for the corresponding characteristic.

| Digit | Operation | Value |
| --- | --- | --- |
| 1 | Read | 16-byte challenge |
| 2 | Read | ASCII W1, protocol byte 1, ASCII a or b, initial version floor and accepted stream bytes as two little-endian u32s, phase byte, three zeros |
| 3 | Write with response | Little-endian u32 byte offset followed by 0–240 data bytes. A four-byte final request commits the complete transfer |

Phase 0 accepts data. Phase 1 means the watch has verified flash and staged a trial. Phase 2 ends an unsuccessful attempt. The offset counts the 64-byte proof, 512-byte signed header and payload. For each packet validate power locally, call `write` and acknowledge only on success. Service `expired` from a timer. Limits are one attempt per 10 seconds, 30 seconds idle and 15 minutes overall. Release the final receipt before rebooting.

The proof is an Ed25519 signature over SHA-256 of ASCII `W1D-GATT-1`, a single zero byte, challenge and full signed header, in order. The header already commits to the payload. The receiver verifies the connection proof and the [independent image signature](../recovery/README.md) before erasing. Disconnecting before commit never promotes a slot.

## Remaining work

The proof authorizes the owner’s image for a connection. It does not authenticate the watch to the host, prevent a live relay, encrypt the program or protect acknowledgements. Treat the receipt as a peer report, never proof of a healthy boot. The production design needs device authentication and independent review. Test entropy across cold starts, concurrent access, radio scheduling, idle disconnects, real supply gating and the flash service. Each acknowledged write can erase at most one page. The data request completing the authenticated header erases page one. Later data requests erase pages when first written, including a 1–3 byte tail on a fresh page. Only the separate commit request can erase a journal page. The Thumb simulation checks each request and boots the old clock after disconnecting with a fully written slot. [Nordic NVMC](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nvmc.html) lists 85 ms maximum per page with HFXO. This does not bound the full request. Even one erase can stall the radio. At 20 bytes a full slot takes 20,485 acknowledged writes including commit. The 890-second client deadline allows about 43 ms per request at that size. Measure this before choosing a connection interval or claiming a transfer rate. Do not execute it in an interrupt handler. No remote operation can request an owner reset or mark an app healthy.
