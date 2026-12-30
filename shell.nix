let
  rust-overlay = import (fetchTarball {
    url = "https://github.com/oxalica/rust-overlay/archive/1f26bb4b0f4cecf7c26719a27b80a581808b037b.tar.gz";
    sha256 = "01860l9glz6aij75k9yc5gmnj8kznsgavwfr8gb05diavbsmnr5k";
  });
  pkgs = import (fetchTarball {
    url = "https://github.com/NixOS/nixpkgs/archive/c4761e97a7a1219b83355ea42658cecc5f6d9b40.tar.gz";
    sha256 = "1wdk360yldpzlaqhg5y37k404m3xggd65mcw0zgqxk0mf4r19hp4";
  }) { overlays = [ rust-overlay ]; };
  kicad = pkgs.kicad-small;
  pcbnew = pkgs.writeShellScript "pcbnew-python" ''
    PYTHONPATH=${kicad.base}/${pkgs.python3.sitePackages} exec ${
      pkgs.python3.withPackages (p: [ p.wxpython ])
    }/bin/python3 "$@"
  '';
in
pkgs.mkShell {
  packages = [
    kicad
    pkgs.inkscape
    pkgs.ngspice
    pkgs.blender
    pkgs.imagemagick
    pkgs.renode
    pkgs.gcc-arm-embedded
    (pkgs.rust-bin.fromRustupToolchainFile ./W1C/firmware/rust-toolchain.toml)
    pkgs.nodejs_24
    pkgs.python312
  ];
  PCBNEW_PYTHON = pcbnew;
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
