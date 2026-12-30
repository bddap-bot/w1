# Third-party notices

The standalone Watch Lab bundles [Three.js](https://github.com/mrdoob/three.js) and [fflate](https://github.com/101arrowz/fflate). Their MIT notices are in the HTML file and in [licenses/three.txt](licenses/three.txt) and [licenses/fflate.txt](licenses/fflate.txt).

The PCB designs use standard [KiCad footprints](https://gitlab.com/kicad/libraries/kicad-footprints). KiCad publishes its library data under CC BY-SA 4.0 with an [exception for electronic designs and their generated outputs](https://www.kicad.org/libraries/license/). This repository does not distribute the standalone library collection.

The D2 Virtual Watch includes a WebAssembly build of the Rust simulation. Its offline HTML embeds the third-party crate notices and the project license. Fit Lab also embeds Three.js and fflate with their notices.

Third-party development tools, Rust crates and npm dependencies keep their own licenses. The build uses a local Renode installation for its nRF52840 platform model. The generated model copy, compiled binaries and development toolchains are excluded.
