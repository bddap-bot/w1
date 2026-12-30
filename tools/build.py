"""Rebuild the W1 print, self-contained viewers and optional studio image."""

import argparse
import base64
import csv
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / "dist"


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
    esbuild = node_modules / ".bin" / ("esbuild.cmd" if os.name == "nt" else "esbuild")
    run(esbuild, HERE / "app.js", "--bundle", "--minify", "--outfile=app.min.js")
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
