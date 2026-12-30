"""Package only declared release files. Never ship test firmware or fab exports."""
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from zipfile import ZIP_DEFLATED, ZipFile

from build import BOARDS, OUT, ROOT

DIST = ROOT / "dist"
BASE = ROOT / "W1C"
COMMON = ["LICENSE", "LICENSE-MIT", "LICENSE-APACHE", "THIRD-PARTY.md",
          "licenses/fflate.txt", "licenses/three.txt"]


def bundle(name, files):
    dest = DIST / f"W1C-{name}.zip"
    with ZipFile(dest, "w", compression=ZIP_DEFLATED) as archive:
        for relative, path in sorted(files.items()):
            if not path.is_file() or path.is_symlink() or not path.stat().st_size:
                raise ValueError(f"Missing or invalid release input {path}")
            archive.write(path, relative)
    with ZipFile(dest) as archive:
        if archive.testzip():
            raise ValueError(f"Corrupt ZIP {dest}")
    return dest


def paths(names):
    return {name: ROOT / name for name in [*COMMON, *names]}


def main():
    DIST.mkdir(exist_ok=True)
    labs = paths([])
    for name in ["W1C-Power-Lab.html", "W1C-Watch-Lab.html", "assembly.jpg"]:
        labs[name] = OUT / name
    mock = paths([])
    mock["README.md"] = ROOT / "downloads/README.md"
    for name in ["W1C-Four-Color.3mf", "W1C-PrusaSlicer.3mf"]:
        mock[name] = OUT / name
    for part in ["1-Graphite", "2-Pine", "3-Brass", "4-Ivory"]:
        name = f"Aligned-STLs/{part}.stl"
        mock[name] = OUT / name

    case = paths(["W1C/README.md", "W1C/checks/fit.txt"])
    for part in ["Board", "Shell", "Back", "Lens", "W1C", "FitDummy", "GlassDummy"]:
        for ext in ["stl", "step"]:
            if (part == "W1C" and ext == "stl") or (part.endswith("Dummy") and ext == "step"):
                continue
            name = f"W1C/mechanical/{part}.{ext}"
            case[name] = ROOT / name

    hardware = paths(["studies/README.md", "W1C/checks/Board.png", "W1C/checks/PartsSide.png"])
    checks = paths(["W1C/README.md", "studies/README.md", "W1C/firmware/README.md"])
    for directory in BOARDS:
        board = directory.relative_to(ROOT).as_posix()
        hardware[f"{board}/README.md"] = directory / "README.md"
        for name in ["W1.kicad_pro", "W1.kicad_sch", "W1.kicad_sym", "W1.kicad_pcb",
                     "sym-lib-table", "fp-lib-table", "BOM.csv", "Pads.csv", "Placement.csv"]:
            hardware[f"{board}/pcb/{name}"] = directory / "pcb" / name
        reports = ["drc.txt", "erc.txt", "parity.txt"]
        if directory == BASE:
            reports += ["audit.txt", "cuts.txt", "fit.txt", "link.txt", "renode.txt",
                        "qr.txt", "demo.png", "summary.txt", "supply.csv", "tuning.csv"]
        else:
            reports.append("compare.txt")
        for name in reports:
            checks[f"{board}/checks/{name}"] = directory / "checks" / name
    for name in ["normal.cir", "wake.cir", "summary.txt", "sweep.csv"]:
        checks[f"studies/Power/{name}"] = ROOT / "studies/Power" / name

    pdf = DIST / "W1C-Schematic.pdf"
    copyfile(BASE / "checks" / pdf.name, pdf)
    if not pdf.read_bytes().startswith(b"%PDF-"):
        raise ValueError("Missing schematic")
    artifacts = [bundle("Labs", labs), bundle("Print", mock), bundle("Mechanical", case),
                 bundle("Hardware", hardware), bundle("Checks", checks), pdf]
    with (DIST / "SHA256SUMS.txt").open("w") as manifest:
        for path in sorted(artifacts):
            print(sha256(path.read_bytes()).hexdigest(), path.name, sep="  ", file=manifest)
    print(f"Release files and SHA256SUMS.txt written to {DIST}")


if __name__ == "__main__":
    main()
