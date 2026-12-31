# Build and publish W1 D2

Start in the root of a clean checkout without spaces in the path. [shell.nix](shell.nix) pins the development tools. Use `nix-shell --run 'make check simulate verify'`. With individual tools, install Python 3.12, Bash, Make, a C++17 compiler, Node 24, npm, rustup, Arm GNU binutils, Renode 1.17.1 and KiCad CLI 10.0.9. The repository selects Rust and the Thumb and Wasm targets.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r tools/requirements.txt
make check
make simulate
make verify
python3 -m http.server --directory dist/pages
```

- `make check` runs Rust host tests. `make simulate` builds for Cortex-M4 and runs [the Renode and Unicorn suites](firmware/README.md) and synthetic QR checks. Set `W1_RENODE_MODEL` to the absolute path of Renode’s nrf52840.repl if necessary.
- `make preview` builds CAD, electrical files, print models and both offline labs. Check the output with `(cd dist/preview && sha256sum -c SHA256SUMS.txt)`. Archives can differ between builds. The manifest belongs to that specific build.
- Both fit and electrical archives carry the [first-article checks](studies/W1D/electrical/first-article.md), [pack wiring and pinout](studies/W1D/assembly.md#j3-and-the-pack-lead) and related hardware notes. Extract the entire archive to follow links offline. The electrical archive also includes the three offline trace commands and their shared modules. Their links open local files. Other code links open the source revision used for that build. Verify the release checksum and extract to an empty directory. The capture tools require only Python 3.12 and its standard library. Run the commands in the notes from the root of the extracted archive. Packaging exercises each command in a temporary directory using the allowlisted sources and synthetic traces. Both packaging and Pages staging verify the archive copies against those sources.
- `make verify` also runs KiCad ERC, compares the exported terminals, checks every PCB reference, copper layer and filled plane and stages the site. Generated reports and the schematic PDF are under `dist/W1D/electrical/`. The board check rejects open connections and DRC warnings. Pages staging compares the packaged board, rules, schematic, libraries, design data and BOM against the generated files. Running `make verify` repeats that comparison after the independent KiCad pass. The electrical check compares six USB tables in the power review against the modeled values before packaging. The electrical archive includes `checks.json` and, for verified builds, the ERC report and schematic PDF. This is an engineering preview. Do not fabricate electronics, fit a live cell or program hardware from it.

## Publication

[Checks](.github/workflows/checks.yml) is read-only on pull requests. [D2 preview](.github/workflows/pages.yml) builds on main and on the optional validation/d2 branch. Only main can publish releases and deploy Pages. Manual dispatch is also available. The build uses Ubuntu’s Nix client to copy the signed binary closure for KiCad without 3D models, using the same [Nixpkgs revision](nixpkgs.nix) as the development shell. If the closure is unavailable the build fails before packaging. The read-only job builds with locked dependencies, validates the emulator archive digest, runs tests, and compares the staged labs to the standalone HTML.

A separate job has contents write permission. It checks the current branch tip, validates the file allowlist and checksum manifest, then publishes a prerelease tagged `d2-<full commit SHA>`. It never checks out source or executes the downloaded files. Retries verify the two HTML assets instead of replacing them. Only the deployment job can write Pages and request an OIDC token. Restrict the github-pages environment to main. The deployment serves the new labs at [fit/](https://bddap-bot.github.io/w1/fit/) and [virtual/](https://bddap-bot.github.io/w1/virtual/). The [board inspector](https://bddap-bot.github.io/w1/board/) is the standalone Board.html extracted from the checked electrical archive. Old lab bookmarks redirect to current material.

After deployment a job with no repository permissions downloads every public asset over HTTPS. It reconstructs the manifest and compares a fresh publication to the build. On a retry the original archives may have different ZIP timestamps. Both paths compare the two standalone labs and the board inspector to the build and to the live site. The check retries stale Pages responses and verifies both print links. A failure can leave a live publication that needs investigation. Check the failing URL against the commit tag before retrying the workflow.

Keep generated outputs in the release and out of Git. Recover earlier designs from their Git tags. The current [review](studies/W1D/review.md) tracks the work still required for a hardware release.
