# w1-nrf

Laboratory nRF52840 adapter for [w1-bsp](../bsp/README.md) on [D2](../../studies/W1D/README.md). The [clock](src/bin/bringup.rs) runs from address zero or after the [test loader](../device/src/bin/loader.rs) dispatches a signed image. Both use the same SPIM2 driver. **Hardware is unbuilt. Do not flash these images.**

## Check from the firmware workspace

```sh
cargo test --locked -p w1-nrf
bash nrf/build.sh
python3 nrf/emulate.py
python3 nrf/shutdown.py
cargo build --locked --release --lib -p w1-nrf --target thumbv7em-none-eabihf
cargo doc --locked --no-deps -p w1-nrf --target thumbv7em-none-eabihf
```

The cross-build requires the Thumb target and GNU Arm binutils. It checks the initial stack pointer, reset and fault vectors, and initial interrupt mask instruction. The [linker script](image.x) bounds each image and permits only zero-initialized globals. The [reset handler](src/startup.s) masks interrupts and clears the current image’s BSS. Reserve the `startup` feature for executables providing a `main` entry point with that linker script. [emulate.py](emulate.py) uses Python with `unicorn==2.1.4` to execute that same Thumb code. It starts with different RAM patterns, captures actual LCD bytes and supplies synthetic register responses for clocks, DMA, the accelerometer, keys and wakeups. It checks inversion routing and a 7,680-tick idle interval in minute mode. The test advances the clock explicitly at each WFI. It cannot establish real interrupt timing, oscillator accuracy, current, or the LCD waveform.

Host tests run the same register setup and transfer logic against a [register model](src/probe.rs). They check signal polarities, wire bytes, the configured path through 128 simulated ticks, timeout handling and an unacknowledged DMA stop. They do not simulate analog signals, memory ordering on silicon, graphics timing or power.

## Watch controls

The [bench loop](src/bench.rs) starts at midnight. It keeps time only while running. A restart clears the setting.

| Key | Clock | Diagnostics |
| --- | --- | --- |
| Upper | Add one hour | Refresh voltage on the overview, test RGB on white, scan sensor IDs on black, test U7 on the first checkerboard |
| Center | Switch from seconds to minutes, then open the diagnostic overview | Return to seconds from any page |
| Lower | Add one minute and reset seconds without changing the hour | Advance one LCD test per press |

On the clock, hold the upper or lower key for 750 ms to repeat at 8 steps per second. A black square in the upper-left corner signals at least one failed check. Time keeps running during diagnostics, with no key repeat.

On the diagnostic overview, check the full perimeter, checkerboard and one-pixel horizontal and vertical stripes. Six marks below the pattern show, from left to right, reset routing, high-frequency crystal startup, accelerometer check, and the three debounced keys. Black means a check passed or a key is down.

For the [first-article display check](../../studies/W1D/electrical/first-article.md), press and release the lower key to step through **white, black, one-pixel checkerboard, inverse checkerboard**, then back to the overview. The first checkerboard has a black upper-left pixel. Each pattern covers the entire panel, with no status overlay. Hold the fifth press to inspect the lower-key mark on the restored overview. The voltage snapshot stays unchanged throughout the sequence.

### Accelerometer self-test

Lay the board still on a firm support. On the first checkerboard (black upper left), tap upper and release. The hourglass waits for one second of quiet keys. Leave the board still until three readings appear. Upper repeats, lower continues to the inverse pattern and center returns to the clock. Leaving the page while settling cancels the test.

The rows show X, Y and Z in **sensor axes**. Each number is the absolute change in mean output in 10-bit counts. A check means 17.0 through 360.0 inclusive. A cross with a number means the axis missed that range. Dashes on all rows mean acquisition or verified shutdown failed. Check power and bus activity before retrying. A broken bus can leave U7 sampling.

The [BSP](../bsp/src/motion.rs) follows [ST AN3308 §12, figure 35](https://www.st.com/resource/en/application_note/cd00290365-lis3dh-mems-digital-output-motion-sensor-ultralowpower-highperformance-3axis-nano-accelerometer-stmicroelectronics.pdf#page=57). At 50 Hz in ±2 g normal mode it settles for at least 90 ms, discards one conversion and accumulates five fresh readings. It repeats with electrostatic excitation, then requests power-down with excitation disabled. The limits in [table 4](https://www.st.com/resource/en/datasheet/lis3dh.pdf#page=11) apply at 2.5 V and 25 °C. Treat them as a screening reference on D2's 3 V rail. Record actual results over supply and temperature and check gravity response by rotating the board on all six faces.

The [Thumb emulator](emulate.py) reads back the displayed differences and marks from SPI. It supplies synthetic signed conversions and faults. It cannot verify excitation, timing on the bus or the sensor's physical orientation.

### Sensor IDs

On the all-black LCD page, release all keys and press the upper key. The clock briefly powers the switched bank and reads three identity registers. The screen shows the actual hexadecimal replies. Press upper again for a fresh power cycle, lower to continue to the checkerboard, or center to resume the clock. Holding the button does not repeat the scan.

| Row | Device | Address | Register | Expected |
| --- | --- | --- | --- | --- |
| U10 | [LIS2MDL compass](https://www.st.com/resource/en/datasheet/lis2mdl.pdf#page=19) | 1E | 4F | 40 |
| U11 | [LPS22HB pressure](https://www.st.com/resource/en/datasheet/lps22hb.pdf#page=36) | 5C | 0F | B1 |
| U12 | [VEML3328 light](https://www.vishay.com/docs/84968/veml3328.pdf#page=7) | 10 | 0C | 28 in the low byte of a two-byte read |

A check mark means the ID matched. A cross with a number means an unexpected ID. Dashes mean no trustworthy reply. A shared bus or supply fault can affect several rows. The [BSP](../bsp/src/sensors.rs) writes only register pointers during this check. A matching ID still requires a separate measurement with a known stimulus.

The [Thumb test](emulate.py) decodes the digits and marks from the SPI traffic. It checks incomplete transfers, incorrect IDs, stuck lines, missing acknowledgements, a dropped enable signal during DMA and failure to stop the controller. The clock requests power off before drawing, even on failure. A stalled STOP requires a reset before the next scan. Verify the [power timing](#switched-sensors) and actual shutdown current on the bench.

### RGB check

On the all-white LCD page, release all keys and press the upper key once. D4 should show **red, green, blue, then off**. Each color gets 32 RTC2 ticks (250 ms nominal). Holding or tapping again during the sequence cannot extend it. Center or lower cancels the check before the LCD changes. The flashlight and IR outputs stay off.

The [D2 cathodes](../../studies/W1D/electrical/check.py) sink current through separate 2.2 kΩ resistors. Check red at D4 pin 2 (P0.24), green at pin 4 (P1.00) and blue at pin 3 (P1.08). [Unicorn](emulate.py) checks GPIO writes, wake deadlines and cancellation even when the first LCD transfer on exit fails. Verify actual current, visibility at low rail voltage and interference with the light sensor on hardware.

RTC2 keeps LCD inversion running independently. Software turns off the LED. Late wakes skip elapsed colors, but a halted CPU or clock could leave one channel on until reset.

### Blank screen at startup

D4 gives a short red signal when the simulated loader or bench clock detects one of these faults. It runs once on the CPU and leaves the LED off. It does not rely on the low-frequency clock, the LCD or an application timer. The loader suppresses it when the simulated power check fails.

| Red flashes | First checks |
| --- | --- |
| Two | 32.768 kHz crystal startup, clock source, recovery timer or display inversion route |
| Three | LCD interface configuration, SPI completion or DMA transfer length |

The loader also uses these signals if the clear before launch or the final enrollment transfer fails. A blank screen does not tell you whether an owner was committed. See [private first boot](../recovery/README.md#private-first-boot). No signal can diagnose missing power or detect glass disconnected from an otherwise working write-only transport. Verify visibility and pulse length on hardware. CPU loops impose lower bounds only.

### Startup and timing

Before trusting RTC register reads, the loader and clock wait for the crystal-backed LFCLK and write zero to that instance's TASKS_STOP, as specified by [Nordic anomaly 20](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_20.html) and [Nordic's clarification for multiple timers](https://devzone.nordicsemi.com/f/nordic-q-a/114001/clarifications-on-errata-20-rtc-register-values-are-invalid). The recovery gesture uses RTC1 and display inversion uses RTC2. The emulator checks the ordering on both paths. The real stop operation still writes one.

- Startup holds the auxiliary outputs and switched rails off. It reads both [UICR reset selections](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/uicr.html), requests the [32 MHz crystal](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html), checks the source and releases it. The clock never writes UICR or flash. Physical reset still depends on provisioning P0.18. A successful readback cannot prove switch continuity.
- Entering diagnostics requests a single [STO voltage sample](../bsp/README.md#pack-voltage). A new upper-key press repeats it. The bottom line shows millivolts or four dashes if the measurement failed. It is a snapshot under load. A minute tick and the two normal clock modes never turn on the divider.
- The LIS3DH check uses [TWIM0](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/twim.html) to verify identity and configuration at 0x19, then reads back power-down including ADC and interrupt controls. D2 straps SA0 high. A failed start after identification also requests shutdown. A power-down failure gets one retry, and still flags a failed check. A reset or persistent fault can leave the sensor running. This startup check covers register access only. Use the separate [stationary test](#accelerometer-self-test) for conversion screening. Verify actual conversion, wake and idle current on hardware.
- RTC2 ticks at 128 Hz. The CPU wakes on compare 0 or a GPIO PORT event. The clock masks [PORT interrupts](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpiote.html) while setting SENSE for the opposite level on every key, clears the event and pending bit, then enables the interrupt and resamples all keys before sleeping. A pending press or release schedules a debounce check about 31 ms later. RTC2 continues to drive inversion throughout. Time comes from wrapping counter differences, so extra wakeups do not advance the clock incorrectly. The bench loop must sample more often than once per 24-bit wrap, about 36 hours.
- The reset handler masks exception delivery using PRIMASK. Enabled interrupts can wake WFI, and the loop acknowledges them synchronously. A terminal redraw error can coincide with both sources pending. [WFI](https://arm-software.github.io/CMSIS_6/main/Core/group__intrinsic__CPU__gr.html) can then return immediately. The bench clock disables both wakes, disarms SENSE and clears the pending bits before parking. The enrollment path retires its compare before each QR redraw. Neither operation stops inversion or the trial watchdog. This polling loop belongs to the bench clock. A radio stack needs its own interrupt ownership and scheduling. The [integration tests](../README.md) exercise recovery with simulated flash. Provisioning, BLE, persistent time and application isolation remain open.

Before hardware qualification, scope every clock and display signal, verify wake on key press and release across RTC wrap, and test the stop and fault paths. Check the auxiliary pads, sensor supply, battery measurement, IR, sound, RGB, flashlight, NFC and microphone individually. Those checks and a complete pin continuity test remain open under [#14](https://github.com/bddap-bot/w1/issues/14).

## Cold-start contract

Only trusted board startup code on the exact target may call the unsafe claim functions. Call each once, before handing out peripherals to other code. These are exclusive reservations. Do not run against a SoftDevice or another owner of the same channels. The test loader hands off with idle display, GPIO and bus peripherals. A trial inherits a running LFXO and watchdog. A production radio stack and loader must quiesce hardware and coordinate interrupt ownership before handoff.

| Owner | Reservations | Operation |
| --- | --- | --- |
| `reset_pins()` | D2 GPIO on both ports, exclusive after reset | Restore idle levels before any claim or boot decision, including after System OFF. |
| `RandomBlock::generate()` | RNG, including its interrupt and shortcuts | One bias-corrected block per enrollment or simulated upload. Never share this peripheral with another owner. |
| `TrialWatchdog::claim()` | WDT and LFCLK startup during `arm` | The loader checks for a retained timer before flash access. Only a trial starts the watchdog. |
| `RecoveryKeys::sample()` | KEY1–3 at reset, RTC1 and LFCLK startup for first use and wipe | A single GPIO read latches KEY2 alone. The subsequent hold is timed only inside physical recovery. |
| `Controls::claim()` | KEY1–3, FLASH, RGB_R/G/B | External key pull-ups, active-high flashlight and active-low RGB. Only the low state of each RGB output uses high drive (H0S1). Pass `pressed()` directly to the BSP's debouncer. |
| `Battery::claim()` | BAT_EN on P1.15, BAT_SENSE on P0.28, SAADC and a static aligned DMA word | Single-ended AIN4, gain 1, internal 0.6 V, 12 bits and 40 µs acquisition. Release BAT_EN on every return. |
| `Sounder::claim()` | BUZZ on P0.27, PWM3 and 504 bytes of aligned static DMA RAM | Optional blocking 4 kHz alerts, 50% duty, low idle. The bench clock leaves this output off. |
| `MotionBus::claim()` | MOTION_SDA, MOTION_SCL and TWIM0 including its shared peripheral ID | 100 kHz. A transfer accepts up to 16 bytes in each direction. STOP timeout reserves the static DMA buffers until reset. |
| `Sensors::claim()` | SENS_EN, SENS_SCL, SENS_SDA, MIC_CLK, MIC_DATA and TWIM1 including shared ID 4 | A [powered session](#switched-sensors) owns the sensor bank. TWIM1 has its own 16-byte TX and RX buffers. |
| `Lcd::clear_before_handoff()` | Loader only, five LCD pins, SPIM2, TIMER3, GPIOTE 2, PPI 1–4 and their forks | Keep DISP and EXTCOMIN low. On success leave SPIM2 disabled, TIMER3 shut down with used events, shortcuts and CC values cleared, and pulse channels disconnected. |
| `Lcd::claim()` | LFCLK startup, five LCD pins, SPIM2 and its shared peripheral ID, TIMER3, GPIOTE 2, PPI 1–4 and their forks | Require stable power with the panel inputs low and reset resources or a successful loader clear. Use a 32.768 kHz crystal. Configure mode 0 at 500 kHz, MSB first, MISO disconnected. |
| `Display::start(&mut lcd)` | RTC2, PPI channel 0 and its fork, GPIOTE channels 0 and 1 | Clear the panel, then start a hardware inversion signal. The display handle borrows the adapter. |

[The pin table](../../studies/W1D/electrical/pins.csv) supplies all connections. The board must limit LED current in hardware and keep the lights off through reset. The controls API does not expose the physical reset signal.

* [SAADC](https://docs-be.nordicsemi.com/bundle/nRF52840_PS_v1.8/raw/resource/enus/nRF52840_PS_v1.8.pdf#page=382) uses one channel and one sample per buffer. The driver checks that STARTED, END and STOPPED clear before staging DMA. A stuck event blanks the prior voltage to dashes and releases the divider. A fresh press retries. Once enabled, the driver waits for STARTED, requests SAMPLE, checks END and AMOUNT, then requires STOPPED before reusing DMA memory. A missing STOPPED event leaves the ADC and static buffer reserved until reset. The bench loop can keep showing time but ADC power consumption is unknown in that state. Offset calibration and absolute accuracy are unqualified. Check silicon errata including [anomaly 252](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev1/page/err/nrf52840/rev1/latest/anomaly_840_252.html) before adding calibration.
* [PWM3](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/pwm.html) uses a 16 MHz clock, top 4000 and four periods per [sounder](../bsp/README.md#sounder) sample. An extra low sample triggers SEQEND0 → STOP in hardware, independent of the software poll loop. LOOP stays zero and no LOOPSDONE shortcuts are used (see [anomaly 183](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_183.html)). A timeout requests STOP manually. A missing STOPPED locks out reuse until reset. Disabling PWM requests low GPIO idle, but a stalled peripheral needs physical verification. Measure [BZ1](../../studies/W1D/power.md) drive current, duty, timing, idle, reset and sound level with simultaneous loads. High drive is provisional. This API cannot prevent prolonged DC from arbitrary GPIO writes.
The register offsets and fields were checked against Nordic's nRF52840 SVD and product specification for [CLOCK](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html), [RTC](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rtc.html), [PPI](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ppi.html), [GPIOTE](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpiote.html), [GPIO](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpio.html) and [SPIM](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/spim.html).

### Sleep current checks

The [host tests](src/probe.rs) change key levels at each SENSE write for all 64 pairs of initial and final levels. A held change must return to the loop for debouncing. [Clock](emulate.py) and [QR](../device/handoff.py) tests inject pending interrupts and short transfers, then inspect wake enables and pending bits at WFI. The emulators do not model current or contact bounce.

Record U1 silicon revision and build code. Compare System ON idle current after reset, repeated line transfers, other DMA traffic, held and chattering buttons and a failed redraw, with the debugger removed. Account for inversion and key pull-ups. Check the errata for the fitted revision before hardware release.

- [Revision 3 anomaly 246](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_246.html) describes about 350 µA extra in idle after a timing-dependent RAM collision. Stress CPU access to the same RAM block as [lower-priority DMA](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ahbmultilayer.html). Static buffers alone do not isolate RAM blocks. Qualify Nordic's reset workaround on affected builds, including its extra current with the 16 MHz clock running. No revision-specific register write is enabled in these simulator images.
- [Anomaly 277](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_277.html) describes about 300 µA extra with rapid DETECT transitions and SENSE left active. Capture edges, held levels and current together. The loop uses direct DETECT and rearms against the latest state. A software debounce period alone cannot filter sub-microsecond electrical transitions.

### GPIO after wake

Nordic's [reset table](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/power.html) and [GPIO specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpio.html) distinguish peripheral reset from retained pin configuration after System OFF. A prior application can leave DISP high without inversion or drive an unpowered sensor.

Once the simulator target matches, the [loader](../device/src/bin/loader.rs) and [standalone clock](src/bench.rs) restore idle GPIO before any power, reset-routing or watchdog decision. They drive display signals, IR transmit, flashlight, buzzer and microphone clock low, disconnect peripheral inputs, buses and auxiliary contacts, turn off the switched supplies and divider, and release the RGB cathodes high. Keys return to external pull-ups and direct DETECT. The code leaves the reset, crystal, NFC and unused pads alone.

[Thumb tests](../device/handoff.py) start with retained output, pull, SENSE and detection settings. They inspect the restored pins before the first boot command, after early exits and on a path to a signed trial. This protects only the path after reset. It cannot make uncontrolled entry into System OFF safe, stop an independently powered sensor or erase retained LCD pixels. Measure the actual pins without a debugger attached.

## LCD timing and faults

The [Sharp LS013B7DH03 specification LD-2023X05](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf) uses the printed page numbers below. Times here are calculations or requested delays. No pin timing has been measured.

* **Startup** (pp. 20–22, §6-2). Require stable VDD and VDDA and low inputs apart from strapped EXTMODE. Clear pixel memory with `20 00` hex before enabling DISP. Verify SPIM2 enable, the SCS latch and DMA pointer and length before START. Check the RTC2 prescaler, TICK event and routing through PPI and GPIOTE before starting RTC2. Prescaler 255 gives 128 ticks/s. Each tick toggles EXTCOMIN and sets DISP high. The first tick raises both together. The BSP waits another 60 µs before allowing SCS, twice the 30 µs minimum for this case. A failed clear skips enable. A failed route or missing first tick requests STOP and disconnects both output tasks.
* **SPI** (pp. 24–25, Table 6-3-1). SI requires 227 ns setup and 525 ns hold per bit. At 1 MHz, mode 0 offers only 500 ns nominal hold. At 500 kHz the nominal half-period is 1,000 ns, leaving 475 ns before skew and edge effects. Sharp specifies at least 6 µs SCS setup, 2 µs hold and 6 µs low. The BSP requests 8 µs before writing, 3 µs before release and 8 µs after release. On D2 the first two waits are outside the actual pulse.
* **Select timing**. [The adapter](src/adapter/pulse.rs) keeps SCS low while staging either a two-byte clear or a 20-byte line. Only then does the CPU start [TIMER3](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/timer.html) at 1 MHz. Through PPI, compare 0 sets SCS at 4 µs, compare 1 starts SPIM2 at 16 µs and compare 2 clears SCS at 60 or 348 µs and stops the timer. The resulting nominal high intervals are 56 and 344 µs. No SPI event or CPU callback is required to lower the pin. SPIM2 END captures CC3 for a separate timing check. Accept 47–56 µs for a clear and 335–344 µs for a line, leaving at least four timer ticks before deselection. These are provisional rejection limits in timer counts. The [HFINT tolerance](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html) is ±8%. The nominal 344 µs line pulse spans about 318.5–373.9 µs at those limits before route skew. At the fast limit 12 ticks still give 11.11 µs and three ticks after allowing one count of capture uncertainty give 2.78 µs. The adapter polls while the timer runs. Test clock switching as well as steady operation. Measure task latency, timer quantization, clock skew, SI validity and actual setup and hold under DMA contention.
* **Power after transfer**. After STOP, disable the four pulse channels, drain outstanding tasks and request SHUTDOWN per [Nordic anomaly 78](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_78.html). A CPU that never resumes can miss this last step. Measure idle current after successful and failed transfers.
* **Inversion** (pp. 30, 38–39, Figs. 6-6-6 and 6-6-7). A rising EXTCOMIN while selected defers COM inversion until SCS falls. Multiple toggles during one SCS pulse are forbidden. Each [dirty line](../bsp/src/display.rs) gets one 20-byte DMA transfer, 320 µs on the wire. Even an all-black repaint releases SCS after each line. The calculated 64 Hz EXTCOMIN gives 32 Hz COM and 7.8125 ms between input transitions. Check both pulse widths against this budget. Measure worst-case SCS high time, COM regularity and System ON idle current with other loads active.
* **Transfer errors**. Verify the timer schedule, PPI routes, output task, DMA descriptor and cleared events before launch. Check the low GPIO latch and disabled SPIM2 on release. Check the inversion route after the first tick and again alongside the idle pin latches and SPI settings before and after each running transaction. Retry a failed release once without resending the data. Even a recovered release invalidates the transfer. A second failure prevents further transfers until reset. The latch cannot prove the waveform at J1. If END is missing, force SCS low again and request SPIM2 STOP before waiting for STOPPED. A stale or missing STOPPED permanently reserves the static DMA buffer until reset. Poll limits bound loop iterations only. Dropping the adapter leaves inversion active after startup. The [host tests](src/probe.rs) inject stale events and broken routes. [Unicorn](emulate.py) checks a short clear, a short first line and a failed redraw on leaving the RGB test. Those three transfer failures signal three times and leave D4 off. A missing inversion route signals twice. These checks can detect a configuration change with an apparently successful SPI transfer. They cannot prove that the clock is advancing or that the display is receiving edges. Both emulators apply the scheduled pulse through register hooks. Renode treats the inversion registers as memory and supplies a synthetic first tick. Its [fixture](../device/fixtures.resc) restores [SPIM2 ENABLE](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/spim.html) and DMA state at loader reset because the register backing memory persists. [Boot tests](../device/run.py) require ENABLE to remain 7 after missing STOPPED, then return to 0 after reset and recovery.

**Bench gate.** Scope SCS, SCLK, SI, DISP after U2 and EXTCOMIN at J1. Check the 50 ns rise/fall limits, startup, idle levels, transfer failure, reset and brownout. A stopped timer clock, lost inversion clock, System OFF or an app reconfiguring the peripherals can defeat the timing above. Test a CPU stall independently of a full clock failure. Check the pulse even when END is absent. D2 shares the LCD rail with the MCU. Pin pull-downs cannot perform Sharp’s power-off sequence (p. 23, §6-2), which requires clearing pixel memory and keeping the controls low for at least 30 µs before removing power. The [shutdown calculation](../../studies/W1D/power.md#display-shutdown-reserve) flags insufficient time even for the low interval alone in the stress case. Qualify reset with the rail still up separately from actual rail loss. Neither case is proven safe.

### Planned shutdown

[`Lcd::prepare_power_off`](src/adapter.rs) is for a controlled stop with stable supplies. End the display borrow and finish all transfers first. Hold PRIMASK and reserve IRQ 36 until reset. No watch button invokes this function. D2 has no MCU command to hold or disconnect V3.

1. Check for an idle bus, low GPIO latches, correct inversion routing and a fresh RTC2 tick. Check that the 24-bit counter advanced by one tick, allowing one extra tick racing the flag clear. One full tick is nominally 7.8125 ms. Recheck the bus, GPIO and inversion route after the wait.
2. With DISP still high and inversion live, use the [BSP clear](../bsp/src/display.rs) for T5. Its 8 µs deselect and 30 µs trailing delay cover T7 (one SCLK period, 2 µs). Disconnect SPIM2 only after verified END, TX count and disable. Inspect the pin assignments again before disconnecting them. A changed MOSI assignment could otherwise disappear during cleanup. Leave inversion running if this fails.
3. Disable just PPI channel 0. Stop RTC2 and retire compare 0, including its NVIC wake. Keep LFCLK running. Verify the [prescaler](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rtc.html) accepts a new value after the stop delay, since writes are ignored while counting. Request 64 µs to cover [RTC STOP](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rtc.html) synchronization (15–46 µs), a [last PPI event](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ppi.html) and the 2 µs minimum EXTCOMIN high pulse. Release [GPIOTE](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpiote.html) to the existing low GPIO latches, EXTCOMIN then DISP.
4. Allow 35 µs for T6 after the last control goes low. Any error requires holding power and investigating before reset. Success establishes only the software sequence.

The [2023 off diagram](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=25) and [earlier Fig. 6-2](https://www1.futureelectronics.com/doc/SHARP/LS013B7DH03.pdf#page=21) show a two-byte clear. Fig. 6-6-4 labels the dummy field as more than 13 clocks, whereas two bytes leave exactly 13 after the three mode bits. Confirm the accepted length with the delivery specification before qualifying startup and shutdown.

The [emulator-only image](src/bin/lcd_probe.rs) writes one pixel, sleeps to a compare wake and attempts shutdown. [Unicorn](shutdown.py) injects a final rising edge, unrelated enabled channels, a pending interrupt, stale or missing ticks, a flag without counter progress, counter reset and wrap, a tick racing the clear, routing, GPIO and SPI faults during the wait and after the transfer, early and late END capture, stuck flags and failed release. Delay-loop instruction counts guard against omissions. A CLR register readback cannot prove an output transition. Record the physical signals at J1 with a surrogate first.

### Static images

[Sharp LD-2023X05 p. 8, items 5 and 6](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=10) warns about image retention and loss of display data after static discharge. The English time limits disagree. The Japanese text gives two hours at normal temperature and humidity. The reference clock and enrollment screen use **one hour** as a conservative rewrite interval. Confirm the interval and effectiveness with the supplied panel revision, including at temperature extremes.

The clock uses elapsed time independent of user time edits. Changing modes also rewrites all 128 lines, including white areas that have not changed in RAM. Tap the center key after a suspected pixel upset. The hourly deadline stays independent and ordinary ticks retain partial updates. A repaint can repair stale pixels when the display still accepts data. It cannot restore a failed supply or replace correct sequencing. Static diagnostics reuse their cached results. The simulator loader sleeps between QR redraws with RTC2 compare 0 and IRQ 36 reserved. A wake before the deadline does not count as a refresh. Both paths send 128 independent lines, 2,560 bytes per rewrite, with the normal inversion circuit still running. The loader keeps the QR framebuffer in RAM while it is visible and never requests a fresh credential for a refresh. A transfer failure invokes the normal LCD fault indication. A stopped clock or a reset can still prevent redraw.

The [clock test](emulate.py) corrupts both ends of an unchanged black panel. The [loader test](../device/handoff.py) corrupts the whole QR, simulates an early wake, crosses the 24-bit counter wrap and injects a short transfer. These are scripted register and memory tests. Check real image retention, timing and current on the assembled watch.

## Switched sensors

Claim `Sensors` once at cold startup. Only the live session implements `I2c`. Share one session across several measurements to avoid repeated startup. Each new session power cycles U8 and loses sensor configuration.

```rust
use w1_nrf::{bsp::light, BusError, Sensors};

fn read(
    sensors: &mut Sensors,
    sleep_ms: impl FnMut(u16),
) -> Result<light::Sample, light::Error<BusError>> {
    let mut bus = sensors.power_on().map_err(light::Error::Bus)?;
    light::measure(&mut bus, light::Integration::Ms100, sleep_ms)
}
```

* The blocking startup allows 20 ms off and 35 ms on using conservative CPU delay loops. The [LPS22HB](https://www.st.com/resource/en/application_note/an4833-measuring-pressure-data-from-sts-lps22hb-digital-pressure-sensor-stmicroelectronics.pdf#page=6) needs at least 10 ms below 0.2 V for reset and 3 ms for boot. The [LIS2MDL](https://www.st.com/resource/en/application_note/an5069-lis2mdl-ultralowpower-highperformance-3d-magnetometer-stmicroelectronics.pdf#page=11) needs 20 ms to boot. Verify discharge below 0.2 V within 10 ms, rise to a stable rail within 15 ms, U12 startup and rapid cycling over load and temperature. The enable latch and idle bus cannot establish the actual rail voltage. Check sensor identities on every cycle.
* [TWIM](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/twim.html) table 2 specifies input, S0D1. Motion uses that configuration. For the heavier [switched pull-ups](../../studies/W1D/electrical/README.md#sensor-power), the trial uses H0D1 (stronger sink, still open drain, no internal pulls). Confirm that deviation with Nordic. Scope both sides of Q5/Q6 for low levels at 1.85 mA, rise time and shortened pulses after clock stretching. Both buses run at 100 kHz, outside the 400 kHz condition of [anomaly 219](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_219.html).
* Dropping the session disconnects idle TWIM1 and drives SENS_EN low. An unacknowledged STOP immediately requests power off and locks out the controller until reset. The peripheral stays enabled with its pins and DMA reserved because Nordic requires STOPPED before disable. Check stuck-low current, reverse leakage and recovery on hardware. Reset, abort or a deliberately forgotten guard can bypass destructor cleanup. Isolation and default-off levels must work in hardware.
* The microphone shares SENS. This adapter holds MIC_CLK low and leaves MIC_DATA disconnected. Future PDM support needs the same power owner and must quiesce the clock and DMA before releasing SENS. The bench clock probes the switched sensors only on request.

## Physical recovery

The loader checks both [UICR reset selections](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/uicr.html) for P0.18 before dispatch. It never programs them. The [key adapter](src/recovery.rs) uses the same active-low [GPIO](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/gpio.html) inputs as the clock. All three come from one port snapshot. Ordinary boots do not start a recovery timer.

On an empty journal, KEY2 at reset selects [first activation](../README.md#run-the-actual-thumb-binaries). Release all keys, press only KEY2 again for at least one second after debounce, then release. The loader waits for a new reset on timeout, a held button or an incomplete gesture. It rechecks simulated write power after consent, clock startup, the last entropy sample and the first inversion tick. A committed wipe intent follows its own resume path.

For a watch with an owner, use these steps.

1. Hold the middle key (KEY2) alone as reset is released to bypass the app. Entry alone preserves the owner. For a wipe, keep holding through crystal startup, then release all keys.
2. Press the upper and lower keys (KEY1 and KEY3) together. Both must settle within half a second of the first press. Keep holding for five seconds after debounce. Any observed break during the hold cancels it.
3. Release both keys. Only a stable final release returns a duration to the [recovery policy](../recovery/README.md). A second middle-key press after the initial release cancels the gesture. A stuck key, a timeout or any timing fault cannot authorize erasure. Reset to try again.

The [32.768 kHz crystal](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/clock.html) feeds [RTC1](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rtc.html) at 1024 Hz with prescaler 31. The loader polls for at most 15 nominal seconds after timer start, allowing 22 ticks for each stable transition and discounting a partial tick from the hold. It rejects a wrong clock source, a stalled counter, rollover or a gap over four ticks. Every return after START requests STOP. The LCD can reuse the running crystal with its separate RTC2.

Host tests inject switch traces and counter faults. Polling misses edges between samples. Verify the reset path, switch bounce, pull-ups, actual timing, power and clock faults on hardware. The blocking wait is for this loader prototype. A production interface still needs prompts and power qualification throughout the operation.

## Trial watchdog

The [loader](../device/src/bin/loader.rs) consumes each simulator command once so retained simulator inputs cannot replay the upload on timeout. If RUNSTATUS is already set at entry, the loader refuses flash work and waits for reset. Nordic's [reset table](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/power.html) shows that CPU lockup and software reset can leave WDT running. A watchdog or pin reset clears it. An unknown timer configured to pause in sleep may require a pin reset. The same table states that watchdog reset is unavailable in System OFF. The trial assumes System ON. A privileged application can still enter System OFF or reload the watchdog.

Only after the journal has spent the trial does [the adapter](src/watchdog.rs) start the external 32.768 kHz crystal. This avoids starting [WDT](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/wdt.html) on the fallback RC oscillator. CRV = 131071 gives a nominal four seconds. RR0 is the sole reload request and no firmware in this demo feeds it. CONFIG = 1 keeps counting during WFI and permits a debugger halt to pause the timer. The loader reads back all settings and requires RUNSTATUS before setting VTOR. A failed start blocks handoff until reset. The next ordinary boot rolls back. Confirmed boots leave WDT idle.

Four seconds is a test window. A healthy trial also expires unless the fixture observes its health and supplies a confirmation on a new cold boot. [Renode](../device/run.py) exercises a real timer expiry in its model, but models CONFIG as a dummy register. [Unicorn](../device/handoff.py) checks register order and failure handling without modeling elapsed watchdog time. Neither provides a production confirmation service. A privileged application could reload RR0 or overwrite the journal. Protect both before running untrusted apps. Bench-test sleep, lockup, timeout accuracy, reset sources, panel behavior and power loss on hardware after qualification.

## Enrollment entropy

Use separate blocks for owner credentials and [link challenges](../ble/README.md#bind-the-service). The simulated connection requests its own block before opening the gate, releases the guard and rechecks write power. Never expose RNG samples on the link.

The [adapter](src/entropy.rs) requests 32 bytes from the [nRF52840 RNG](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/rng.html). It disables the RNG interrupt, enables DERCEN bias correction and uses the VALRDY → STOP shortcut to hold each byte until the CPU reads it. Configuration readback and a verified clear before each START guard against stale output. The time per byte is unpredictable. A 640,000-poll limit per byte bounds software work. Check actual latency across supply, temperature and concurrent loads before selecting a production limit.

Every return requests STOP, removes the shortcut and clears VALRDY. Reject failed configuration, stale or missing ready events and constant output. Never derive a replacement seed from public identifiers or a timer. Rejecting a constant stream only catches a simple fault. The deterministic fixtures cannot establish entropy quality, uniqueness or device security.

Borrow `seed.as_bytes()` only for committing the owner and drawing the enrollment QR. Dropping the guard issues volatile zero writes to its current buffer, including a partial fill on error. This cannot clear prior moves, stack spills, signing state, RNG VALUE, display buffers, retained RAM or visible pixels. Reset and abort can skip destructors. The simulator [handoff](../device/src/handoff.s) runs from flash on every successful dispatch. It overwrites SRAM, including the stack and upload buffer, and clears r0–r12 and LR apart from the public Thumb entry address in r1. The test fixture registers, LCD capture and RNG stimuli live outside MCU SRAM. The loader assumes reset-state DMA, masked interrupts, no NMI and an unused FPU. The separate LCD clear below cannot guarantee physical erasure. The handoff still lacks FPU and general peripheral scrubbing and application isolation. Before deployment, qualify the entropy source and ensure no prior enrollment data reaches the next application, including on a reset during display.

## Display memory at handoff

[Sharp LD-2023X05, p. 14, note 4-1](https://www.sharpsde.com/fileadmin/products/Displays/Specs/LS013B7DH03_17Oct23_Spec_LD-2023X05.pdf#page=16) says that lowering DISP shows white while retaining the pixel data. If the display stays powered during an MCU reset, raising DISP could reveal an earlier enrollment QR.

The [simulated loader](../device/src/bin/loader.rs) uses [boot_if](../recovery/src/lib.rs) to request an all-clear with DISP and EXTCOMIN low before every verified application launch. It checks [SPIM2](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/spim.html) configuration, completion and byte count, disables the peripheral, resets the TX pointer and count, clears completion events and disconnects SCK and MOSI. GPIO holds the display inputs low. The clock performs its own clear before enabling display and inversion.

A failed transfer blocks this launch until reset, without arming the trial watchdog or spending a staged attempt. A previous unconfirmed trial still rolls back. Physical recovery, a pending wipe and enrollment do not depend on this handoff check. A reset that stays in recovery can leave the panel blank with the old pixels still stored.

[Unicorn](../device/handoff.py) checks the simulated panel at the application’s first instruction, including a retry after a stalled transfer and a short one. The physical link is write-only. A completed transfer cannot detect an unplugged, marginal or unpowered LCD. Keep the private activation hold. Test reset during QR rendering, before and during the clear, while waiting for an upload and on watchdog expiry. Look for any old pixels when DISP returns. Require physical evidence of the rail, timing and display behavior before deployment.
