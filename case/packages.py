"""Component-space models in mm, X right, Y up, +Z away from the solder side."""
from collections import defaultdict
from functools import cache
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

import cadquery as cq
import numpy as np
from OCP.Quantity import Quantity_Color
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDF import TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool
import trimesh
from shapely.geometry import Point, Polygon

import watch as w
from watch import board, box, centered_box, disk, find, one, text


@cache
def packages3d():
    # The same pinned, signed binary cache as the Pages KiCad installation.
    nix = ['nix', '--extra-experimental-features', 'nix-command']
    expr = '(import ./nixpkgs.nix { config = {}; overlays = []; }).kicad.libraries.packages3d.outPath'
    path = Path(subprocess.check_output([*nix, 'eval', '--impure', '--raw', '--expr', expr],
                                        cwd=w.ROOT, text=True))
    if not path.exists():
        subprocess.run([*nix, '--option', 'require-sigs', 'true', 'copy', '--from',
                        'https://cache.nixos.org', path], check=True)
    return path/'share/kicad/3dmodels'


# KiCad StepUp face finishes, by linear red channel (unique in this selection).
FINISH = {65: 'tin', 71: 'gold', 44: 'mark', 2: 'mould', 1: 'carbon', 78: 'ivory',
          12: 'ceramic', 11: 'steel', 6: 'mould'}


def step(library):
    family, name = re.search(r'KiCad 10 (.*?):([^)]*)\)', text(one(library, 'descr')[1])).groups()
    path = packages3d()/(family+'.3dshapes')/(name+'.stpZ')
    doc = TDocStd_Document(TCollection_ExtendedString('W1'))
    reader = STEPCAFControl_Reader()
    with ZipFile(path) as archive, tempfile.TemporaryDirectory() as folder:
        filename = Path(folder)/'model.step'
        filename.write_bytes(archive.read(archive.namelist()[0]))
        reader.ReadFile(str(filename))
        if not reader.Transfer(doc):
            raise ValueError(path)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    palette = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    faces = defaultdict(list)
    for i in range(1, roots.Length()+1):
        shape = cq.Shape.cast(tool.GetShape_s(roots.Value(i)))
        for face in shape.Faces():
            color = Quantity_Color()
            if not palette.GetColor(face.wrapped, XCAFDoc_ColorType.XCAFDoc_ColorSurf, color):
                raise ValueError(path)
            faces[FINISH[round(color.Red()*100)]].append(face)
    return {key: cq.Compound.makeCompound(group) for key, group in faces.items()}


def mesh(shape):
    vertices, faces = shape.tessellate(.018, .58)
    return trimesh.Trimesh([p.toTuple() for p in vertices], faces)


# Body finish, and a point in pin one's metal foot (K for side LEDs, A5 for USB).
# This datum belongs to the package, independent of placement and land movement.
LIBRARY = {
    'R_0402': (None, -.43, 0), 'C_0402': (None, -.42, 0), 'C_0603': (None, -.7, 0),
    'R_0603': (None, -.7, 0), 'SOT-23': ('mould', -1.1, .95), 'SOT-553': ('mould', -.71, .5),
    'SC-70-5': ('mould', -.98, .65), 'SC-70-6': ('mould', -.98, .65),
    'TSOT-23-5': ('mould', -1.25, .95), 'SOD-523': ('mould', -.72, 0),
    'SOT-563': ('mould', -.71, .5), 'Crystal_3215': ('mould', 1.25, 0),
    'LGA-12_2x2': ('mould', -.77, .75), 'HLGA-10_2x2': ('mould', -.77, .25),
    'PKMCS0909E': ('mould', -4.2, 0), 'SM03B-SRSS-TB': ('ivory', -1, 2.05),
    'USB4135-GF-A': ('tin', -.5, 3.1),
}

# Package drawing dimensions (body X,Y,Z), first terminal X,Y, finish.
DRAWINGS = {
    'BMD-340': (15, 10.2, 1.9, -2.85, -4.4, 'substrate'),
    'S2B-PH-SM4-TB': (7.9, 7.6, 5.5, -1, 2.85, 'ivory'),
    'AYF531035': (3.2, 7, 1, -1.15, 2.25, 'ivory'),
    'EVQP7J01P': (2.9, 3.5, 1.35, -.725, -1.8, 'steel'),
    'TDFN-8_2x2': (2, 2, .8, -.94, .75, 'mould'),
    'DLH0010A': (2.2, 2, .8, -1, .8, 'mould'),
    'VSOP38338': (2, 2, .8, .92, -.75, 'mould'),
    'DPY0002A': (1, .6, .375, -.35, 0, 'mould'),
    'SOT-523': (.8, 1.6, .8, -.645, .5, 'mould'),
    'LGA-5_3.5x2.65_Mic': (3.5, 2.65, 1.1, 1.364, .8375, 'steel'),
    'VEML3328': (1.25, 2, .6, -.35, -.95, 'mould'),
    'TEMD5110X01': (5, 4.24, 1.12, -2.225, 0, 'ir'),
    'CUW_Y3SH_B2': (3.8, 1, .8, -1.65, .105, 'ivory'),
    'VSMY14940': (3, 1.1, 1, -1.35, 0, 'ivory'),
    'APHF1608': (.8, 1.6, .7, -.35, -.65, 'ivory'),
}


def drawn(fp, library):
    width, length, h, px, py, body = DRAWINGS[fp]
    shapes = defaultdict(list)
    # Narrow the contact to leave the solder toe visible.
    for pad in find(library, 'pad'):
        if not text(pad[1]):
            continue
        x, y = map(float, one(pad, 'at')[1:3])
        a, b = map(float, one(pad, 'size')[1:3])
        if fp == 'CUW_Y3SH_B2':
            a,b = .73,.49
        if fp == 'SOT-523':
            shapes['tin'].append(centered_box(x*.68, -y, abs(x)*.55, b*.66, .06, h*.55))
        shapes['tin'].append(centered_box(x, -y, a*.72, b*.67, 0, .09))
    u, v = width/2, length/2
    def shell(z, top, radius=.06):
        return box(-u, u, -v, v, z, top, radius)
    if fp == 'BMD-340':
        shapes[body].append(shell(.08, .52))
        shapes['steel'].append(box(-3.15, u-.28, -v+.25, v-.25, .52, h, .26))
        # Shield flange and printed inverted-F antenna at the keep-out end.
        shapes['tin'].append(box(-3.27, u-.16, -v+.13, v-.13, .52, .69, .29))
        for x in [-u+.5, -u+1.25, -u+2]:
            shapes['gold'].append(box(x, x+.27, -v+.65, v-1.2, .52, .54))
        for x, y in [(-u+.5, v-1.2), (-u+1.25, -v+.65)]:
            shapes['gold'].append(box(x, x+1.02, y, y+.27, .52, .54))
    elif fp == 'S2B-PH-SM4-TB':
        # Offset origin, rear recess and the PH insertion volume from the fit model.
        shapes[body].append(box(-u,u,-v-.6,v-.6,.08,h,.11).cut(
            box(-3.15,3.15,1.6,4,-1,h+1), box(-2.94,2.94,-5,.45,.34,4.86),
            box(-1.6,1.6,-5,-1,4,h+1)))
        for x in (-1,1):
            shapes['tin'].append(centered_box(x, 2.1, .5, 1.8, .05, 1.3))
    elif fp == 'AYF531035':
        # The lands are centred on the origin and the body is not.
        mouth = float(one(list(find(library, 'fp_rect'))[0], 'end')[1])
        back = mouth-width
        shapes[body].append(box(back+.06,mouth,-v,v,.08,h,.06).cut(
            box(mouth-w.INSERT,3,-2.8,2.8,.25,.65), box(-3,.3,-3,3,.66,2)))
        shapes['carbon'].append(box(back+.06,.32,-3,3,.67,h,.08))
        for i in range(10):
            shapes['gold'].append(box(back,mouth-w.INSERT,(i-4.5)*.5-.075,(i-4.5)*.5+.075,.02,.67))
    elif fp == 'EVQP7J01P':
        shapes['mould'].append(shell(.08,h-.17,.17))
        shapes[body].append(shell(h-.17,h,.17).cut(disk(0,0,.8,.8,2)))
        shapes['gold'].append(disk(0,0,.74,h-.17,h-.025))
        shapes['ivory'].append(box(u-.1,2.1,-.55,.55,.7,1.3,.12))
    elif fp == 'LGA-5_3.5x2.65_Mic':
        hole, = (pad for pad in find(library,'pad') if pad[2] == 'np_thru_hole')
        x,y = map(float, one(hole,'at')[1:3])
        radius = float(one(hole,'drill')[1])/2
        shapes['substrate'].append(shell(.08,.24).cut(disk(x,-y,radius,0,.3)))
        shapes[body].append(shell(.24,h,.32))
        shapes['gold'].append(w.ring(x,-y,.62,radius+.02,0,.08))
    elif fp == 'TEMD5110X01':
        shapes[body].append(shell(.08,h,.16))
        shapes['mark'].append(box(-u+.2,-u+.38,-v+.35,v-.35,h,h+.003))
    elif fp in ('CUW_Y3SH_B2', 'VSMY14940'):
        shapes[body].append(shell(.08,h,.12))
        color = 'optic' if fp == 'VSMY14940' else 'phosphor'
        shapes[color].append(box(-u*.68,u*.68,-v-.005,-v+.09,.17,h-.09,.04))
    elif fp in ('VEML3328', 'APHF1608'):
        shapes[body].append(shell(.08,h*.62))
        shapes['optic'].append(shell(h*.62,h))
        for i, key in enumerate(['gold','ir','phosphor']):
            shapes[key].append(centered_box(0, (i-1)*length/4, width*.5,length*.19,h*.62,h-.04))
    else:
        shapes[body].append(shell(.08,h))
    if body == 'mould' or fp == 'BMD-340':
        shapes['mark'].append(disk(px*.68,py*.72,min(.105,width*.08),h,h+.003))
    return {k:cq.Compound.makeCompound(v) for k,v in shapes.items()}


@cache
def package(fp):
    library = board.library(fp)
    if fp in LIBRARY:
        body, px, py = LIBRARY[fp]
        shapes = step(library)
    else:
        *_, px, py, body = DRAWINGS[fp]
        shapes = drawn(fp, library)
    groups = {k:mesh(s) for k,s in shapes.items()}
    if fp == 'PKMCS0909E':
        for m in groups.values():
            m.apply_translation([0,0,-.03])
    if fp == 'SM03B-SRSS-TB':
        for m in groups.values():
            m.apply_translation([0,-.1,0])
    if fp == 'LGA-12_2x2':
        # The generic stack is taller than the ST package. Keep its pad plane.
        for m in groups.values():
            m.vertices[:,2] = np.interp(m.vertices[:,2], [0,.025,1.025], [0,.025,.75])
    metal = 'gold' if fp in ('USB4135-GF-A','PKMCS0909E') else 'tin'
    triangles = groups[metal].triangles
    feet = triangles[triangles[:,:,2].max(1) < .011]
    assert any(Polygon(t[:,:2]).distance(Point(px,py)) < .001 for t in feet), fp
    if 'mark' in groups and fp in LIBRARY:
        mark = groups['mark'].bounds.mean(0)[:2]
        assert all(a*b > 0 for a,b in zip(mark, (px,py)) if b), fp
    return groups, body, np.array([px,py,0,1])


def placement(ref, pads):
    fp = board.PARTS[ref].item.footprint
    groups, body, pin = package(fp)
    side,x,y,angle = w.P[ref]
    pose = trimesh.transformations.rotation_matrix(np.deg2rad(angle), [0,0,1])
    if side == 'B':
        pose = pose @ np.diag([1,-1,-1,1])
    pose[:3,3] = [x,y,0 if side == 'F' else -w.T]
    # Compare the actual mounted mesh against the independent F.Fab envelope.
    lo, hi = w.bounds(w.fab(ref))
    vertices = np.concatenate([m.vertices for m in groups.values()])
    outline = groups[body].vertices if body else vertices
    if fp == 'USB4135-GF-A':  # exclude the flared board tabs below the shell
        outline = outline[outline[:,2] > .45]
    mounted = trimesh.transform_points(outline,pose)
    assert np.allclose([mounted[:,:2].min(0),mounted[:,:2].max(0)],
                       [lo[:2],hi[:2]],atol=.065), (ref, mounted.min(0), mounted.max(0), lo, hi)
    z = trimesh.transform_points(vertices,pose)[:,2]
    height = np.ptp(z)
    assert abs(height-(hi-lo)[2]) <= .18 and abs(z.min() if side=='F' else z.max()+w.T)<.01, (ref,height)
    number = 'K' if 'K' in board.PARTS[ref].pins else next(iter(board.PARTS[ref].pins))
    land_side, polygon = pads[ref+'.'+number]
    tip = pose @ pin
    assert side == land_side and board.gap([tip[:2]],polygon) < 1e-5, (ref,number,tip)
    for a,b in [(1,0),(0,1)]:
        assert np.allclose((pose @ [a,b,0,1])[:2], board.place(w.P[ref], a,-b)), ref
    return groups, pose
