# W1 D2 firmware

Try the [virtual watch](https://bddap-bot.github.io/w1/virtual/) with no hardware. Install v1 and confirm it. Install v2, then choose **Simulate crash**. The watch boots v1 and reserves v3 for the next update. Enter recovery, hold the reset action for five seconds and try the previous owner's key.

After confirming an app, choose **Simulated display** to see the clock or try the [sensor ID check](nrf/README.md#sensor-ids). The virtual watch feeds test replies to the same Rust probe and LCD renderer as the bench clock. Compare a missing part, a wrong ID, a partial word and a failed shared bus. No browser sensor permissions are required.

Within the simulation a restart hides the enrollment QR, even before the first successful install. A deliberate factory reset shows a new fixture QR. Reloading the HTML starts an entirely new simulation.

**Unbuilt prototype.** The browser runs Rust compiled to WebAssembly, including the signature and flash policy and the display renderer. Its test host signs a fixed sample payload, simulates controls and draws the watch locally. No connection, real credentials, execution of uploaded files or permanent storage. The Cortex-M4 simulations below execute a signed Rust clock at both slot addresses. All example seeds, signatures and enrollment codes are public fixtures. Do not flash test images.

## Change the watch face

From the repository root, edit [the reference face](bsp/src/face.rs), then run the following with Rust and Node installed. The repository toolchain pins the host, Thumb and WebAssembly targets.

```sh
make virtual
```

Open `dist/W1D/W1D-Virtual-Watch.html` directly and install the sample app. Set `W1_CHROME` to a Chrome or Chromium executable before `make virtual` to run the optional offline browser checks. The preview workflow runs those checks on the actual offline page with fresh browser profiles at 390 and 1180 CSS pixels wide. For just the 128 × 128 bitmap, run the following.

```sh
cd firmware
mkdir -p target
cargo run --locked -p w1-bsp --example watch > target/face.pbm
```

The [BSP guide](bsp/README.md) covers sub-frame updates, button gestures, infrared and the physical panel interface. All applications draw in upright wrist coordinates. Pins come from the [same map as the schematic](../studies/W1D/electrical/pins.csv).

## Build the watch firmware

Run `make arm` from the repository root. The [D2 clock](nrf/README.md) uses the same [startup](nrf/src/startup.s), LCD driver, controls and timekeeping for each build. The image addresses include the space reserved for the signed header.

| Output under `firmware/target/` | Vector table | Purpose |
| --- | --- | --- |
| `clock/standalone.bin` | 0x00000 | Cold boot with no loader |
| `clock/a.bin` | 0x40200 | Clock payload for slot A |
| `clock/b.bin` | 0x90200 | Clock payload for slot B |
| `renode/loader.bin` | 0x00000 | Simulator-only recovery program used by both CPU models |

The raw clock payloads are unsigned. The [host tools](cli/README.md) sign the correct payload for a specific version, slot and upload challenge. For a local rehearsal without a radio, run the following after `make arm`.

```sh
cd firmware
target/release/w1 demo target/clock/a.bin target/clock/b.bin
```

## Run the actual Thumb binaries

From a checkout without spaces in its path, use the [project toolchain](../RELEASING.md).

```sh
nix-shell --run 'make check simulate'
```

With the individual tools installed, run `make check` for host tests, `make arm` to cross-compile and `make simulate` for the emulator and QR corpus. Set `W1_RENODE_MODEL` to the absolute path of Renode’s nrf52840.repl if it lives outside the default location.

**First use in the simulated loader.** On a blank watch, hold the middle key while releasing reset. Let go after a moment, then hold the middle key again for about two seconds and release. Finish within 15 seconds. The loader requires one full second after debounce. It only generates and stores the first owner after that second release. A boot without the gesture waits for reset. On an enrolled watch this gesture leaves the owner intact. Only the separate [wipe gesture](recovery/README.md) replaces it. The browser demo starts at the QR step.

Both CPU models start the same [loader](device/src/bin/loader.rs) on blank storage. A simulator mailbox outside MCU RAM supplies power status and health reports. Before sampling for an upload, the loader checks for an enrolled watch with an available slot. A retained link request yields to a staged trial, rollback or committed wipe. Each eligible upload derives its challenge from 32 new samples through the RNG peripheral model. The loader reads 20-byte [GATT writes](ble/README.md) from a separate upload buffer in SRAM. The loader uses [the nRF NVMC driver](nvm/README.md) to program and verify flash. Before a verified launch it requests a [panel clear](nrf/README.md#display-memory-at-handoff) with the glass blanked. A failed transfer leaves any staged trial unspent. On success it records a trial if needed, [write-protects the loader, both slots and recovery records](nvm/README.md#application-write-protection), [clears the full 256 KiB of SRAM](device/src/handoff.s) from flash, installs the verified vector table, loads the stack pointer and jumps into the [clock reset handler](nrf/src/startup.s). The clock has no mailbox dependency. Enrollment and the app both send actual LCD commands through the same SPIM2 driver.

- [Renode](device/run.py) runs 31 cases. A missed LCD clear blocks both initial activation and an interrupted wipe. The next good boot can complete either flow with fresh entropy and the required authorization. They include incidental power, a short activation attempt, interrupted and corrupt uploads, low power, stale proofs, rejected confirmation reports, rollback, hard recovery, wipe and rejection of the old owner. The [peripheral fixtures](device/fixtures.resc) capture SPI traffic, inject a known time and simulate a missing accelerometer. Renode drives the three GPIOs and clocks RTC1 for the wipe gesture. A mailbox-only wipe request is rejected. The second wipe resumes with recovery held. The test scans three enrollment codes across two wipes, compares the pixels from each signed slot with the host example plus the fault indicator and checks the next RTC wake. For one signed A trial the fixture drops the first SPI completion. Renode's nRF52840 watchdog resets the sleeping CPU without a reset command. The same simulated board boots the previous confirmed B and draws again. Find PNGs and logs in `firmware/target/renode/`.
- [Unicorn](device/handoff.py) runs the same signed clock with a responsive motion sensor. The test fills RAM with 0xa5 before boot. It carries enrollment pixels through MCU resets, stalls and truncates pre-launch clears, then retries the same staged app. It checks the simulated panel before the first app instruction. At the very first instruction of every launched app, it verifies zeroed SRAM including the former stack, general registers cleared except for the entry address, the new stack pointer, masked interrupts and the correct vector table. It checks failed LCD clears, a missing inversion tick and loss of write power during startup before committing ownership. A later failure while sending QR pixels requires another physical wipe. Rebooting never reveals the credential again. Before requesting confirmation the harness checks the handoff, a partial display refresh, a button event and the scheduled minute wake. Only the confirmed clock sleeps through that interval. Then it opens diagnostics and reads 3600 mV back from the LCD command stream for a simulated ADC sample. It stalls the LCD during a B trial and resets into A. It also abandons a healthy A trial, cuts power after a programmed word while flash write mode is active and checks that B survives. Corrupting the confirmed image forces recovery.
- [Interactive upload](device/interactive.py) reconstructs the enrollment QR from the simulated LCD serial stream. OpenCV scans it and the normal Python client and Rust signer use that credential. Each read and acknowledged write goes to the running Thumb loader through the simulator mailbox. It tests 20, 71 and 244 byte writes, idle timeout, loss of write power and both a lost acknowledgement and client cancellation after commit. A second wipe stalls partway through RNG sampling. Replaying the previous stream still leaves the wipe pending. After a fresh stream, both earlier credentials fail and the new owner installs a clock.
- Independent host tests cut power across flash operations, check register programming and exercise a synthetic QR corpus. The [standalone CPU test](nrf/emulate.py) checks the same clock without recovery, including automatic divider shutdown, invalid readings and a manual retry.

The [loader](device/src/bin/loader.rs) acquires a new seed through the [nRF RNG adapter](nrf/src/entropy.rs) on initial enrollment and every wipe attempt. Uploads use a separate draw and abort on a stuck or stalled source or loss of write power. Renode and Unicorn supply **public** sample streams as peripheral responses. Neither simulator generates secret keys. These tests cover control flow, register use and simulated resets. Only the test harness supplies confirmation commands. Hardware timers, supply behavior, boot protection, trusted health reporting, watchdog timing and radio communication still need validation or implementation.

## Trust boundary

| Layer | Exists now | Needed before deployment |
| --- | --- | --- |
| [Recovery](recovery/README.md) | Ed25519 manifest, streamed body, SHA-256 readback, alternating commit pages, rollback, [trial watchdog](nrf/README.md#trial-watchdog) and wipe intent | Protected loader, secure commissioning and zeroization, physical confirmation and power qualification |
| [Storage](nvm/README.md) | Bounded nRF52840 NVMC adapter, ACL configuration and register fault tests | Measure on silicon. Schedule flash operations around BLE deadlines and keep inversion running |
| [I/O](nrf/README.md) | Clock, controls, motion, sound, battery diagnostics and a switched bus for light, compass and pressure | Check rail timing, bus levels, waveforms, pinout, interrupts and reset behavior with real parts |
| Update transport | [BLE client and GATT receiver](ble/README.md), signed challenge, rate limits and acknowledged framing | Radio stack, device authentication, independent session entropy, power measurements and live transfers |
| Application | Signed clock runs in either slot | Privilege separation, service ABI, trusted health check and protection against watchdog reloading by an app |

**Recommended first deployment architecture.** Keep native Rust apps, but run untrusted app code unprivileged. The resident loader owns flash, reset, interrupt vectors, clocks, power gates and the minimum radio and display paths required to recover. Expose bounded services for app operations. Deny untrusted access to DMA programming, flash control, UICR and privileged storage. Validate every app buffer, test hung and malformed apps, and preserve a physical recovery path independent of both the app and battery state. The current emulator deliberately jumps directly to a privileged fixture. It does not enforce these protections.

Having the QR authorizes an owner to sign an image. It cannot vouch for that image's behavior. The browser demo uses a fixed, predictable key sequence solely to reproduce transitions. Production requires fresh device entropy, a local-only QR, protected key handling and an independently reviewed enrollment and update protocol.
