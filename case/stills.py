"""Run python3 case/stills.py from the root to rebuild and photograph the viewer."""
import base64
import json
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__' and 'bpy' not in sys.modules:
    subprocess.run(['nix-shell', '--run', 'make case'], check=True)
    subprocess.run(['nix-shell', '-p', 'blender', '--run',
                    'blender -b --factory-startup --python-exit-code 1 -P case/stills.py'], check=True)
    raise SystemExit

import bpy
import bmesh
from mathutils import Vector, Matrix, Color

OUT = Path('dist/stills').resolve()


def studio():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x, scene.render.resolution_y = 1440, 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.cycles.seed = 31
    scene.cycles.samples = 16
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = True
    scene.world.node_tree.nodes['Background'].inputs['Color'].default_value = (.45,.51,.60,1)
    prefs = bpy.context.preferences.addons['cycles'].preferences
    for backend in ('OPTIX', 'CUDA', 'HIP', 'METAL'):
        try:
            prefs.compute_device_type = backend
        except TypeError:
            continue
        prefs.refresh_devices()
        if any(d.type == backend for d in prefs.devices):
            for device in prefs.devices:
                device.use = device.type == backend
            scene.cycles.device = 'GPU'
            break
    print('Cycles device', scene.cycles.device, flush=True)
    bpy.ops.object.camera_add()
    scene.camera = bpy.context.object
    scene.camera.data.type = 'ORTHO'
    scene.camera.data.clip_end = 2000


def surface(g):
    name = g['finish']
    mat = bpy.data.materials.new(name)
    if bpy.app.version < (5,0,0):
        mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes['Principled BSDF']
    inputs = shader.inputs
    rgb = Color([x/255 for x in bytes.fromhex(g['color'][1:])]).from_srgb_to_scene_linear()
    inputs['Base Color'].default_value = (*rgb,1)
    inputs['Metallic'].default_value = g['metalness']
    inputs['Roughness'].default_value = g['roughness']
    inputs['Alpha'].default_value = g['opacity']
    if g['opacity'] < 1:
        # Straight-through thin stock with a grazing reflection.
        inputs['Base Color'].default_value = (.15,.23,.28,1)
        inputs['Metallic'].default_value = .85
        facing = tree.nodes.new('ShaderNodeFresnel')
        facing.inputs['IOR'].default_value = 1.5
        mix = tree.nodes.new('ShaderNodeMath')
        mix.operation = 'MULTIPLY_ADD'
        mix.inputs[1].default_value = .65
        mix.inputs[2].default_value = g['opacity']*.17
        tree.links.new(facing.outputs[0], mix.inputs[0])
        tree.links.new(mix.outputs[0], inputs['Alpha'])
    if name in assembly['textures']:
        for key, png in assembly['textures'][name].items():
            path = OUT/f'{name}-{key}.png'
            path.write_bytes(base64.b64decode(png))
            tex = tree.nodes.new('ShaderNodeTexImage')
            tex.image = bpy.data.images.load(str(path))
            if key == 'metal':
                tex.image.colorspace_settings.name = 'Non-Color'
                factor = tree.nodes.new('ShaderNodeMath')
                factor.operation = 'MULTIPLY'
                factor.inputs[1].default_value = g['metalness']
                tree.links.new(tex.outputs[0], factor.inputs[0])
                tree.links.new(factor.outputs[0], inputs['Metallic'])
            else:
                tree.links.new(tex.outputs[0], inputs['Base Color'])
                if name == 'ink':
                    tree.links.new(tex.outputs['Alpha'], inputs['Alpha'])
    if name in ('desk','webbing','Frame','foil'):
        coord = tree.nodes.new('ShaderNodeTexCoord')
        scale = tree.nodes.new('ShaderNodeVectorMath')
        scale.operation = 'MULTIPLY'
        scale.inputs[1].default_value = dict(desk=(.035,.75,.5), webbing=(4,11,4),
                                             Frame=(5,5,12), foil=(.8,.23,.3))[name]
        tree.links.new(coord.outputs['Object'], scale.inputs[0])
        grain = tree.nodes.new('ShaderNodeTexNoise')
        grain.inputs['Scale'].default_value = 1
        grain.inputs['Detail'].default_value = 5
        tree.links.new(scale.outputs[0], grain.inputs[0])
        bump = tree.nodes.new('ShaderNodeBump')
        bump.inputs['Distance'].default_value = .16 if name == 'desk' else .045
        bump.inputs['Strength'].default_value = .42
        tree.links.new(grain.outputs[0], bump.inputs['Height'])
        tree.links.new(bump.outputs[0], inputs['Normal'])
        if name == 'webbing':
            weave = tree.nodes.new('ShaderNodeTexWave')
            weave.bands_direction = 'Y'
            weave.inputs['Scale'].default_value = 2.1
            weave.inputs['Distortion'].default_value = .65
            tree.links.new(coord.outputs['Object'], weave.inputs['Vector'])
            tree.links.new(weave.outputs['Fac'], bump.inputs['Height'])
            bump.inputs['Distance'].default_value = .075
            ramp = tree.nodes.new('ShaderNodeValToRGB')
            ramp.color_ramp.elements[0].color = (.008,.012,.019,1)
            ramp.color_ramp.elements[1].color = (.035,.042,.055,1)
            tree.links.new(grain.outputs[0], ramp.inputs[0])
            tree.links.new(ramp.outputs[0], inputs['Base Color'])
        if name == 'desk':
            ramp = tree.nodes.new('ShaderNodeValToRGB')
            for el,pos,color in zip(ramp.color_ramp.elements,(.23,.75),
                                    [(.095,.047,.027,1),(.49,.29,.16,1)]):
                el.position, el.color = pos,color
            tree.links.new(grain.outputs[0], ramp.inputs[0])
            tree.links.new(ramp.outputs[0], inputs['Base Color'])
    return mat


def triples(seq):
    return list(zip(*(iter(seq),)*3))


def load():
    assets = {}
    for key,g in assembly['geometry'].items():
        mesh = bpy.data.meshes.new(key)
        mesh.from_pydata(triples(g['points']), [], triples(g['faces']))
        if 'uv' in g:
            uv = mesh.uv_layers.new()
            for loop in mesh.loops:
                i = 2*loop.vertex_index
                uv.data[loop.index].uv = g['uv'][i:i+2]
        mesh.materials.append(surface(g))
        assets[key] = mesh
    objects = []
    for entry in assembly['meshes']:
        if not entry['worn']:
            continue
        name = entry['name']
        obj = bpy.data.objects.new(name, assets[entry['geometry']])
        scene.collection.objects.link(obj)
        pose = entry['pose']
        obj.matrix_world = Matrix([pose[i:i+4] for i in range(0,16,4)])
        obj['part'] = name
        objects.append(obj)
    bpy.context.view_layer.update()
    return objects


def bounds(points):
    axes = list(zip(*points))
    lo, hi = Vector(list(map(min,axes))), Vector(list(map(max,axes)))
    return (lo+hi)/2, hi-lo


def corners(obj):
    return [obj.matrix_world @ Vector(pt) for pt in obj.bound_box]


def section(obj, y):
    if max(p.y for p in corners(obj)) < y:
        obj.hide_render = True
        return
    if min(p.y for p in corners(obj)) > y:
        return
    obj.data = obj.data.copy()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    cut = bmesh.ops.bisect_plane(bm, geom=[*bm.verts,*bm.edges,*bm.faces],
                                 plane_co=(0,y,0), plane_no=(0,1,0), clear_inner=True, dist=.0001)
    edges = [e for e in cut['geom_cut'] if isinstance(e,bmesh.types.BMEdge) and e.is_boundary]
    if edges:
        bmesh.ops.holes_fill(bm, edges=edges)
    bm.to_mesh(obj.data)
    bm.free()
    obj.matrix_world = Matrix.Identity(4)


def light(center, direction, power, width, color):
    vec = Vector(direction)*span
    bpy.ops.object.light_add(type='AREA', location=center+vec)
    lamp = bpy.context.object
    lamp.rotation_euler = (-vec).to_track_quat('-Z','Y').to_euler()
    lamp.data.shape = 'RECTANGLE'
    lamp.data.size = width*span
    lamp.data.size_y = .65*span
    lamp.data.energy = power*span**2
    lamp.data.color = color


def photo(name, direction, up=(0,0,1)):
    cam = scene.camera
    z = Vector(direction).normalized()
    x = Vector(up).cross(z).normalized()
    rotation = Matrix([x,z.cross(x),z])
    if name == 'button':
        focus = key_center
        width = frame_size.z*1.86
    else:
        center, size = bounds(rotation @ p for obj in objects if not obj.hide_render for p in corners(obj))
        focus = rotation.transposed() @ center
        width = 1.1*max(size.x, size.y*4/3)
    cam.rotation_euler = rotation.transposed().to_euler()
    cam.location = focus+z*span*4
    cam.data.ortho_scale = width
    scene.render.filepath = str(OUT/f'{name}.png')
    if name == 'closed':
        # Continue the two free ends out of shot without changing the fit at the rails.
        strap = bpy.data.objects['Strap']
        original = strap.data
        strap.data = original.copy()
        ends = [p.y for p in corners(strap)]
        for vertex in strap.data.vertices:
            if abs(vertex.co.y-min(ends)) < .001:
                vertex.co.y -= width
            if abs(vertex.co.y-max(ends)) < .001:
                vertex.co.y += width
    bpy.ops.render.render(write_still=True)
    if name == 'closed':
        strap.data = original


def layer(obj):
    name = obj['part']
    if parts[name].get('side') or name == 'PCB':
        return .1
    if name == 'Strap':
        return -.96
    if name in ('Red','Black','Pack','PH') or name.startswith(('Pack pad', 'Heat pad')):
        return -.49
    if name in ('Glass','Tail') or name.startswith('LCD pad'):
        return .39
    z = [p.z for p in corners(obj)]
    return .69 if min(z) >= top else -.77 if max(z) <= bottom else -.16


if __name__ == '__main__':
    if not bpy.app.background:
        raise RuntimeError('Use a fresh background Blender process')
    OUT.mkdir(exist_ok=True, parents=True)
    html = Path('dist/case/viewer.html').read_text()
    assembly = json.loads(html.split('id="solids">')[1].split('</script>')[0])
    parts = assembly['parts']
    scene = bpy.context.scene
    studio()
    objects = load()
    center, frame_size = bounds(corners(bpy.data.objects['Frame']))
    span = max(frame_size)
    pcb = [p.z for obj in objects if obj['part']=='PCB' for p in corners(obj)]
    bottom, top = min(pcb), max(pcb)
    keys = [o for o in objects if o['part'].startswith('SW') and parts[o['part']]['rotation']==0]
    button = min(keys,key=lambda o:abs(o.location.y-center.y))['part']
    key_center,_ = bounds(p for o in keys if o['part']==button for p in corners(o))
    light(center, (-.8,-.9,1.45), 21, 1.5, (1,.9,.78))
    light(center, (.95,.9,.9), 16, .48, (.79,.9,1))
    light(center, (-.45,.62,-1.55), 13, 1.2, (.87,.94,1))
    light(center, (1,-.75,-.26), 6, .42, (1,.96,.91))
    floor = min(p.z for obj in objects for p in corners(obj))
    bpy.ops.mesh.primitive_plane_add(size=span*10, location=(center.x,center.y,floor-.005))
    desk = bpy.context.object
    desk.data.materials.append(surface(dict(finish='desk',color='#855934',roughness=.49,metalness=0,opacity=1)))
    photo('closed', (.52,-1,1.6))
    desk.hide_render = True
    poses = [o.matrix_world.copy() for o in objects]
    for obj in objects:
        obj.location.z += span*layer(obj)
    bpy.context.view_layer.update()
    photo('exploded', (.44,-1,.28))
    for obj,pose in zip(objects,poses):
        obj.matrix_world = pose
        obj.hide_render = obj['part'] != 'PCB' and 'side' not in parts[obj['part']]
    bpy.context.view_layer.update()
    photo('front', (.13,-.28,1), (0,1,0))
    photo('rear', (-.13,-.28,-1), (0,1,0))
    for obj in objects:
        obj.hide_render = False
        section(obj, key_center.y)
    # The board skins and edge are separate meshes, so bridge the exposed core.
    core = [v.co.x for o in objects if o['part']=='PCB' for v in o.data.vertices
            if abs(v.co.y-key_center.y)<.001]
    bpy.ops.mesh.primitive_cube_add(size=1, location=((max(core)+min(core))/2,key_center.y,(bottom+top)/2))
    strip = bpy.context.object
    strip.dimensions = max(core)-min(core), .005, top-bottom
    strip.data.materials.append(surface(dict(finish='FR4',color='#bc9851',roughness=.6,metalness=0,opacity=1)))
    photo('button', (.38,-1,.15))
