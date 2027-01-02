"""Build the offline viewer and printer files from the same checked solids."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import cadquery as cq
import numpy as np
import trimesh

import draw
from inspect_parts import catalog
from watch import OUT, ROOT, closed, fit, model, charging


def printing(frame):
    assert len(frame.Solids()) == 1
    b = frame.BoundingBox()
    on_bed = frame.translate((-b.xmin, -b.ymin, -b.zmin))
    for ext in ('stl', '3mf'):
        path = OUT/f'frame.{ext}'
        cq.exporters.export(on_bed, str(path), exportType=ext.upper(), tolerance=.01)
        if ext == 'stl':
            mesh = trimesh.load_mesh(path)
        else:
            with ZipFile(path) as z:
                root = ET.fromstring(z.read('3D/3dmodel.model'))
            assert root.get('unit') == 'millimeter'
            mesh = trimesh.Trimesh([[float(e.attrib[k]) for k in 'xyz']
                                    for e in root.iterfind('.//{*}vertex')],
                                   [[int(e.attrib['v'+k]) for k in '123']
                                    for e in root.iterfind('.//{*}triangle')])
        assert mesh.is_volume and abs(mesh.volume-frame.Volume()) < 1
        assert np.allclose(mesh.bounds[0], 0, atol=.001)
        print(path.name, 'closed mesh', len(mesh.faces), 'triangles', mesh.extents.round(3), 'mm')


def viewer(meshes, parts):
    worn, cable = closed(meshes), charging(meshes)
    data = [{'name': n, 'color': draw.color(n), 'worn': n in worn, 'cable': n in cable,
             'points': m.vertices.round(4).flatten().tolist(),
             'faces': m.faces.flatten().tolist()} for n, m in meshes.items()]
    data = dict(meshes=data, **catalog(meshes, parts))
    here = Path(__file__).parent
    package = ROOT/'tools/node_modules'
    source = subprocess.check_output([package/'.bin/esbuild', here/'viewer.js',
                                      '--bundle', '--minify', '--legal-comments=inline'],
                                     env={**os.environ, 'NODE_PATH': str(package)}, text=True)
    source += '\n/*'+(package/'three/LICENSE').read_text()+'*/\n'
    page = (here/'viewer.html').read_text().replace('/*BUNDLE*/', source)
    page = page.replace('/*DATA*/', json.dumps(data, separators=(',', ':')).replace('<', r'\u003c'))
    assert all(n in page for n in ('Frame', 'Glass', 'Pack', 'PH', 'USB', 'SW4'))
    assert '/*DATA*/' not in page and '/*BUNDLE*/' not in page
    (OUT/'viewer.html').write_text(page)


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    report = io.StringIO()
    try:
        with redirect_stdout(report):
            parts = model()
            fit(parts)
            printing(parts['Frame'])
    finally:
        print(report.getvalue())
    for filename, group in [('watch', closed(parts)), ('charging', charging(parts))]:
        assembly = cq.Assembly(name='W1')
        for name, solid in group.items():
            assembly.add(solid, name=name)
        path = OUT/(filename+'.step')
        assembly.export(str(path))
        assert len(cq.importers.importStep(str(path)).solids().vals()) >= len(group)
    meshes = {}
    for name, solid in parts.items():
        v, f = solid.tessellate(.01, .12)
        meshes[name] = trimesh.Trimesh([p.toTuple() for p in v], f)
    draw.render(meshes)
    draw.pattern(parts)
    viewer(meshes, parts)
    (OUT/'checks.txt').write_text(report.getvalue())


if __name__ == '__main__':
    build()
