# W1 firmware

Rust drivers, the default clock, a board test, the signed-update loader and their simulators, for the board in [hardware/](../hardware/). Pin numbers come from [pins.csv](../hardware/pins.csv) at build time.

**No board exists yet.** Everything below has run only in host tests and emulators. Nothing has been measured.

| Crate | Contents |
| --- | --- |
| [bsp](bsp/README.md) | Display, fonts, sensors, gauge, sounds, infrared codes and buttons, free of processor registers |
| [nrf](nrf/README.md) | nRF52840 drivers, recovery gestures, the clock and the board test |
| [recovery](recovery/README.md) | Ownership, signed apps in two slots, a first run on trial, rollback and factory reset |
| [nvm](nvm/README.md) | Flash driver and write protection for the loader |
| [device](device/src/bin/loader.rs) | The loader, for a board and for the simulators |
| [ble](ble/README.md) | Upload client and protocol |
| [cli](cli/README.md) | Image signing on the host |
| [lab](lab/src/lib.rs) | The [virtual watch](https://bddap-bot.github.io/w1/virtual/), a browser page |

## Build and test

Run these from the repository root. [RELEASING.md](../RELEASING.md) covers the tools.

```sh
nix-shell --run 'make check'     # host tests
nix-shell --run 'make simulate'  # Arm images on emulated processors
nix-shell --run 'make virtual'   # dist/virtual.html, the virtual watch
```

Set `W1_CHROME` to a Chrome or Chromium executable to have `make virtual` also operate the page in a browser.

## Install on a board

**This procedure has never met hardware.** The images have run in emulators only, and the commands come from the tools' documentation and sources.

`nix-shell --run 'make release-images'` writes these files to `dist/firmware/`.

| File | Contents |
| --- | --- |
| `w1-selftest.hex` | The [board test](#board-test) |
| `w1-clock.hex` | The [clock](#the-clock) without the loader |
| `w1-loader-install.hex` | The [loader](#recovery-and-ownership), for a blank board or one whose loader no longer starts |
| `w1-loader-repair.hex` | The loader alone, to rewrite one that still reaches recovery and keep the owner and apps |

The [BLE uploader](ble/README.md) talks to the loader. Install the board test first. After it passes, use the loader for signed updates or the standalone clock for a display test.

You need a [Raspberry Pi Debug Probe](https://www.raspberrypi.com/documentation/microcontrollers/debug-probe.html) and [probe-rs](https://probe.rs/docs/getting-started/installation/).

1. Power the watch first. The probe does not, and its signals must not reach an unpowered processor. USB is enough to install an image, but the board test needs the pack.
2. Connect the probe's **D** port to J4, the three-pin socket on the back of the board, with the cable from its kit. Plug the probe into the computer. Unplug it from J4 before removing power.
3. Install one image. This erases the whole processor, with any owner and apps.

```sh
probe-rs download --chip nRF52840_xxAA --speed 250 --chip-erase --allow-erase-all \
  --binary-format hex dist/firmware/w1-selftest.hex
probe-rs reset --chip nRF52840_xxAA --speed 250
```

The image starts at once. When the board test has passed, run both commands again with `w1-loader-install.hex` for the loader.

To rewrite the loader and keep the owner and apps, first enter recovery, because the loader locks the debug port and its own pages while an app runs: hold KEY1, press and release the recovery button, wait two seconds and release KEY1. The display stays blank. Then run the commands below. If the probe finds no processor, the loader is too damaged to open the port. Install `w1-loader-install.hex` as above, which loses the owner and apps.

```sh
probe-rs download --chip nRF52840_xxAA --speed 250 --binary-format hex dist/firmware/w1-loader-repair.hex
probe-rs reset --chip nRF52840_xxAA --speed 250
```

To read the board test's [report](#board-test), leave the watch on after the test, since a restart begins a new report, and run

```sh
probe-rs read --chip nRF52840_xxAA --speed 250 b32 0x20000000 38
```

[pyOCD](https://pyocd.io/) can install an image and read the report too.

```sh
pyocd erase --target nrf52840 --frequency 250000 --mass
pyocd load --target nrf52840 --frequency 250000 --erase chip dist/firmware/w1-selftest.hex
pyocd commander --target nrf52840 --frequency 250000 --connect attach -c 'read32 0x20000000 152'
```

The first three files also set the processor's configuration registers: the RST pad resets it, the NFC pads are ordinary pins and firmware may open the debug port. The loader keeps it open until an app starts, so that it can be repaired. Anyone who opens the case can therefore replace the firmware. With the loader, the breakpoint unit is off, since an app could use it to patch the loader.

`make arm` only builds. It also leaves the clock for the two signed slots in `firmware/target/clock/a.bin` and `b.bin`, linked at 0x40200 and 0x90200.

## The clock

The default app shows hours, minutes and charge ([P7](../REQUIREMENTS.md#programming-and-recovery)). A plus sign means charging. `--%` means the gauge did not answer. A cross in the corner means another sensor did not go to sleep.

| Keys | Action |
| --- | --- |
| KEY1 twice, outside the set page | Flashlight on or off |
| KEY3 on the minutes page of an installed clock | Request a signed BLE upload. Advertising stops two minutes after entry. An active transfer can finish first |
| KEY2 | Next page: minutes, seconds, set |
| KEY1, KEY3 on the set page | Hour or minute forward. Hold to repeat. The page closes after 30 seconds |

At [3.3 V](bsp/src/battery.rs) on battery, read twice, the clock clears the display, turns it off and stops the processor until USB power arrives. It loses the time when it restarts.

A program that cannot go on blinks the red light: twice for a dead crystal, three times for the display.

## Board test

The board test runs every function in turn, then all of them at once for about 13 seconds on the pack ([B9](../REQUIREMENTS.md#building)). Connect the pack and have a USB cable, white paper and a phone with a Bluetooth scanner app at hand. Answer its questions with KEY1 for yes and KEY3 for no. A question unanswered for a minute counts as a failure. It ends with a check mark or a cross beside each name. Press the recovery button to run it again.

A failed measurement has the value -1.

| Name | Passes when | Value |
| --- | --- | --- |
| DISPLAY | You saw black, two checkerboards and white, and COM runs at 50 to 65 Hz | COM period, µs |
| KEYS | Each key was pressed alone and released | One bit per key |
| GAUGE | It answers and reads 3.3 to 4.25 V | mV |
| MOTION | Its self-test moves every axis within the maker's limits | Smallest shift, mg |
| AIR | The pressure is plausible | Pa |
| FIELD | The field is above 1 µT and not saturated | Largest axis, nT |
| LIGHT | A measurement completes | Clear channel, counts |
| MOT INT | The accelerometer raises and releases its interrupt line | |
| CRYSTAL | The 32 kHz and 32 MHz crystals agree within 0.1% | µs in 250 ms |
| AUX | Each spare pad follows its pull and touches no other | Bad pads, one bit each |
| SOUND | The microphone or you heard the sounder | |
| MIC | It heard the sounder's 4 kHz | Amplitude, counts |
| INFRARED | The receiver decodes a code sent off the paper | Retries |
| FLASH, RGB | You saw the lights | |
| RADIO | You saw “W1 TEST” in the scanner | 1 if sending worked |
| USB | The charger status follows the cable | |
| ALL | On battery, every part kept answering, the microphone kept hearing the sounder and you saw it | Lowest mV |

If the supply collapses during the combined test, the next start reports it. ALL then fails and keeps the lowest voltage seen.

A debug probe can read the same results from RAM address 0x20000000, as little-endian 32-bit words: `W1T1` in ASCII, the phase (0 single tests, 1 combined test, 2 finished), 18 outcomes in the order above (0 pending, 1 pass, 2 fail) and 18 values.

## Recovery and ownership

The recessed recovery button cuts the processor's power. By design no app can prevent that ([P4](../REQUIREMENTS.md#programming-and-recovery)). Without a key held it only restarts the watch. The loader's gestures have run only in simulation.

1. Hold KEY1. Press and release the recovery button, wait two seconds, then release KEY1. The loader now ignores the installed app. An enrolled watch accepts signed BLE uploads after the gesture window.
2. On a watch without an owner, hold KEY1 again for over a second and release it. The watch makes a secret and shows it as a QR code. Scan in private. KEY3 or two minutes clears the code and starts BLE advertising. Save the credential before dismissing it.
3. To erase a watch and its owner, hold KEY1 and KEY3 together for over five seconds and release them. KEY2 cancels.

The loader starts only with USB power or a pack above the clock's cutoff. Without either it turns the watch off until USB power arrives. It shows nothing while it waits for these keys. Steps 2 and 3 must finish within 15 seconds of step 1. Otherwise the watch stays in recovery with nothing changed.

## Time and trial boots

[Set local time over BLE](ble/README.md#host) or use the buttons. The installed clock checkpoints RTC2 time on each wake. The loader advances it during uploads. The [linker](nrf/image.x) reserves 16 bytes below the stack at `0x2002fff0` for [time and the trial report](nrf/src/retained.rs). At app entry the loader clears SRAM and restores only the validated time word. A crash can lose the last sleep interval, up to one minute on the minutes page. Reset and early startup time are uncounted. Supply loss including the recovery button clears time.

The slot clock checks the crystal, display transfers, gauge and sensor shutdown. After three seconds of progress it records its vector address and version and lets the four-second watchdog reset it. The loader consumes this report only on a watchdog reset and verifies the outstanding trial against flash before confirming. A crash before the report rolls back. This is an app self-check. A privileged app can claim its own startup succeeded. Other apps need the same report format to survive a trial.

## What is simulated

| Test | Runs |
| --- | --- |
| [nrf/emulate.py](nrf/emulate.py) | The clock through two hours, its keys, the low-battery cutoff and display, clock and sensor faults |
| [nrf/selftest.py](nrf/selftest.py) | The board test on a good board and with one fault at a time |
| [device/handoff.py](device/handoff.py) | The loader, its gestures, power cuts, rollback, and the clock in both slots |
| [device/interactive.py](device/interactive.py) | Scanning the QR code off the emulated display, then uploads with the real client over a fake link |
| [device/air.py](device/air.py) | The installed HEX and a simulated phone at the radio packet boundary, including a bad CRC, a lost acknowledgement, a stranger and a disconnect |
| [device/board.py](device/board.py) | The files to install, as a probe would leave them: first owner, supply checks, wipe and repair |
| [device/run.py](device/run.py) | 31 boots in Renode, with its models of the processor, GPIO, RTC and watchdog |
| [bsp/tests/scan.py](bsp/tests/scan.py) | 512 QR images against an independent encoder and scanner |

The emulators script every part outside the processor. The [radio model](ble/README.md#packet-simulation) charges virtual time for packets, gauge traffic and flash. They cannot show supply dips, signal quality, oscillator accuracy, current, radio range or real flash timing.

## What remains for P1 to P7

| ID | Simulated | Still needed |
| --- | --- | --- |
| P1 | Enrollment by QR, signed uploads through the GATT receiver | Android uploader and a timed transfer on hardware |
| P2 | Two 320 KiB slots, RAM scrubbed before publishing time and a [radio API](nrf/README.md#ble-peripheral) | Check radio timing |
| P3 | The installed clock confirms after a trial. Interrupted, corrupt, hanging and unconfirmed updates roll back | Verify watchdog resets and retained SRAM on hardware |
| P4 | The gesture works after any app state. Flash that holds the loader and owner is write-protected. Recovery uploads pass in packet simulation | Show on a real part that an app cannot get past the protection with a whole-chip erase, a configuration write or a soft reset |
| P5 | Confirmed wipe, resumed after power loss, old owners refused | Check real flash erase and key timing |
| P6 | The secret comes from the processor's random source after a local gesture | Check the random source on real parts |
| P7 | The clock, flashlight and signed time setting across updates | Measure drift and reset losses ([T2](../REQUIREMENTS.md#display-and-time)) |

Apps run with full privileges. Flash write protection is meant to keep them from changing the loader, and the recovery button from hiding it.

An app on trial that turns the processor off also stops its watchdog. The watch then stays dark until USB power or the recovery button restarts it, and only then rolls back.
