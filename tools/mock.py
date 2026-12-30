"""Build the four-colour appearance model from the reference copper paths."""

import itertools
import json
from pathlib import Path

import manifold3d as ma
import numpy as np
import shapely as sh
import trimesh as tm
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, box

from three_mf import write_3mf

un = sh.union_all


def rr(x, y, w, h, r=0):
    b = box(x - w / 2 + r, y - h / 2 + r, x + w / 2 - r, y + h / 2 - r)
    return b.buffer(r, quad_segs=12) if r else b


def dot(x, y, r):
    return Point(x, y).buffer(r, quad_segs=10)


def stick(l, w):
    return LineString(l).buffer(w / 2, quad_segs=6)


def parts(p):
    if hasattr(p, "geoms"):
        for q in p.geoms:
            yield from parts(q)
    elif not p.is_empty and p.area > 0:
        yield p


def ext(p, z, t):
    paths = []
    for a in parts(p):
        a = sh.orient_polygons(a)
        for r in [a.exterior, *a.interiors]:
            paths.append(np.asarray(r.coords)[:-1])
    return ma.CrossSection(paths).extrude(t - z).translate([0, 0, z])


def mesh(m):
    a = m.to_mesh()
    return tm.Trimesh(vertices=a.vert_properties[:, :3], faces=a.tri_verts, process=False)


def photo(reg, fn, w=48, h=45, y=1.5):
    img = Image.new("L", (int(w * 40), int(h * 40)))
    d = ImageDraw.Draw(img)
    for a in parts(reg):
        for r, col in [(a.exterior, 255)] + [(p, 0) for p in a.interiors]:
            d.polygon(
                [(round((u + w / 2) * 40), round((y + h / 2 - v) * 40)) for u, v in r.coords], col
            )
    img.save(fn)


tr = []
vs = []
for l in (Path(__file__).resolve().parents[1] / "W1C/pcb/route.out").open():
    net, side, *a = l.split()
    xy = np.array(a, dtype=float).reshape(-1, 2) * [-1, -1] + [11, 0]
    if side == "1":
        tr.append(stick(xy, 0.52))
    elif side == "V":
        vs.append(dot(*xy[0], 0.44))
print(len(tr), len(vs))
rim = rr(0, 1.25, 54, 51.5, 4)
lugs = un([rr(x, y, 3.4, 7.6, 1.15) for x in [-11.9, 11.9] for y in [28.8, -26.3]])
opening = rr(0, 1.5, 45.5, 42.5, 1)
bezel = rr(0, -5.4, 31, 34, 2)
arms = un([rr(x, y, 9, 2.6) for x in [-19, 19] for y in [-12, 6]])
vis = opening - (bezel | arms)
print("area", vis.area, "fraction", vis.area / 2142)
photo(vis, "visible.png")
# Avoid tiny clipped ends or sub-nozzle gaps
accent = un(tr + vs) & vis.buffer(-0.28)
accent = accent.buffer(0.135).buffer(-0.135).buffer(-0.22).buffer(0.22)
accent = un([q for q in parts(accent) if q.area > 0.48]).simplify(0.018)
print(len(list(parts(accent))), accent.area)
photo(accent, "brass.png")
lcd = rr(0, -3.32, 23.2, 23.2, 0.48)
# geometric digital face
ink = []
for x, n in zip([-7.9, -3.25, 3.25, 7.9], "1008"):
    if n == "1":
        ink += [
            stick([(x - 1.18, -3.38), (x + 0.08, -2.45), (x + 0.08, -8.25)], 1),
            stick([(x - 1.22, -8.25), (x + 1.4, -8.25)], 0.96),
        ]
    else:
        ink.append(rr(x, -5.35, 3.68, 6.8, 0.91) - rr(x, -5.35, 1.78, 4.98, 0.29))
        if n == "8":
            ink.append(rr(x, -5.35, 3.45, 0.91))
for y in [-4.2, -6.5]:
    ink.append(dot(0, y, 0.53))
ink += [stick([(-9.8, -10.6), (9.8, -10.6)], 0.58)]
for i in range(13):
    x = -9.55 + 19.1 * i / 12
    ink.append(stick([(x, -12.88), (x, -11.84 if i % 3 == 0 else -12.32)], 0.7))
ink += [
    stick([(-9.6, 0.5), (-6, 4.1), (-3.6, 1.7), (0.65, 5.95), (6.1, 0.5)], 0.76),
    dot(6.8, 4.4, 1.4),
    stick([(-9.6, 0.5), (9.6, 0.5)], 0.72),
]
ink = un(ink).buffer(0.16).buffer(-0.16).simplify(0.014)
photo(ink, "face.png", 24, 24, -3.32)
# supported, flat back. Board finish and ink have two .20 mm layers each.
body = (
    ext(rim | lugs, 0, 8.8)
    + ext(rim, 8.8, 9.0)
    + ext(rim - vis, 9.0, 10.8)
    + ext(bezel, 10.8, 11.8)
    + ext(bezel - lcd, 11.8, 12.6)
)
for sign in [-1, 1]:
    for y, r in [(-12, 1.1), ((2 if sign == 1 else 12), 1.1), ((-5 if sign == 1 else -4), 1.48)]:
        body -= (
            ma.Manifold.cylinder(3, r, quality=40)
            .rotate([0, 90 * sign, 0])
            .translate([25.5 * sign, y, 7.67])
        )
# slot one case with watch graphics
solids = [
    body + ext(ink, 12.2, 12.6),
    ext(vis, 9, 9.4),
    ext(accent, 9.4, 9.8),
    ext(lcd, 11.8, 12.2),
]
names = [
    "Graphite - case and digits",
    "Pine - exposed board",
    "Brass - enlarged traces",
    "Ivory - display",
]
colors = ["#243238", "#057B5B", "#EBA642", "#EFEAD7"]
geo = {}
folder = Path("Aligned-STLs")
folder.mkdir(exist_ok=True)
for i, s in enumerate(solids):
    m = mesh(s)
    print(names[i], s.status(), s.num_tri(), m.is_volume, m.volume, "pieces", len(s.decompose()))
    assert m.is_volume
    m.export(folder / (str(i + 1) + "-" + names[i].split()[0] + ".stl"))
    geo[str(i)] = [np.round(m.vertices, 5).tolist(), m.faces.tolist()]
overlap = max((s ^ t).volume() for s, t in itertools.combinations(solids, 2))
assert overlap < 1e-6, overlap
obj = ma.Manifold.batch_boolean(solids, ma.OpType.Add)
print("joined", obj.status(), len(obj.decompose()), obj.bounding_box())
assert len(obj.decompose()) == 1
Path("print.json").write_text(json.dumps(geo, separators=(",", ":")))
write_3mf("W1C-Four-Color.3mf", solids, names, colors)
