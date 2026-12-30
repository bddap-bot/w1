"""Rebuild the W1 print, self-contained viewers and optional studio image."""

import argparse
import base64
import csv
import gzip
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "dist"
ESBUILD = HERE / "node_modules/.bin" / ("esbuild.cmd" if os.name == "nt" else "esbuild")
BOARDS = (
    ROOT / "W1C",
    ROOT / "studies/W1C-2L",
    ROOT / "studies/W1C-Compact-4L",
    ROOT / "studies/W1C-Compact-2L",
)
PARTS = ("Shell", "Back", "Lens", "Board")


def check_inputs(target):
    """Explain how to prepare missing inputs before starting an expensive build."""
    steps = []
    if target in ("all", "power") and not (ROOT / "studies/Power/sweep.csv").is_file():
        steps.append("(cd studies/Power && python3 study.py)")
    if target in ("all", "watch", "render"):
        if not ESBUILD.is_file():
            steps.append("npm --prefix tools ci")
        for board in BOARDS:
            files = ("W1.kicad_pcb", "BOM.csv", "outline.json")
            if not all((board / "pcb" / name).is_file() for name in files):
                steps.append(f"bash {board.relative_to(ROOT)}/src/rebuild.sh")
        if not all((ROOT / "W1C/mechanical" / f"{name}.stl").is_file() for name in PARTS):
            steps.append("python3 W1C/src/case.py")
        if not (ROOT / "W1C/checks/demo.png").is_file():
            steps.append("python3 W1C/src/qr.py")
        programs = ["kicad-cli", "inkscape"]
        if target == "render":
            programs.append("blender")
        missing = [program for program in programs if not shutil.which(program)]
        if missing:
            raise SystemExit(f"Missing from PATH: {', '.join(missing)}. See tools/README.md.")
    if steps:
        raise SystemExit(
            "Missing build inputs. Run these commands from the repository root first:\n  "
            + "\n  ".join(steps)
            + "\nOr use 'make viewers' for the complete viewer build. See tools/README.md."
        )


def run(*args):
    subprocess.run(args, cwd=OUT, check=True)


def power():
    with (ROOT / "studies/Power/sweep.csv").open(newline="") as source:
        records = csv.reader(source)
        next(records)
        rows = [[float(v) if v and i != 3 else v for i, v in enumerate(row)] for row in records]
    if len(rows) != 684:
        raise ValueError("Expected all 684 power scenarios")
    template = (HERE / "power.html").read_text(encoding="utf-8")
    payload = json.dumps(rows).replace("<", r"\u003c")
    (OUT / "W1C-Power-Lab.html").write_text(template.replace("__ROWS__", payload), encoding="utf-8")


def watch():
    run(sys.executable, HERE / "data.py")
    node_modules = HERE / "node_modules"
    run(ESBUILD, HERE / "app.js", "--bundle", "--minify", "--outfile=app.min.js")
    packed = gzip.compress((OUT / "d.json").read_bytes(), compresslevel=6, mtime=0)
    payload = base64.b64encode(packed).decode("ascii")
    js = (OUT / "app.min.js").read_text(encoding="utf-8").replace("___DATA___", payload)
    licenses = "\n".join(
        (node_modules / name / "LICENSE").read_text(encoding="utf-8")
        for name in ["fflate", "three"]
    )
    code = "/*\n" + licenses + "\n*/\n" + js.replace("</script", r"<\/script")
    document = (HERE / "base.html").read_text(encoding="utf-8").replace("__SCRIPT__", code)
    (OUT / "W1C-Watch-Lab.html").write_text(document, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target", nargs="?", choices=("all", "watch", "power", "print", "render"), default="all"
    )
    target = parser.parse_args().target
    check_inputs(target)
    OUT.mkdir(exist_ok=True)
    if target in ("all", "power"):
        power()
    if target != "power":
        run(sys.executable, HERE / "mock.py")
        run(sys.executable, HERE / "prusa.py", "W1C-Four-Color.3mf", "W1C-PrusaSlicer.3mf")
    if target in ("all", "watch", "render"):
        watch()
    if target == "render":
        run("blender", "-b", "--python-exit-code", "1", "-P", HERE / "studio.py")
    print(f"Build complete in {OUT}")


if __name__ == "__main__":
    main()
