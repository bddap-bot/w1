# D2 loader flash adapter

This library is a bench prototype. The only public hardware entry point is `unsafe w1_nvm::claim(write_power)` on bare-metal Arm. It returns the [recovery Flash interface](../recovery/README.md). The [test loader](../device/src/bin/loader.rs) calls it under Renode and Unicorn after checking the fixture device identifier. This check guards against accidents only. All tests use simulated registers and memory. Do not flash the test program.

## Bounds and ownership

The loader must own the access control list (ACL), NVMC and the mapped update region exclusively. Keep executing code, interrupt vectors and immutable data outside that region. Prevent concurrent flash access from apps, interrupts, DMA, the radio stack and debug tools. The caller remains responsible for valid supply voltage, reset and physical isolation. The Rust address checks cannot contain arbitrary privileged code.

| Action | Allowed range, end excluded | Constraint |
| --- | --- | --- |
| Read | 0x40000–0x100000 | Exact, overflow-checked slice while idle |
| Program | 0x40000–0xe3000 | One aligned word in erased storage |
| Erase | 0x40000–0x100000 | One aligned 4 KiB page, including user pages during wipe |

Only the recovery policy selects the inactive slot and authorizes erasure of user data. The adapter cannot write loader flash, FICR or UICR. It never uses chip erase. [Nordic's FICR specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ficr.html) defines the three startup checks for part 0x52840, page size 4096 and page count 256.

## Loss of write power

The loader supplies a bounded check of write power. For every word and page the adapter samples it before enabling NVMC, after the mode change just before issuing the command, and after returning to read mode and checking the result. A refusal invalidates the adapter until reset, even if the next sample would pass. If the operation already ran, its result may be durable. Never infer rollback from a missing acknowledgement. Inspect the journal on reboot.

The simulator uses a volatile fixture flag. [Mock tests](src/tests.rs) reject one sample at each boundary of both operations. [Unicorn](../device/handoff.py) withdraws permission during display clearing, ACL setup and both early and final confirmation words. [Interactive tests](../device/interactive.py) interrupt a packet and the first page of a resumed wipe. A physical implementation still needs a power supervisor, enough reserve to finish an operation in flight and reset tests during that interval. Polling can miss a short dip.

**nRF52840 [anomaly 242](https://docs.nordicsemi.com/r/bundle/errata_nrf52840_rev3/page/err/nrf52840/rev3/latest/anomaly_840_242.html).** A power warning during flash erase or programming can hang affected CPUs. Keep the [POWER comparator](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/power.html) disabled throughout loader flash ownership. Require POFCON bit 0 clear and EVENTS_POFWARN clear when claiming the controller and at every admission check. Refuse a pending event even with the comparator off. Leave it intact and require reset. No callback, interrupt or other writer may re-enable the comparator. A clear event does not prove the rail is healthy.

The tests inject both register states at boot and before writing the trial marker. They also inject a late warning during NVMC mode selection and require restoration of read mode without issuing a flash command. Verify silicon build codes, independent supply monitoring and the full reset path on hardware. The emulator does not reproduce a physical CPU hang.

## Application write protection

After the final journal write and before arming the watchdog or entering either slot, the loader consumes the adapter with `LoaderFlash::protect_for_app`. It uses the [nRF52840 ACL](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/acl.html) with permission 1 to allow execution and reads and block flash writes and page erases. Each region covers at most half the 1 MiB of flash. End addresses are exclusive.

| Region | Start | End | Length | Application use |
| --- | ---: | ---: | ---: | --- |
| ACL 0 | 0x00000 | 0x80000 | 512 KiB | Read and execute |
| ACL 1 | 0x80000 | 0xe3000 | 396 KiB | Read and execute |
| User data | 0xe3000 | 0x100000 | 116 KiB | No loader ACL restriction |

Check all eight entries for reset values before using flash. Write the start address even for the region at zero. Check both extents before enabling each permission and read both complete entries back before launch. Nordic specifies a two-cycle activation delay. The CPU performs barrier instructions and multiple volatile reads before dispatch. A failure leaves the app stopped until reset. A spent trial rolls back on the next healthy boot. Reapply the ACL on every handoff.

The [Unicorn harness](../device/handoff.py) checks all six writes and the complete map before either clock runs. It injects stale state and missing nonzero fields, then checks rollback after the final permission fails. The Renode fixture models the register bank with RAM, clearing it when each boot consumes the simulator command. Neither proves physical write-once or fault behavior. A dropped write of address zero is indistinguishable from its reset value on readback.

Verify the actual memory boundaries, reset sources, blocked write and erase behavior, and app storage on a dedicated engineering sample under an approved procedure. This check covers ordinary flash accesses. UICR, whole-chip erase, debug access, peripheral privileges and trusted confirmation still require separate qualification. A privileged application can still disrupt recovery.

## Before hardware integration

The [NVMC reference](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nvmc.html) defines READY, CONFIG, ERASEPAGE, write count and timing. The adapter polls READY, enables one operation, restores read mode and checks the resulting word or entire page with volatile reads. It refuses to program a previously changed word. Restore failures, readback mismatches and busy timeouts during mutation invalidate the handle. Reset before continuing. If READY stays low, the adapter avoids further configuration writes and the controller may remain write-enabled until reset.

Code executing from flash can stall during programming. The poll limit bounds software iterations only. A separate watchdog must cover stalls. With HFXO the specified maxima are 41 µs per word and 85 ms per page. Erasing a full 80-page slot at that bound takes **6.8 seconds** before software overhead or programming. The blocking transfer API now erases each additional page when first written. A single page erase can still block a radio deadline. Move erases into scheduled work and provide explicit backpressure before integrating a BLE stack. Keep display inversion running independently, or shut the panel down correctly. Verify actual battery sag, timing, flash endurance, access protection and interruption behavior on silicon.

## Reproduce from firmware/

```sh
cargo test --locked --release -p w1-nvm -p w1-recovery
cargo build --locked --release -p w1-nvm --target thumbv7em-none-eabihf
```

The [mock tests](src/tests.rs) check command order, busy polling, chip identification, alignment, bounds, erased-word enforcement, ignored register writes, incomplete erase and an interrupted second application install. The [CPU tests](../README.md) execute the Arm volatile accesses with immediate simulated readiness. Unicorn checks erase and program modes, address bounds and erased-word preconditions. Real flash timing and electrical behavior remain unmeasured.
