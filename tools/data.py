"""Produce the case and circuit board assets used by the W1 web viewer."""

import base64
import csv
import io
import json
import math
import subprocess
from pathlib import Path

import trimesh
from PIL import Image, ImageDraw, ImageOps
from shapely.geometry import Point, Polygon

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "W1C"
STUDIES = ROOT / "studies"
BOARDS = [REF, STUDIES / "W1C-2L", STUDIES / "W1C-Compact-4L", STUDIES / "W1C-Compact-2L"]


def image_url(image):
    f = io.BytesIO()
    image.save(f, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(f.getvalue()).decode("ascii")


def geometry(mesh):
    return [mesh.vertices.round(5).tolist(), mesh.faces.tolist()]


def flex():
    """Rev C flex centerline in millimeters, following W1C/src/case.py."""
    R = 0.58
    top = 0.85
    bot = -1.65
    start = 22.80
    off = 20.55
    path = [(off, top), (start, top)]
    for i in range(1, 17):
        a = i * math.pi / 32
        path.append((start + R * math.sin(a), top - R + R * math.cos(a)))
    for i in range(17):
        a = i * math.pi / 32
        path.append((start + R * math.cos(a), bot + R - R * math.sin(a)))
    bend = top - bot + (math.pi - 2) * R + start - off
    path.append((start - (13.63 - bend), bot))
    return path


def export_layers(board, compact):
    plots = Path(board.name)
    plots.mkdir(exist_ok=True)
    layers = ["B.Cu", "F.Cu", "F.Mask", "F.Silkscreen"]
    subprocess.run(
        [
            "kicad-cli",
            "pcb",
            "export",
            "svg",
            "-l",
            ",".join(layers),
            "--page-size-mode",
            "2",
            "--exclude-drawing-sheet",
            "--black-and-white",
            "--mode-multi",
            "-o",
            str(plots),
            board / "pcb/W1.kicad_pcb",
        ],
        check=True,
    )
    # Both layouts share the same top-left position and 40 pixels per mm.
    width = 1760 if compact else 1920
    for layer in layers:
        base = plots / ("W1-" + layer.replace(".", "_"))
        subprocess.run(
            [
                "inkscape",
                base.with_suffix(".svg"),
                "-w",
                str(width),
                "-o",
                base.with_suffix(".png"),
            ],
            check=True,
        )
    return plots


def copper(board, plots, side):
    def alpha(suffix):
        return Image.open(plots / f"W1-{suffix}.png").getchannel("A")

    mask = alpha(side + "_Cu")
    pic = Image.new("RGB", mask.size, "#09382e")
    pic.paste("#187555", mask=mask)
    if side == "F":
        pic.paste("#e4b45f", mask=alpha("F_Mask"))
        pic.paste("#eeeac9", mask=alpha("F_Silkscreen"))
    dr = ImageDraw.Draw(pic)
    with (board / "pcb/route.out").open() as routes:
        for line in routes:
            _, layer, *coords = line.split()
            if layer != "V":
                continue
            x, y = map(float, coords)
            x = round((x + 13) * 40)
            y = round((y + 24) * 40)
            dr.ellipse((x - 9, y - 9, x + 9, y + 9), fill="#317c58")
            dr.ellipse((x - 5, y - 5, x + 5, y + 5), fill="#04261e")
    if side == "B":
        pic = ImageOps.mirror(pic)
    return pic.quantize(96, dither=Image.Dither.NONE)


def main():
    data = {"QR": image_url(Image.open(REF / "checks/demo.png"))}
    for key in ["Shell", "Back", "Lens", "Board"]:
        data[key] = geometry(trimesh.load(REF / "mechanical" / (key + ".stl")))
    data["print"] = json.loads(Path("print.json").read_text())
    with (REF / "pcb/BOM.csv").open(newline="") as bom:
        data["bom"] = list(csv.reader(bom))[1:]
    data["flex"] = flex()
    outline = json.loads((BOARDS[2] / "pcb/outline.json").read_text())
    shape = Polygon([(9 - x, -y) for x, y in outline]) - Point(-1.2, 12.54).buffer(0.25)
    data["Small"] = geometry(
        trimesh.creation.extrude_polygon(shape, 0.8, engine="earcut").apply_translation(
            [0, 0, -0.8]
        )
    )
    for j, board in enumerate(BOARDS):
        plots = export_layers(board, j >= 2)
        for side in ["B", "F"]:
            layer = copper(board, plots, side)
            data[side + str(j)] = image_url(layer)
            if j == 0 and side == "B":
                layer.save("pcbface.png", optimize=True)
    Path("d.json").write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main()
