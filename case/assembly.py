"""Shared scene for the offline viewer and stills, in the fit model's coordinates."""
from OCP.BRepTools import BRepTools
import cadquery as cq
import numpy as np
import trimesh

import draw
import surfaces
from inspect_parts import catalog
from packages import mesh, placement
import watch as w


COLORS = dict(tin='#c6cac8', gold='#f4bc58', mark='#ccc6ad', mould='#26282c',
              carbon='#17191b', ivory='#ede5d7', ceramic='#b58c69', steel='#bfc3c6',
              substrate='#173a38', optic='#a7c2c7', ir='#321b37', phosphor='#ffdf77',
              webbing='#242934', foil='#c8cacf', amber='#d18c27', lcd='#ccd2c7',
              flex='#bd6817', bezel='#263331')


def band(back):
    """Centre section of the strap through both slots, ending outside the rails."""
    stock = next(k for k in w.COST if k.startswith('ANBEER'))
    width = float(stock.split()[1])
    gauge = 1.
    x = w.W/2
    bottom = w.bounds(back)[0,2]-gauge/2
    # Take the top of the bar from its cross section through the slot centre.
    rail = w.frame().intersect(w.box(x-1,x+1,w.NORTH+w.SLOT+.1,w.NORTH+w.SLOT+w.BAR,
                                     w.BACK-1,w.FACE))
    top = w.bounds(rail)[1,2]+gauge/2
    a,b = w.SOUTH-w.SLOT/2, w.NORTH+w.SLOT/2
    edge = width*.72
    path = w.bent([(x,a-edge,top),(x,a,top),(x,a,bottom),(x,b,bottom),
                   (x,b,top),(x,b+edge,top)], [w.SLOT*.48]*4)
    solid = cq.Workplane('XZ',origin=path.startPoint()).rect(width,gauge).sweep(path).val()
    assert solid.isValid() and width <= w.SPAN and gauge < w.SLOT
    return solid, dict(role=f'Nylon webbing · Thread {stock} through both rails',
                       dimensions=f'{width:g} mm wide · Central section',thickness=f'{gauge:g} mm')


def details(name, solid, original):
    lo, hi = w.bounds(solid)
    x,y,z = lo
    a,b,c = hi
    if name in ('Red','Black'):
        # Discard the fine tessellation used for the static section drawings.
        BRepTools.Clean_s(solid.wrapped)
        return {name:mesh(solid)}
    if name == 'PCB':
        normals = original.face_normals[:,2]
        return {key: original.submesh([np.flatnonzero(mask)],append=True)
                for key,mask in [('F',normals>.99),('B',normals<-.99),('edge',abs(normals)<=.99)]}
    if name == 'Lens':
        inside = original.submesh([np.flatnonzero(original.face_normals[:,2]<-.99)],append=True)
        inside.apply_translation([0,0,.02])
        return {'Lens':original,'ink':inside}
    if name == 'Glass':
        return {'bezel':original, 'lcd':mesh(w.centered_box(*w.ACTIVE,w.WINDOW,w.WINDOW,c,c+.02))}
    if name == 'Pack':
        fold = (c-z)*.16
        pouch = cq.Workplane().box(a-x-2*fold,b-y,c-z).edges().fillet(fold).val()
        pouch = pouch.translate(tuple((lo+hi)/2))
        return {'foil':mesh(pouch), 'amber':mesh(w.box(a-2*fold,a,y,b,z+.04,c-.04,.35)),
                'tin':mesh(w.box(x,x+fold*2,y,b,(z+c)/2-.1,(z+c)/2+.1,.24))}
    if name == 'PH':
        # Two crimp inspection slots on the outside.
        pitch = (a-x)/3
        slots = [w.centered_box((x+a)/2+i*pitch,(y+b)/2,pitch*.6,(b-y)*.65,z-1,z+.5)
                 for i in (-.5,.5)]
        return {'ivory':mesh(solid.cut(*slots)), 'tin':mesh(cq.Compound.makeCompound(
            [w.centered_box((x+a)/2+i*pitch,(y+b)/2,pitch*.5,(b-y)*.62,z+.37,z+.5)
             for i in (-.5,.5)]))}
    if name == 'Tail':
        return {'flex':original}
    return {name:original}


def scene(meshes, solids):
    data = catalog(meshes, solids)
    data['textures'] = surfaces.plots() | surfaces.artwork(solids['Lens'])
    strap, data['parts']['Strap'] = band(solids['Back'])
    worn, cable = w.closed(meshes), w.charging(meshes)
    pads = {n:(s,v) for n,_,s,_,v in w.board.pad_outlines()}
    instances, geometry = [], {}
    count = 0
    for name in [*meshes,'Strap']:
        if name in w.P:
            groups, pose = placement(name,pads)
            key = w.board.PARTS[name].item.footprint
        else:
            groups = {'webbing':mesh(strap)} if name=='Strap' else details(name,solids[name],meshes[name])
            key, pose = name, np.eye(4)
        for finish, m in groups.items():
            code = key+'/'+finish
            if code not in geometry:
                properties = surfaces.finish_data(name,finish)
                color = COLORS.get(finish,draw.color(name))
                if properties['opacity'] < 1:
                    color = '#b4e2ea'
                if finish in data['textures']:
                    color = '#ffffff'
                    properties['uv'] = ((m.vertices[:,:2]-m.bounds[0,:2])/m.extents[:2]).round(6).flatten().tolist()
                geometry[code] = dict(points=m.vertices.round(4).flatten().tolist(),
                                      faces=m.faces.flatten().tolist(), finish=finish,
                                      color=color, **properties)
            count += len(m.faces)
            instances.append(dict(name=name, geometry=code, pose=pose.round(6).flatten().tolist(),
                                  worn=name in worn or name=='Strap', cable=name in cable or name=='Strap'))
    print(f'Viewer checked {len(w.P)} component models, {len(geometry)} primitives, {count} triangles')
    return dict(meshes=instances, geometry=geometry, **data)
