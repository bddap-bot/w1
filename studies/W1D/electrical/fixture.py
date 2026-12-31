"""D2 inert contact fixture. Rear up, twelve at +Y, dimensions in mm."""
import json
from math import dist, hypot, radians, tan
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

import cadquery as cq
import trimesh

from bom import BOARD_ONLY, CONTACTS, OUT
from inspector import geometry

HERE = Path(__file__).resolve().parent
# Front PCB surface at Z=0. Heights below are measured away from the LCD.
PAD = .83
PROJECTION, STROKE = 4.10, 1.30
NOSE = PAD + PROJECTION - STROKE
STOP = 5.60
Y = 12.515
# X, Y and diameter. Round primary guides with a loose third key against inversion.
GUIDES = ((-30, Y, 6), (30, Y, 5), (30, Y+5.5, 3))
# Rectangular bounds are xmin, xmax, ymin, ymax, zmin, zmax.
BAR = (-36, 36, Y-8, Y+8, STOP, 12)
FOOT = (-8, 2.58, Y-2.1, Y+2.1, NOSE, STOP)
FLOOR = -3.6


def box(a, b, c, d, e, f):
    return cq.Solid.makeBox(b-a, d-c, f-e, (a, c, e))


def post(x, y, d, bottom, top):
    return cq.Solid.makeCylinder(d/2, top-bottom, (x,y,bottom))


def gap(x, y, b):
    return hypot(max(b[0]-x, 0, x-b[1]), max(b[2]-y, 0, y-b[3]))


def overlaps(a, b, n=3):
    return all(a[i] < b[i+1]-1e-6 and b[i] < a[i+1]-1e-6 for i in range(0, 2*n, 2))


def read_watch():
    """Use the actual exported TP copper and every Fab rectangle, plus the CAD envelopes."""
    scene = json.loads((OUT.parent/'scene.json').read_text())
    assert scene['id'] == 'D2'
    parts = {}
    for p in scene['parts']:
        if p['group'] in ('case', 'lens', 'strap', 'battery', 'plug'):
            continue
        x,y,z = zip(*p['vertices'])
        parts[p['name']] = (-max(x), -min(x), min(y), max(y), -max(z), -min(z))
    assert parts['Board'] == (-23.95,21.95,-14.7,16.7,0,.8)
    assert parts.pop('SWD and GPIO') == (-6.995,1.575,11.405,13.625,.8,PAD)
    pcb = geometry(OUT)
    assert pcb['outline']['body'] == [-21.95,-14.7,23.95,16.7,.8] and pcb['thickness'] == .8
    points, bodies = {}, set()
    # Board inspector coordinates are X right, Y down as viewed through the LCD.
    for ref,f in pcb['features'].items():
        if ref in BOARD_ONLY:
            continue
        if ref in CONTACTS:
            (pin,x,y,outline), = f['pads']
            assert f['layer'] == 'B.Cu' and pin == '1' and [x,y] == f['center']
            assert [round(a,4) for a in outline] == [.95,.95,.22]
            points[ref] = (-x,-y)
            continue
        # Height reservations for all footprints, even small passives absent in Fit Lab.
        x0,y0,x1,y1 = f['body']
        if f['layer'] == 'B.Cu':
            z = (.8, {'J2':4.05,'J3':4.95}.get(ref,3.2))
        else:
            assert f['layer'] == 'F.Cu'
            z = (-2.30,0)
        parts[ref] = (-x1,-x0,-y1,-y0,*z)
        bodies.add(ref)
    assert len(bodies) == 139 and {'C45','C21','U1','U11','J2','J3'} <= bodies
    expected = {f'TP{i+1}': (round(1.1-1.27*(i%7),2), (11.88,13.15)[i//7]) for i in range(14)}
    assert points == expected, 'Check the rear view and pad order against the board'
    return parts, points, pcb['outline']['body'][4]


def nest(parts):
    # Two northern datums, one eastern datum. Float away from those edges.
    # The underside USB gate clears the seated shell but blocks an overturned one.
    seats = [(-9,9,14.10,16.35,FLOOR,0), (-23,-21.35,-12.5,-9.5,FLOOR,0),
             (21.25,23.95,-12.5,-9.5,FLOOR,0)]
    fences = [(-19,-15,16.7,19,FLOOR,2), (3,8,16.7,19,FLOOR,2),
              (21.95,23.95,-12.5,-9.5,FLOOR,2), (-26,-24.35,-.7,1.7,FLOOR,4.5),
              (-19,-14,-17,-15.1,FLOOR,2), (15,19,-17,-15.1,FLOOR,2),
              (22.35,24.35,-4,3,FLOOR,.2)]
    for seat in seats:
        assert overlaps(seat, parts['Board'], 2)
    for name,b in parts.items():
        assert b[4] >= FLOOR+1.2, name
        # Straight vertical insertion. The swept box extends to +infinity.
        assert not any(overlaps(b[:5]+(20,), s) for s in seats+fences), name
        assert all(gap(x,y,b) > 5 for x,y,_ in GUIDES), name
    # All three incorrect faces/orientations preserving the rectangular outline.
    usb = parts['USB-C shell']
    for sx,sy in [(-1,-1),(-1,1),(1,-1)]:
        x = sorted(-1+sx*(a+1) for a in usb[:2])
        y = sorted(1+sy*(a-1) for a in usb[2:4])
        z = sorted(.4+sx*sy*(a-.4) for a in usb[4:])
        assert any(overlaps(x+y+z, s) for s in fences), (sx,sy)
    base = box(-37,37,-20,22,-6.6,FLOOR)
    stops = [post(x,y,10,FLOOR,STOP) for x,y,_ in GUIDES[:2]]
    pins = [post(x,y,d,FLOOR,15.6) for x,y,d in GUIDES]
    return base.fuse(*(box(*a) for a in seats+fences), *stops, *pins).clean()


def bridge(points):
    bar = box(*BAR).fuse(box(*FOOT))
    guides = [post(x,y,d+(.20 if d>3 else .60),0,17) for x,y,d in GUIDES]
    plate = bar.cut(*guides).clean()
    # A nominal socket envelope for sighting only. Check the through bores as a group.
    holes = [post(x,y,.86,0,17) for x,y in points.values()]
    drilled = plate.cut(*holes).clean()
    expected = len(points)*holes[0].Volume()*(BAR[5]-NOSE)/17
    assert abs(plate.Volume() - drilled.Volume() - expected) < 1e-5
    return drilled


def stand_in(parts, points, radius):
    board = cq.Workplane('XY').newObject([box(*parts['Board'])]).edges('|Z').fillet(radius).val()
    # Include the nearest capacitor, the module and the full mated J3 keep-out.
    keys = [name for name in parts if name.endswith((' body',' stem'))]
    blocks = ['USB-C shell','U1','C21','Barometer','Sounder allowance','J3',
              'IR receiver','IR transmitter','IR lens','Flashlight', *keys]
    dummy = board.fuse(*(box(*parts[name]) for name in blocks)).clean()
    # Recesses are visual centering targets. The surrogate never takes probes.
    dummy = dummy.cut(*(post(x,y,.80,.60,1) for x,y in points.values())).clean()
    a,b = parts['LCD module'], parts['SolarBIT']
    front = box(*a[:4],-1.50,0).fuse(box(*b[:4],-2.30,0), box(b[1],a[0],-2,2,-.4,0)).clean()
    return dummy, front


def probe():
    # FEINMETALL F11118S053N040 + H111LI. Compressed test position.
    # Reserve the complete external sleeve envelope. No internal spring or wire.
    h = .265/tan(radians(15))
    tip = cq.Solid.makeCone(0,.265,h,(0,0,PAD))
    return tip.fuse(post(0,0,.53,PAD+h,NOSE-.10),
                    post(0,0,1,NOSE-.10,NOSE), post(0,0,.86,NOSE,NOSE+17.6)).clean()


def check(parts, points, base, plate, dummy, front):
    # Target allowances. Re-run with measured values before considering contact.
    xy = dict(pointing=.09, board_to_copper=.05, datum_repeat=.03, hole_location=.03,
              guide_play=.10, tilt_at_tip=.02)
    aim = sum(xy.values())
    pad_margin = .475-aim-.04-.03  # Allow contact radius and mask error.
    assert pad_margin > .05
    # Loose board at the far corner of the pocket instead of against the datums.
    loose = pad_margin + xy['datum_repeat'] - hypot(.4,.4)
    assert loose < 0
    z = dict(socket_projection=.10, stop_height=.10, pcb=.08, surface=.02, bow=.10)
    lo,hi = STROKE-sum(z.values()), STROKE+sum(z.values())
    assert 0 < lo < hi <= 2 < 2.8
    nearest = min((gap(x,y,b), name, ref) for ref,(x,y) in points.items()
                  for name,b in parts.items() if b[5] > PAD)
    shaft_margin = nearest[0]-.265-aim-.075
    assert shaft_margin > 0, nearest
    c21 = gap(*points['TP1'],parts['C21'])
    assert c21 > .84
    # Keep both rows inside the support polygon. The glass clears the rail.
    assert all(-9 < x < 9 and -9.5 < y < 14.1 for x,y in points.values())
    assert 14.1-parts['LCD module'][3] >= .79
    # Use even the tallest envelope under the nose for every socket collar.
    underfoot = max(b[5] for b in parts.values() if overlaps(FOOT,b,2))
    headroom = NOSE-.10-underfoot-sum(v for k,v in z.items() if k != 'socket_projection')
    assert headroom > 0
    assert STOP-max(b[5] for b in parts.values()) > .6
    # Empty bridge can descend without touching the dummy. Inverted and
    # 180-degree placements meet a key before free tips reach the board.
    assert 15.6-12 > hi
    for axis in [(1,0,0),(0,1,0),(0,0,1)]:
        pivot = (0,Y,(STOP+12)/2)
        end = tuple(a+b for a,b in zip(pivot,axis))
        turned = plate.rotate(pivot,end,180).translate((0,0,2))
        assert turned.intersect(base).Volume() > 1, axis
    for a,b in [(base,plate),(base,dummy),(base,front),(plate,dummy)]:
        assert a.intersect(b).Volume() < 1e-6
    assert base.distance(plate) < 1e-6 and base.distance(dummy) < 1e-6
    assert plate.distance(dummy) > .35
    assert all(dist(a,b) >= 1.27-1e-6 for a in points.values() for b in points.values() if a != b)
    return dict(frame='rear up, +Y twelve, mm', contacts=points, placement_xy_mm=xy,
                landing_margin_mm=round(pad_margin,3), loose_board_margin_mm=round(loose,3),
                nearest=nearest, TP1_to_C21_mm=round(c21,4),
                shaft_margin_mm=round(shaft_margin,3), stack_mm=z,
                stroke_range_mm=[round(lo,3), round(hi,3)], collar_clearance_mm=round(headroom,3),
                force_at_2mm_N=round(.4*len(points),2), screened_envelopes=len(parts))


def build():
    parts, points, radius = read_watch()
    base, plate = nest(parts), bridge(points)
    dummy, front = stand_in(parts, points, radius)
    checks = check(parts, points, base, plate, dummy, front)
    assembly = cq.Assembly(name='D2 fixture study')
    with TemporaryDirectory() as work:
        tmp = Path(work)
        for name,obj,rgb,flip in [('01-nest',base,'#224248',False), ('02-bridge',plate,'#77abb0',True),
                                  ('03-board',dummy,'#518051',False), ('04-face',front,'#efdbaf',True)]:
            assert obj.isValid() and len(obj.Solids()) == 1, name
            assembly.add(obj,name=name,color=cq.Color(rgb))
            if flip:
                obj = obj.rotate((0,0,0),(0,1,0),180)
            b = obj.BoundingBox()
            obj = obj.translate((-(b.xmin+b.xmax)/2,-(b.ymin+b.ymax)/2,-b.zmin))
            path = tmp/(name+'.stl')
            obj.exportStl(str(path), .012, .10)
            mesh = trimesh.load_mesh(path)
            assert mesh.is_volume and mesh.body_count == 1 and abs(mesh.bounds[0,2]) < 1e-5, name
            assert abs(mesh.volume-obj.Volume()) < .001*obj.Volume(), name
        # Only the review STEP contains compressed probes and target surfaces.
        pin = probe()
        assert pin.isValid() and abs(pin.BoundingBox().zmin-PAD) < 1e-5
        pad = cq.Workplane('XY').box(.95,.95,.03).edges('|Z').fillet(.22).val().translate((0,0,.815))
        assert pad.distance(pin) < 1e-6 and pad.intersect(pin).Volume() < 1e-6
        assert pin.translate((*points['TP1'],0)).intersect(plate).Volume() < 1e-6
        for ref,(x,y) in points.items():
            assembly.add(pad.translate((x,y,0)),name=ref,color=cq.Color('#b86f40'))
            assembly.add(pin.translate((x,y,0)),name='Probe '+ref,color=cq.Color('#ca9339'))
        assembly.export(str(tmp/'D2-fixture.step'))
        (tmp/'checks.json').write_text(json.dumps(checks,indent=2)+'\n')
        with ZipFile(OUT.parent/'D2-fixture.zip','w',ZIP_DEFLATED,compresslevel=9) as z:
            for path in sorted(tmp.iterdir()):
                z.write(path,path.name)
            z.write(HERE/'fixture.md','README.md')
            for name in ('LICENSE-MIT','LICENSE-APACHE'):
                z.write(HERE.parents[2]/name,name)
    print('D2 fixture. Inert alignment gauges only.', json.dumps(checks))


if __name__ == '__main__':
    build()
