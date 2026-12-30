import bpy as b,os,math
from mathutils import Vector
from pathlib import Path

root = Path(__file__).resolve().parents[1]
inputs = [root/'mechanical'/(part+'.stl') for part in ['Shell', 'Back', 'Lens', 'Board']]
inputs.extend([root/'checks/Board.png', root/'checks/demo.png'])
missing = [str(p.relative_to(root)) for p in inputs if not p.is_file()]
if missing:
 raise RuntimeError('Missing render inputs ' + ', '.join(missing) + '. Run make viewers from the repository root first.')
os.chdir(root/'mechanical')

b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
s.render.engine='CYCLES';s.cycles.samples=40;s.cycles.use_denoising=False;s.render.resolution_x=1200;s.render.resolution_y=1000;s.render.resolution_percentage=100
s.world=b.data.worlds.new('room');s.world.color=(.4,.4,.4)
def mat(n,c):
 m=b.data.materials.new(n);m.diffuse_color=(*c,1);m.use_nodes=True;q=m.node_tree.nodes.get('Principled BSDF');q.inputs['Base Color'].default_value=(*c,1);q.inputs['Roughness'].default_value=.42;return m
def stl(name,m):
 b.ops.wm.stl_import(filepath=os.path.abspath(name+'.stl'));o=b.context.object;o.data.materials.append(m);return o
stl('Shell',mat('Ocean',(.028,.097,.117)));stl('Back',mat('Back',(.018,.036,.047)))
m=mat('Glass',(.95,.98,1));p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Transmission Weight'].default_value=1;p.inputs['Roughness'].default_value=.035;stl('Lens',m).visible_shadow=False
def plane(z,w,y,m):
 b.ops.mesh.primitive_plane_add(size=w,location=(0,y,z));o=b.context.object;o.data.materials.append(m);return o
plane(-9.31,500,0,mat('studio',(.56,.61,.6)))
stl("Board",mat("Mask",(.025,.17,.099)))
b.ops.mesh.primitive_plane_add(size=1,location=(0,1.5,.006));pcb=b.context.object;pcb.scale=(48,45,1);pm=mat("PCB",(.05,.3,.1));nodes=pm.node_tree.nodes;tx=nodes.new("ShaderNodeTexImage");tx.image=b.data.images.load(os.path.abspath("../checks/Board.png"));tc=nodes.new("ShaderNodeTexCoord");mp=nodes.new("ShaderNodeMapping");mp.inputs["Scale"].default_value=(1,.9375,1);mp.inputs["Location"].default_value=(0,.03125,0);pm.node_tree.links.new(tc.outputs["UV"],mp.inputs[0]);pm.node_tree.links.new(mp.outputs[0],tx.inputs[0]);pm.node_tree.links.new(tx.outputs[0],nodes.get("Principled BSDF").inputs["Base Color"]);pcb.data.materials.append(pm)
plane(1.32,25.4,-3.32,mat('edge',(.35,.38,.33)))
m=mat('LCD',(.65,.72,.6));ns=m.node_tree.nodes;t=ns.new('ShaderNodeTexImage');t.image=b.data.images.load(os.path.abspath('../checks/demo.png'));t.interpolation='Closest'
r=ns.new('ShaderNodeValToRGB');r.color_ramp.elements[0].color=(.008,.013,.014,1);r.color_ramp.elements[1].color=(.68,.72,.58,1)
m.node_tree.links.new(t.outputs[0],r.inputs[0]);m.node_tree.links.new(r.outputs[0],ns.get('Principled BSDF').inputs['Base Color']);plane(1.34,23.04,-3.32,m)
def look(o):o.rotation_euler=(Vector((0,2,-1))- o.location).to_track_quat('-Z','Y').to_euler()
b.ops.object.camera_add(location=(36,-65,123));o=b.context.object;o.data.type='ORTHO';o.data.ortho_scale=100;look(o);s.camera=o
for loc,size,power in [((-45,-25,80),55,110000),((15,70,55),40,85000),((60,10,12),30,20000)]:
 b.ops.object.light_add(type='AREA',location=loc);o=b.context.object;o.data.energy=power;o.data.shape='DISK';o.data.size=size;look(o)
s.render.filepath=os.path.abspath('../checks/W1C-Preview.png');b.ops.render.render(write_still=True)
