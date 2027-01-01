let
  rust-overlay = import (fetchTarball {
    url = "https://github.com/oxalica/rust-overlay/archive/1f26bb4b0f4cecf7c26719a27b80a581808b037b.tar.gz";
    sha256 = "01860l9glz6aij75k9yc5gmnj8kznsgavwfr8gb05diavbsmnr5k";
  });
  pkgs = import ./nixpkgs.nix { overlays = [ rust-overlay ]; };
  kicad = pkgs.kicad-small;
in
pkgs.mkShell {
  packages = [
    kicad
    pkgs.librsvg
    pkgs.gcc
    pkgs.renode
    pkgs.gcc-arm-embedded
    (pkgs.rust-bin.fromRustupToolchainFile ./rust-toolchain.toml)
    pkgs.nodejs_24
    pkgs.python312
  ];
  KICAD10_FOOTPRINT_DIR = kicad.libraries.footprints.src;
  W1_RENODE_MODEL = "${pkgs.renode}/lib/renode/platforms/cpus/nrf52840.repl";
  # The pip wheels expect these from the system.
  LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
    pkgs.stdenv.cc.cc.lib
    pkgs.zlib
    pkgs.expat
    pkgs.libGL
    pkgs.libx11
    pkgs.libxext
    pkgs.libxrender
  ];
  shellHook = ''
    root=${toString ./.}
    wanted=$(echo ${pkgs.python312} "$root" && cat "$root"/tools/{requirements,constraints}.txt)
    if [[ $wanted != "$(cat "$root/.venv/installed" 2>/dev/null)" ]]; then
      python3.12 -m venv --clear "$root/.venv" \
        && "$root/.venv/bin/pip" install -q --disable-pip-version-check -r "$root/tools/requirements.txt" \
        && echo "$wanted" > "$root/.venv/installed" \
        || exit 1
    fi
    . "$root/.venv/bin/activate"
  '';
}
