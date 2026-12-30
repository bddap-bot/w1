import glob
import math
import os

import bpy as b
from mathutils import Vector

b.ops.wm.read_factory_settings(use_empty=True)
s = b.context.scene
s.render.engine = "CYCLES"
s.cycles.samples = 94
s.cycles.use_denoising = False
s.render.resolution_x = 1580
s.render.resolution_y = 860
s.render.resolution_percentage = 100
s.world = b.data.worlds.new("studio")
s.world.color = (0.46, 0.5, 0.52)


def mat(n, c):
    m = b.data.materials.new(n)
    m.diffuse_color = (*c, 1)
    m.use_nodes = True
    q = m.node_tree.nodes.get("Principled BSDF")
    q.inputs["Base Color"].default_value = (*c, 1)
    q.inputs["Roughness"].default_value = 0.47
    return m


def stl(name, m, x=0, y=0, z=0, rot=0):
    b.ops.wm.stl_import(filepath=os.path.abspath(name + ".stl"))
    o = b.context.object
    o.data.materials.append(m)
    o.location = (x, y, z)
    o.rotation_euler.z = rot
    return o


def plane(z, w, h, x, y, m, rot=0):
    b.ops.mesh.primitive_plane_add(size=1, location=(x, y, z))
    o = b.context.object
    o.scale = (w, h, 1)
    o.rotation_euler.z = rot
    o.data.materials.append(m)
    return o


def look(o):
    o.rotation_euler = (Vector((0, 1, -3)) - o.location).to_track_quat("-Z", "Y").to_euler()


p = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "W1C", "mechanical", "")
a = 0.16
for name, col in [
    ("Shell", (0.019, 0.087, 0.108)),
    ("Back", (0.013, 0.038, 0.048)),
    ("Board", (0.018, 0.085, 0.052)),
]:
    stl(p + name, mat(name, col), -34, 0, 0, a)
m = mat("Glass", (0.98, 0.99, 1))
nd = m.node_tree.nodes.get("Principled BSDF")
nd.inputs["Transmission Weight"].default_value = 1
nd.inputs["Roughness"].default_value = 0.045
stl(p + "Lens", m, -34, 0, 0, a).visible_shadow = False
m = mat("Mask", (0.11, 0.36, 0.18))
ns = m.node_tree.nodes
t = ns.new("ShaderNodeTexImage")
t.image = b.data.images.load(os.path.abspath("pcbface.png"))
m.node_tree.links.new(t.outputs[0], ns.get("Principled BSDF").inputs["Base Color"])


def layer(z, w, h, y, m):
    plane(z, w, h, -34 - math.sin(a) * y, math.cos(a) * y, m, a)


layer(0.004, 48, 45, 1.5, m)
layer(1.32, 25, 25, -3.32, mat("rim", (0.17, 0.2, 0.19)))
layer(0.84, 9.47, 2.2, -21.58, mat("Flex", (0.61, 0.3, 0.055)))
m = mat("LCD", (0.58, 0.68, 0.5))
ns = m.node_tree.nodes
t = ns.new("ShaderNodeTexImage")
t.image = b.data.images.load(os.path.abspath("face.png"))
t.interpolation = "Closest"
r = ns.new("ShaderNodeValToRGB")
r.color_ramp.elements[1].color = (0.009, 0.018, 0.019, 1)
r.color_ramp.elements[0].color = (0.66, 0.73, 0.60, 1)
m.node_tree.links.new(t.outputs[0], r.inputs[0])
m.node_tree.links.new(r.outputs[0], ns.get("Principled BSDF").inputs["Base Color"])
layer(1.341, 24, 24, -3.32, m)
for fn, c in zip(
    sorted(glob.glob("Aligned-STLs/*.stl")),
    [(0.029, 0.049, 0.054), (0.007, 0.167, 0.096), (0.96, 0.5, 0.114), (0.91, 0.855, 0.7)],
):
    o = stl(fn[:-4], mat(fn, c), 34, 0, -9.3, -a)
    q = o.modifiers.new("soft edge", "BEVEL")
    q.width = 0.045
    q.segments = 2
plane(-9.31, 800, 800, 0, 0, mat("bg", (0.47, 0.524, 0.503)))
b.ops.object.camera_add(location=(0, -68, 147))
o = b.context.object
o.data.type = "ORTHO"
o.data.ortho_scale = 152
look(o)
s.camera = o
for loc, size, power in [
    ((-65, -32, 70), 50, 99000),
    ((35, 60, 75), 58, 90000),
    ((72, -20, 35), 24, 24000),
]:
    b.ops.object.light_add(type="AREA", location=loc)
    o = b.context.object
    o.data.energy = power
    o.data.shape = "DISK"
    o.data.size = size
    look(o)
s.render.filepath = os.path.abspath("W1C-Assembly-and-Print.png")
b.ops.render.render(write_still=True)
