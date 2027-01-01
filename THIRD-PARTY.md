# Third-party notices

The offline assembly viewer bundles [Three.js](https://github.com/mrdoob/three.js). Its MIT notice is in the HTML file and [licenses/three.txt](licenses/three.txt).

The PCB designs use standard [KiCad footprints](https://gitlab.com/kicad/libraries/kicad-footprints). KiCad publishes its library data under CC BY-SA 4.0 with an [exception for electronic designs and their generated outputs](https://www.kicad.org/libraries/license/). This repository does not distribute the standalone library collection.

The virtual watch includes a WebAssembly build of the Rust simulation. Its offline HTML embeds the third-party crate notices and the project license.

Third-party development tools, Rust crates and npm dependencies keep their own licenses. The build uses a local Renode installation for its nRF52840 platform model. The generated model copy, compiled binaries and development toolchains are excluded.
