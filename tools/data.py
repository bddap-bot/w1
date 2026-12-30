"""Produce the case and circuit board assets used by the W1 web viewer."""

import base64
import csv
import io
import json
import subprocess

import trimesh
from PIL import Image, ImageDraw, ImageOps

from build import BOARD, OUT, PARTS


def image_url(image):
    f = io.BytesIO()
    image.save(f, format="PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(f.getvalue()).decode("ascii")


def geometry(mesh):
    return [mesh.vertices.round(5).tolist(), mesh.faces.tolist()]


def export_layers():
    plots = OUT / BOARD.name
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
            BOARD / "pcb/W1.kicad_pcb",
        ],
        check=True,
    )
    width = 48 * 40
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


def copper(plots, side):
    def alpha(suffix):
        return Image.open(plots / f"W1-{suffix}.png").getchannel("A")

    mask = alpha(side + "_Cu")
    pic = Image.new("RGB", mask.size, "#09382e")
    pic.paste("#187555", mask=mask)
    if side == "F":
        pic.paste("#e4b45f", mask=alpha("F_Mask"))
        pic.paste("#eeeac9", mask=alpha("F_Silkscreen"))
    dr = ImageDraw.Draw(pic)
    with (BOARD / "pcb/route.out").open() as routes:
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
    if not (OUT / "print.json").is_file():
        raise SystemExit("Missing print meshes. Run make viewers from the repository root.")
    data = {"QR": image_url(Image.open(BOARD / "checks/demo.png"))}
    for key in PARTS:
        data[key] = geometry(trimesh.load(BOARD / "mechanical" / (key + ".stl")))
    data["print"] = json.loads((OUT / "print.json").read_text())
    with (BOARD / "pcb/BOM.csv").open(newline="") as bom:
        data["bom"] = list(csv.reader(bom))[1:]
    data["flex"] = json.loads((BOARD / "mechanical/flex.json").read_text())
    plots = export_layers()
    for side in ["B", "F"]:
        layer = copper(plots, side)
        data[side + "0"] = image_url(layer)
        if side == "B":
            layer.save(OUT / "pcbface.png", optimize=True)
    (OUT / "d.json").write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main()
