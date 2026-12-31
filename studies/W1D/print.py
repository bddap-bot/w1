"""Turn the Fit Lab model into one face-down, four-material wrist gauge."""
from itertools import combinations
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

import manifold3d as ma
import numpy as np
import shapely as sh
from shapely.affinity import scale
import trimesh as tm

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / 'dist/W1D'
sys.path.insert(0, str(ROOT / 'tools'))
from three_mf import write_3mf

NAMES = ['Graphite - case and ink', 'Pine - board', 'Brass - solar and flex', 'Ivory - display']
COLORS = ['#192528', '#047B64', '#EFAF40', '#E9EDD7']
SKIN = .60


def plate(region, bottom, top):
    paths = []
    for shape in sh.get_parts(sh.orient_polygons(region)):
        if shape.area:
            paths.extend(np.asarray(ring.coords)[:-1] for ring in [shape.exterior, *shape.interiors])
    return ma.CrossSection(paths).extrude(top-bottom).translate((0, 0, bottom))


def face(parts):
    def project(name):
        m = parts[name]
        return sh.union_all(sh.polygons(m.triangles[m.face_normals[:, 2] > .9, :, :2]))

    def lettering(pixels):
        # Give diagonal pixel contacts a printable neck, without closing the digit counters.
        return pixels.buffer(.29).buffer(-.29).simplify(.015)

    board = project('Board').convex_hull
    screen = project('LCD module')
    active = project('Active area')
    pv = project('SolarBIT')
    cell = project('Cells')
    artwork = project('Clock artwork')
    digits, icons = [], []
    for pixel in sh.get_parts(artwork):
        x, y = pixel.centroid.coords[0]
        if y < -6:
            if round((x - active.centroid.x) / ((active.bounds[2] - active.bounds[0] - 4) / 30)) % 2 == 0:
                icons.append(scale(pixel, xfact=1.8))
        elif y > 6:
            icons.append(scale(pixel, xfact=.80, yfact=1.25 if pixel.area < .3 else 1))
        else:
            digits.append(pixel)
    ink = lettering(sh.union_all(digits)) | sh.union_all(icons)
    mark = lettering(scale(project('W1 mark'), 1.5, 1.35))
    bars = sh.union_all([scale(p, xfact=4.5, yfact=.86) for p in sh.get_parts(project('Bus bars'))])
    ribs = []
    for rect in sh.get_parts(cell):
        x, y = rect.centroid.coords[0]
        for dy in (-2, 0, 2):
            ribs.append(sh.box(x-2.1, y+dy-.25, x+2.1, y+dy+.25))
    links = (project('Folded tail').envelope - screen) | (project('Solar end lands') - pv)
    gold = sh.union_all([bars, *ribs, links, project('RGB status'), project('Edge foil')])
    ivory = (active - ink) | mark | project('ALS bypass')
    mic = project('Mic inlet').convex_hull
    # Show the two exposed buffers in graphite and the seven small parts
    # alongside them in ivory. All features remain flush with the face.
    ivory |= sh.union_all([project(name) for name in (
        'Clock buffer bypass', 'Clock input bias', 'Data buffer bypass',
        'Microphone data bias', 'IR input bias', 'Microphone data resistor', 'IR data resistor')])
    green = board - sh.union_all([screen, pv, gold, ivory, mic, project('Ambient light'),
                                  project('Microphone clock buffer'), project('Microphone and IR buffer')])
    return green, gold, ivory


def build(parts):
    def solid(name):
        m = parts[name]
        assert m.is_volume, name
        return ma.Manifold(ma.Mesh(m.vertices.astype('f'), m.faces.astype('uint32')))

    bottom = parts['Caseback'].bounds[0, 2]
    top = parts['Clear cover'].bounds[1, 2]
    contour = sh.MultiPoint(parts['Caseback'].vertices[:, :2]).convex_hull
    core = plate(contour.envelope.buffer(-1.7).buffer(.95), bottom, top)
    case = solid('Frame') + solid('Caseback') + core
    for key in ['Key 1', 'Key 2', 'Key 3', 'Reset']:
        case += solid(key)
    case += plate(contour, parts['Frame'].bounds[1, 2], top)
    inlays = [plate(area, top-SKIN, top) for area in face(parts)]
    bodies = [case - ma.Manifold.batch_boolean(inlays, ma.OpType.Add), *inlays]
    return [m.rotate((180, 0, 0)).translate((0, 0, top)) for m in bodies], case.volume()


def main():
    scene = json.loads((OUT / 'scene.json').read_text())
    parts = {p['name']: tm.Trimesh(vertices=p['vertices'], faces=p['faces']) for p in scene['parts']}
    bodies, expected_volume = build(parts)
    assert max((a ^ b).volume() for a, b in combinations(bodies, 2)) < 1e-6
    joined = ma.Manifold.batch_boolean(bodies, ma.OpType.Add)
    assert joined.status() == ma.Error.NoError and len(joined.decompose()) == 1
    assert abs(joined.volume()-expected_volume) < 1e-4
    box = np.array(joined.bounding_box()).reshape(2, 3)
    dims = [scene[k] for k in ('width', 'height', 'depth')]
    assert np.allclose(box[1]-box[0], dims) and abs(box[0, 2]) < 1e-6
    print('Joined mm', dims, 'Volume mm³', round(joined.volume(), 2))
    files = []
    for index, (s, name) in enumerate(zip(bodies, NAMES), 1):
        mesh = s.to_mesh()
        m = tm.Trimesh(vertices=mesh.vert_properties[:, :3], faces=mesh.tri_verts, process=False)
        assert m.is_volume and m.volume > 0 and abs(m.bounds[0, 2]) < 1e-6
        path = OUT / f'{index}-{name.split()[0]}.stl'
        m.export(path)
        check = tm.load_mesh(path)
        assert check.is_volume and abs(check.volume - s.volume()) < .01, name
        files.append(path)
    model = OUT / 'W1D-Four-Color.3mf'
    write_3mf(str(model), bodies, NAMES, COLORS, title='W1 D2 Direct', bed='face')
    with ZipFile(OUT / 'W1D-Print.zip', 'w', ZIP_DEFLATED, compresslevel=9) as z:
        z.write(model, model.name)
        for path in files:
            z.write(path, 'Aligned-STLs/' + path.name)
        z.write(HERE / 'print.md', 'README.md')
        for license in ('LICENSE-MIT', 'LICENSE-APACHE'):
            z.write(ROOT / license, license)


if __name__ == '__main__':
    main()
