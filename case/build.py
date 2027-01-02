"""Build the offline viewer and printer files from the same checked solids."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import cadquery as cq
import numpy as np
import trimesh

import draw
from assembly import scene
from watch import (OUT, ROOT, closed, fit, model, charging, box, bounds, fab, plug,
                   STEM, FLEX, ROOT_WIDTH, SHOULDER, LENGTH, TONGUE, CONTACT, P)


def read_mesh(node):
    return trimesh.Trimesh([[float(v.get(k)) for k in 'xyz'] for v in node.iterfind('.//{*}vertex')],
                           [[int(t.get('v'+k)) for k in '123'] for t in node.iterfind('.//{*}triangle')])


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
            mesh = read_mesh(root)
        assert mesh.is_volume and abs(mesh.volume-frame.Volume()) < 1
        assert np.allclose(mesh.bounds[0], 0, atol=.001)
        print(path.name, 'closed mesh', len(mesh.faces), 'triangles', mesh.extents.round(3), 'mm')


# Slot order in the project and in the test instructions.
COLOURS = ['#304763', '#2CBA8A', '#FFC345', '#EF6757']
LOOSE_PACKAGES = ('BZ1', 'D8', 'D12', 'U9', 'U11', 'U14')


def standins(parts):
    """Flat face on the bed, assembled rear packages up. Relieve female
    sockets only, retaining the true insertion stops and plug envelopes.
    """
    def relieved(ref, plug, axis, side):
        lo, hi = bounds(plug).copy()
        lo -= .10
        hi += .10
        if side > 0:
            lo[axis] += .10
        else:
            hi[axis] -= .10
        return fab(ref).cut(box(*np.column_stack((lo, hi)).ravel()))

    sh = plug('J4')
    contact = parts['Tail'].intersect(fab('J3'))
    tongue = parts['USB'].intersect(fab('J1'))
    rear = [relieved('J1', tongue, 0, -1), relieved('J2', parts['PH'], 1, 1),
            relieved('J3', contact, 0, 1), relieved('J4', sh, 1, -1)]
    rear.extend(parts[n] for n in ('SW1', 'SW2', 'SW3', 'SW4', 'U1', 'U3', 'U6', 'U7', 'D9', 'D10', 'D11'))
    pcb = parts['PCB'].fuse(*rear).clean()
    assert len(pcb.Solids()) == 1
    for p in (parts['PH'], parts['USB'], contact, sh):
        assert pcb.intersect(p).Volume() < 1e-6
    # Developed strip. The contact stiffener is on the last 4.5 mm.
    tail = box(0, SHOULDER, -ROOT_WIDTH/2, ROOT_WIDTH/2, 0, FLEX).fuse(
        box(SHOULDER, LENGTH, -TONGUE/2, TONGUE/2, 0, FLEX),
        box(LENGTH-CONTACT, LENGTH, -TONGUE/2, TONGUE/2, FLEX, .30)).clean()
    yield 'Frame', parts['Frame'], 1
    yield 'PCB and rear', pcb.rotate((0, 0, 0), (1, 0, 0), 180), 2
    for n in LOOSE_PACKAGES:
        yield n, parts[n], 3
    yield 'Glass', parts['Glass'], 4
    yield 'Flat flex template', tail, 4
    yield 'Pack', parts['Pack'], 3
    yield 'PH', parts['PH'], 1
    yield 'SH', sh, 1
    yield 'USB', parts['USB'].rotate((0, 0, 0), (0, 1, 0), -90), 1
    for i in range(1, 4):
        name = f'Cap {i}'
        yield name, parts[name].rotate((0, 0, 0), (0, 1, 0), 90), 4
        yield f'Stem blank {i}', box(0, STEM, 0, STEM, 0, 2.1), 4


def write_trial_plate(parts):
    """3MF Core base materials plus Bambu Studio object/AMS assignments."""
    out = OUT/'print'
    out.mkdir(exist_ok=True)
    path = out/'W1.3mf'
    core = 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'
    model = ET.Element('model', unit='millimeter', xmlns=core,
                       **{'xmlns:BambuStudio': 'http://schemas.bambulab.com/package/2021'})
    ET.SubElement(model, 'metadata', name='Application').text = 'BambuStudio-01.10.02.76'
    ET.SubElement(model, 'metadata', name='BambuStudio:3mfVersion').text = '1'
    resources = ET.SubElement(model, 'resources')
    materials = ET.SubElement(resources, 'basematerials', id='1')
    for i, colour in enumerate(COLOURS, 1):
        ET.SubElement(materials, 'base', name=f'PETG {i}', displaycolor=colour)
    build = ET.SubElement(model, 'build')
    settings = ET.Element('config')
    plate = ET.Element('plate')

    def meta(node, key, value):
        ET.SubElement(node, 'metadata', key=key, value=str(value))

    meta(plate, 'plater_id', 1)
    meta(plate, 'plater_name', 'W1 fit')
    expected = {}
    x, y, row = 42., 54., 0
    for i, (name, solid, spool) in enumerate(standins(parts), 1):
        lo, hi = bounds(solid)
        w, h, _ = hi-lo
        if x+w > 210:
            x, y, row = 42., y+row+8, 0
        row = max(row, h)
        mid = (hi+lo)/2
        shift = mid-lo+[x, y, 0]
        x += w+8
        obj, part = str(2*i), str(2*i+1)
        expected[obj] = name, spool, solid
        node = ET.SubElement(resources, 'object', id=part, type='model', name=name,
                             pid='1', pindex=str(spool-1))
        mesh = ET.SubElement(node, 'mesh')
        vertices = ET.SubElement(mesh, 'vertices')
        triangles = ET.SubElement(mesh, 'triangles')
        v, f = solid.tessellate(.01, .12)
        mesh = trimesh.Trimesh([p.toTuple() for p in v], f)
        for a, b, c in mesh.vertices-mid:
            ET.SubElement(vertices, 'vertex', x=f'{a:.6f}', y=f'{b:.6f}', z=f'{c:.6f}')
        for a, b, c in mesh.faces:
            ET.SubElement(triangles, 'triangle', v1=str(a), v2=str(b), v3=str(c))
        parent = ET.SubElement(resources, 'object', id=obj, type='model', name=name)
        ET.SubElement(ET.SubElement(parent, 'components'), 'component', objectid=part)
        transform = '1 0 0 0 1 0 0 0 1 ' + ' '.join(f'{d:.6f}' for d in shift)
        ET.SubElement(build, 'item', objectid=obj, transform=transform)
        entry = ET.SubElement(settings, 'object', id=obj)
        meta(entry, 'name', name)
        meta(entry, 'extruder', spool)
        volume = ET.SubElement(entry, 'part', id=part, subtype='normal_part')
        meta(volume, 'name', name)
        instance = ET.SubElement(plate, 'model_instance')
        meta(instance, 'object_id', obj)
        meta(instance, 'instance_id', 0)
        meta(instance, 'identify_id', i)
    settings.append(plate)
    # Use four explicit slots even for properties shared by all spools.
    # The CLI consumes vectors directly, before loading local presets.
    project = dict(printer_settings_id='Bambu Lab X1 Carbon 0.4 nozzle',
                   printer_model='Bambu Lab X1 Carbon', nozzle_diameter=['0.4'],
                   print_settings_id='0.12mm Fine @BBL X1C', inherits_group=['']*6,
                   printable_area=['0x0', '256x0', '256x256', '0x256'], printable_height='250',
                   bed_exclude_area=['0x0', '18x0', '18x28', '0x28'], curr_bed_type='Textured PEI Plate',
                   filament_colour=COLOURS, filament_type=['PETG']*4, filament_ids=['GFG99']*4,
                   filament_settings_id=['Generic PETG']*4, filament_is_support=['0']*4,
                   filament_soluble=['0']*4, filament_diameter=['1.75']*4, filament_density=['1.27']*4,
                   filament_flow_ratio=['0.95']*4, filament_shrink=['100%']*4,
                   filament_minimal_purge_on_wipe_tower=['15']*4, filament_max_volumetric_speed=['12']*4,
                   single_extruder_multi_material='1', enable_prime_tower='1',
                   wipe_tower_x=['20'], wipe_tower_y=['195'],
                   nozzle_temperature=['255']*4, nozzle_temperature_initial_layer=['255']*4,
                   textured_plate_temp=['70']*4, textured_plate_temp_initial_layer=['70']*4,
                   layer_height='0.10', initial_layer_print_height='0.14',
                   sparse_infill_density='95%', wall_generator='arachne', enable_support='0')
    types = ET.Element('Types', xmlns='http://schemas.openxmlformats.org/package/2006/content-types')
    for ext, mime in [('rels', 'application/vnd.openxmlformats-package.relationships+xml'),
                      ('model', 'application/vnd.ms-package.3dmanufacturing-3dmodel+xml'),
                      ('config', 'application/octet-stream')]:
        ET.SubElement(types, 'Default', Extension=ext, ContentType=mime)
    rels = ET.Element('Relationships', xmlns='http://schemas.openxmlformats.org/package/2006/relationships')
    ET.SubElement(rels, 'Relationship', Id='rel0', Target='/3D/3dmodel.model',
                  Type='http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel')
    with ZipFile(path, 'w', ZIP_DEFLATED) as z:
        for filename, tree in [('[Content_Types].xml', types), ('_rels/.rels', rels),
                               ('3D/3dmodel.model', model), ('Metadata/model_settings.config', settings)]:
            z.writestr(filename, ET.tostring(tree, encoding='utf-8', xml_declaration=True))
        z.writestr('Metadata/project_settings.config', json.dumps(project))
    _, heading, guide = Path(__file__).with_name('README.md').read_text().partition('## Trial assembly\n')
    assert heading and guide.strip(), 'missing trial guide in case/README.md'
    # Loose packages can change sides when the board is routed. Give the
    # builder their actual bounding-box centres in the pattern's front view.
    marks = []
    for name in LOOSE_PACKAGES:
        x, y, z = bounds(parts[name]).mean(axis=0)
        assert z != 0
        marks.append(f"{name} {'front' if z > 0 else 'rear'} ({x:g}, {y:g})")
    places = "Yellow package centres in mm from the board's lower left, looking through the front, x right and y up. "
    (out/'TEST.md').write_text('# W1 · Trial assembly\n\n'+places+', '.join(marks)+'.\n'
                               +guide.split('\n## ', 1)[0])
    (out/'pattern.svg').write_bytes((OUT/'pattern.svg').read_bytes())
    return path, expected


def verify_plate(parts, path, expected):
    with ZipFile(path) as z:
        root = ET.fromstring(z.read('3D/3dmodel.model'))
        settings = ET.fromstring(z.read('Metadata/model_settings.config'))
        project = json.loads(z.read('Metadata/project_settings.config'))
    assert root.get('unit') == 'millimeter'
    assert project['single_extruder_multi_material'] == '1' and project['nozzle_diameter'] == ['0.4']
    colours = [e.get('displaycolor') for e in root.iterfind('.//{*}base')]
    assert colours == project['filament_colour'] and len(set(colours)) == 4
    objects = {e.get('id'): e for e in root.iterfind('.//{*}object')}
    items = list(root.iterfind('.//{*}item'))
    assert len(items) == len(expected) == 20 and {e.get('objectid') for e in items} == expected.keys()
    members = settings.findall("plate/model_instance/metadata[@key='object_id']")
    assert len(members) == len(items) and {m.get('value') for m in members} == expected.keys()
    manifest = [['Frame', 'PH', 'SH', 'USB'], ['PCB and rear'],
                ['Pack', 'BZ1', 'D8', 'D12', 'U9', 'U11', 'U14'],
                ['Glass', 'Flat flex template', *(f'Cap {i}' for i in range(1, 4)),
                 *(f'Stem blank {i}' for i in range(1, 4))]]
    assert {n: s for n, s, _ in expected.values()} == {
        n: i for i, names in enumerate(manifest, 1) for n in names}
    # The six packages have centred land patterns. Compare the instructions
    # independently with their sides and datums in the placement file.
    page = (path.parent/'TEST.md').read_text()
    for ref in manifest[2][1:]:
        side, x, y, _ = P[ref]
        label = {'F': 'front', 'B': 'rear'}[side]
        assert page.count(f'{ref} {label} ({x:g}, {y:g})') == 1, ref
    laid = []
    for item in items:
        obj = item.get('objectid')
        name, spool, solid = expected[obj]
        part = objects[obj].find('.//{*}component').get('objectid')
        node = objects[part]
        entry = settings.find(f"object[@id='{obj}']")
        assert entry.find('part').get('id') == part and node.get('name') == name
        assert int(entry.find("metadata[@key='extruder']").get('value')) == spool == int(node.get('pindex'))+1
        assert node.get('pid') == '1'
        mesh = read_mesh(node)
        # Check every exported facet in local coordinates. An internal
        # package can move without changing the board volume or bounds.
        vertices, faces = solid.tessellate(.01, .12)
        source_xyz = np.array([p.toTuple() for p in vertices])[faces]
        assert np.allclose(mesh.triangles + bounds(solid).mean(axis=0),
                           source_xyz, rtol=0, atol=1e-6), name
        matrix = np.fromstring(item.get('transform'), sep=' ').reshape(4, 3)
        assert np.array_equal(matrix[:3], np.eye(3))
        mesh.apply_translation(matrix[3])
        if name in parts:
            assert np.allclose(sorted(mesh.extents), sorted(np.ptp(bounds(parts[name]), axis=0)), atol=.001)
        elif name == 'Flat flex template':
            assert np.allclose(mesh.extents, [13.63, 9.47, .30])
            assert abs(mesh.volume-parts['Tail'].Volume()) < .001
        elif name == 'PCB and rear':
            for ref in ('PCB', 'J1', 'J2', 'J3', 'J4', 'SW1', 'SW2', 'SW3', 'SW4', 'U1', 'U3', 'U6', 'U7', 'D9', 'D10', 'D11'):
                source = parts[ref].cut(plug('J4')) if ref == 'J4' else parts[ref]
                material = source.rotate((0, 0, 0), (1, 0, 0), 180)
                retained = .65 if ref.startswith('J') else 1.
                assert material.intersect(solid).Volume()+1e-6 >= retained*material.Volume(), ref
        assert mesh.is_volume and abs(mesh.volume-solid.Volume()) < max(.001, solid.Volume()*.001), name
        assert np.allclose(mesh.extents, np.ptp(bounds(solid), axis=0), atol=.001)
        lo, hi = mesh.bounds
        assert abs(lo[2]) < .001 and min(lo[:2]) > 30 and max(hi[:2]) < 220
        assert all(np.maximum(lo-b, a-hi).max() > 7 for a, b in laid)
        laid.append(mesh.bounds)
        print('3MF', spool, name, mesh.extents.round(3), 'mm at', lo[:2].round(2))


def viewer(meshes, parts):
    data = scene(meshes, parts)
    for n in ('Lens', 'Back'):
        assert data['geometry'][n+'/'+n]['opacity'] < .3
    assert {f'{n} {i}' for n in ('Cap', 'Stem', 'Cushion', 'Keeper')
            for i in range(1, 4)} <= {m['name'] for m in data['meshes'] if m['worn']}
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
            draw.pattern(parts)
            verify_plate(parts, *write_trial_plate(parts))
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
    viewer(meshes, parts)
    (OUT/'checks.txt').write_text(report.getvalue())


if __name__ == '__main__':
    build()
