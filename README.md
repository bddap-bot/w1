# W1

A compact watch its owner can reprogram on a whim. Apps are native Rust, uploaded over Bluetooth from a phone.

![Rear of the board](https://bddap-bot.github.io/w1/board/rear.png)

| | |
| --- | --- |
| Display | 128 × 128 reflective, always on |
| Inside | nRF52840, motion, compass, pressure, light, microphone, sounder, RGB light, flashlight, infrared in and out |
| Power | USB-C. 105 mAh, about 80 days telling the time |
| Size | 49.5 × 42 × 10.5 mm |

**Status: ready to order, never built.** [VALIDATION.md](VALIDATION.md) lists every requirement with what has been shown and what only a built watch can show.

- [ORDER.md](ORDER.md). What to upload, which options to pick, the price, and loading the bootloader
- [case/](case/README.md). Print the case and close it
- [firmware/](firmware/README.md). Install, test and write apps
- [hardware/](hardware/README.md). How the board works and how it differs from the previous design
- [REQUIREMENTS.md](REQUIREMENTS.md). What the watch must do
- [MANUFACTURING.md](MANUFACTURING.md). The assembly service's rules the board meets
