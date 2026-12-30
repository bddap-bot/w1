# D2 loader flash adapter

This library is a bench prototype. The only public hardware entry point is `unsafe w1_nvm::claim()` on bare-metal Arm. It returns the [recovery Flash interface](../recovery/README.md). The [test loader](../device/src/bin/loader.rs) calls it under Renode and Unicorn after checking the fixture device identifier. This check guards against accidents only. All tests use simulated registers and memory. Do not flash the test program.

## Bounds and ownership

The loader must own NVMC and the mapped update region exclusively. Keep executing code, interrupt vectors and immutable data outside that region. Prevent concurrent flash access from apps, interrupts, DMA, the radio stack and debug tools. The caller remains responsible for valid supply voltage, reset and physical isolation. The Rust address checks cannot contain arbitrary privileged code.

| Action | Allowed range, end excluded | Constraint |
| --- | --- | --- |
| Read | 0x40000–0x100000 | Exact, overflow-checked slice while idle |
| Program | 0x40000–0xe3000 | One aligned word in erased storage |
| Erase | 0x40000–0x100000 | One aligned 4 KiB page, including user pages during wipe |

Only the recovery policy selects the inactive slot and authorizes erasure of user data. The adapter cannot write loader flash, FICR or UICR. It never uses chip erase. [Nordic's FICR specification](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/ficr.html) defines the three startup checks for part 0x52840, page size 4096 and page count 256.

## Before hardware integration

The [NVMC reference](https://docs.nordicsemi.com/r/bundle/ps_nrf52840/page/nvmc.html) defines READY, CONFIG, ERASEPAGE, write count and timing. The adapter polls READY, enables one operation, restores read mode and checks the resulting word or entire page with volatile reads. It refuses to program a previously changed word. Restore failures, readback mismatches and busy timeouts during mutation invalidate the handle. Reset before continuing. If READY stays low, the adapter avoids further configuration writes and the controller may remain write-enabled until reset.

Code executing from flash can stall during programming. The poll limit bounds software iterations only. A separate watchdog must cover stalls. With HFXO the specified maxima are 41 µs per word and 85 ms per page. Erasing a full 80-page slot at that bound takes **6.8 seconds** before software overhead or programming. The blocking transfer API now erases each additional page when first written. A single page erase can still block a radio deadline. Move erases into scheduled work and provide explicit backpressure before integrating a BLE stack. Keep display inversion running independently, or shut the panel down correctly. Verify actual battery sag, timing, flash endurance, access protection and interruption behavior on silicon.

## Reproduce from firmware/

```sh
cargo test --locked --release -p w1-nvm -p w1-recovery
cargo build --locked --release -p w1-nvm --target thumbv7em-none-eabihf
```

The [mock tests](src/tests.rs) check command order, busy polling, chip identification, alignment, bounds, erased-word enforcement, ignored register writes, incomplete erase and an interrupted second application install. The [CPU tests](../README.md) execute the Arm volatile accesses with immediate simulated readiness. Unicorn checks erase and program modes, address bounds and erased-word preconditions. Real flash timing and electrical behavior remain unmeasured.
