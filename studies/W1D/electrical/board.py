"""Generate the D2 engineering layout and its mechanical constraints for KiCad 10."""
import argparse
from collections import Counter, defaultdict
import json
from math import hypot, isclose, pi, sqrt
import re
from pathlib import Path
from shutil import copyfile, copytree
from subprocess import run
from tempfile import TemporaryDirectory

import antenna
import connectivity
from harvester import PVSW_BOUNDS, TH_REF_BOUNDS, vias
from library import write_library
from markings import markings, TARGETS
from placement import lands, Pad
from microphone import check_pair
from optics import LANDS
from traces import FLEX_SLOT, connect
from schematic import OUT, uid

DEST = OUT / 'W1D.kicad_pcb'
COPPER = ('F.Cu', 'In1.Cu', 'In2.Cu', 'In3.Cu', 'In4.Cu', 'B.Cu')
LAYERS = {0:'F.Cu', 4:'In1.Cu', 6:'In2.Cu', 8:'In3.Cu', 10:'In4.Cu', 2:'B.Cu', 1:'F.Mask', 3:'B.Mask',
          5:'F.SilkS', 7:'B.SilkS', 13:'F.Paste', 15:'B.Paste', 17:'Dwgs.User', 25:'Edge.Cuts', 35:'F.Fab', 33:'B.Fab'}


def rims(part, z):
    """Recover each closed boundary of one planar face from its triangle edges."""
    edges = Counter()
    for face in part['faces']:
        points = [part['vertices'][i] for i in face]
        if all(p[2] == z for p in points):
            for a, b in zip(points, points[1:] + points[:1]):
                edges[tuple(sorted((tuple(a[:2]), tuple(b[:2]))))] += 1
    adjacent = defaultdict(set)
    for (a,b), count in edges.items():
        assert count in (1,2)
        if count == 1:
            adjacent[a].add(b)
            adjacent[b].add(a)
    assert all(len(neighbors) == 2 for neighbors in adjacent.values())
    while adjacent:
        todo, ring = [next(iter(adjacent))], set()
        while todo:
            point = todo.pop()
            if point not in ring:
                ring.add(point)
                todo.extend(adjacent.pop(point))
        yield ring


def bounds(points):
    xs, ys = zip(*points)
    return min(xs), min(ys), max(xs), max(ys)


def profile(points):
    left, bottom, right, top = bounds(points)
    radius = round(top - max(y for x,y in points if x == left), 5)
    assert 0 < radius < min(right-left, top-bottom)/2
    for x,y in points:
        dx = max(0, left+radius-x, x-right+radius)
        dy = max(0, bottom+radius-y, y-top+radius)
        assert isclose(hypot(dx,dy), radius, abs_tol=.00002)
    return left, bottom, right, top, radius


def xy(x,y):
    return f'{100+x:.6f} {100-y:.6f}'


def exclusions():
    # Raytac §2.2 also reserves a smaller area on the module side.
    yield 'BLE antenna', COPPER, (-21.95,-14.7,23.95,-10.9)
    yield 'BLE margin', COPPER[:-1], (-21.95,-14.7,23.95,-10.7)
    yield 'RF matching', ('B.Cu',), (-12.25,-10.9,-10.65,-9.7)
    yield 'Solar boost switch', COPPER[:-1], PVSW_BOUNDS
    yield 'Thermistor reference', COPPER[:-1], TH_REF_BOUNDS
    yield 'NFC coil', COPPER[:-1], (-19.55,10.4,-14.85,16.7)


def keepout(name, layers, limits):
    left,bottom,right,top = limits
    corners = [(left,bottom),(right,bottom),(right,top),(left,top)]
    points = ''.join(f'(xy {xy(x,y)})' for x,y in corners)
    copper = ' '.join(f'"{layer}"' for layer in layers)
    return (f'(zone (layers {copper})(uuid "{uid("board/"+name)}")(name "{name}")'
            '(hatch edge 0.5)(connect_pads (clearance 0))(min_thickness 0.2)'
            '(keepout (tracks not_allowed)(vias not_allowed)(pads not_allowed)'
            '(copperpour not_allowed)(footprints allowed))'
            f'(polygon (pts {points})))')


def check_planes(saved):
    """Read actual copper layers and all refilled planes back from KiCad."""
    layers = saved.split('(layers ',1)[1].split('(setup ',1)[0]
    assert tuple(re.findall(r'\(\d+ "([^"]+\.Cu)" ', layers)) == COPPER
    planes = []
    for zone in saved.split('(zone ')[1:]:
        if '(keepout ' in zone:
            continue
        layer = re.search(r'\(layer "([^"]+)"',zone)[1]
        net = re.search(r'\(net "([^"]+)"',zone)[1]
        assert f'(filled_polygon (layer "{layer}")' in zone, (layer,net)
        planes.append((layer,net))
    assert sorted(planes) == [('In1.Cu','GND'),('In3.Cu','V3'),('In4.Cu','GND')]


def check_compass_loop(saved):
    """Require both direct connections in KiCad's refilled board."""
    from bom import fields, pair, read_board

    board = read_board(saved)
    assert not any(['MAGREF'] in fields(v,'net') for v in fields(board,'via'))
    legs = {
        'MAGREF': {(104.3,107.2625), (104.5,108.1)},
        'GND': {(103.8,107.2625), (103.6,108.1)},
    }
    for segment in fields(board,'segment'):
        (name,), = fields(segment,'net')
        if name not in ('MAGREF', 'GND'):
            continue
        points = {pair(segment,'start'), pair(segment,'end')}
        if name == 'GND' and points != legs.get(name):
            continue
        assert points == legs.pop(name, None)
        assert fields(segment,'layer') == [['B.Cu']]
        assert float(fields(segment,'width')[0][0]) == .24
    assert not legs, legs


def check_exclusions(saved):
    """Read back the copper restrictions after KiCad refills and saves the PCB."""
    for name,layers,limits in exclusions():
        zone, = [z for z in saved.split('(zone ')[1:] if f'(name "{name}")' in z]
        actual = re.search(r'\(layers? ([^)]+)\)',zone)[1].replace('"','').split()
        assert set(actual) == set(layers)
        assert all(f'({item} not_allowed)' in zone for item in ('tracks','vias','pads','copperpour'))
        polygon = zone.split('(polygon (pts ',1)[1].split('))',1)[0]
        points = [(round(float(x)-100,5), round(100-float(y),5))
                  for x,y in re.findall(r'\(xy ([\d.]+) ([\d.]+)',polygon)]
        assert len(points) == 4 and bounds(points) == limits
        for a,b in zip(points,points[1:]+points[:1]):
            assert (a[0] == b[0]) != (a[1] == b[1])


def outline(label, shape):
    left, bottom, right, top, radius = shape
    corners = []
    for sx,sy in [(1,1),(-1,1),(-1,-1),(1,-1)]:
        cx = (right if sx > 0 else left) - sx*radius
        cy = (top if sy > 0 else bottom) - sy*radius
        ends = [xy(cx + sx*radius,cy), xy(cx,cy + sy*radius)]
        if sx != sy:
            ends.reverse()
        corners.append((ends[0],xy(cx+sx*radius/sqrt(2),cy+sy*radius/sqrt(2)),ends[1]))
    style = '(stroke (width 0.05) (type default))(layer "Edge.Cuts")'
    for n,(start,mid,end) in enumerate(corners):
        tag = f'board/{label}/{n}'
        yield (f'(gr_arc (start {start})(mid {mid})(end {end}){style}'
               f'(uuid "{uid(tag+"arc")}"))')
        yield (f'(gr_line (start {end})(end {corners[(n+1)%4][0]}){style}'
               f'(uuid "{uid(tag+"line")}"))')


def feature(ref, point, value, pad, contact):
    side = 'B' if contact else 'F'
    path = f'(path "/{uid(ref)}")' if contact else ''
    kind = 'smd' if contact else 'board_only'
    fields = ''.join(f'(property "{key}" "{v}" (at 0 0)(layer "{side}.Fab")(hide yes)'
                     f'(effects (font (size .5 .5))) (uuid "{uid(ref+key)}"))'
                     for key, v in [('Reference',ref),('Value',value)])
    return (f'(footprint "W1D:{"Contact" if contact else "MicBore"}" (layer "{side}.Cu")'
            f'(locked yes)(uuid "{uid("board/"+ref)}")(at {xy(*point)}){path}{fields}'
            f'(attr {kind} exclude_from_pos_files exclude_from_bom)'
            f'(pad {pad}(uuid "{uid("board/pad/"+ref)}")))')


def assembly_spacing(pads, bodies, components):
    """Compare same-face outlines with the JLCPCB SMT guide. See board.md."""
    from itertools import combinations
    from shapely.geometry import box
    from shapely.ops import unary_union

    # Only use the applicable subset of the September 2026 table. Dimensions
    # include any protruding lands. Flag extrapolations separately.
    sizes = {
        '0402': ('R_0402','R_0402_CC','ERA2A','ERA2A_PMIC','CPF0402','TNPW0402',
                 'C1005','C1005_X7R','C_GRM15_C0G','C_0402_Xtal'),
        '0603': ('R_0603_HP','C_0603_Input','C_GRM18','C_GRM18_X7R'),
        '0805': ('C_0805',),
        '1206': ('C_1206','C3216X5R1A107M160AC'),
        'SOT': ('DBV0005A','DBV0006A','DCK0005A','DCK0006A'),
        'QFN': ('RPW0010A','AEM13920_QFN40'),
    }
    classes = {pattern:name for name,patterns in sizes.items() for pattern in patterns}
    proxies = {'DRV0006':'QFN','DSK0010A':'QFN','T520_A':'1206'}
    guides = classes | proxies

    def recommended(a, b):
        if 'QFN' in (a,b):
            return 1.
        if a == b == '1206':
            return .35
        if '1206' in (a,b):
            return .25 if 'SOT' not in (a,b) else .20
        if 'SOT' in (a,b):
            return .4 if a == b else .20
        return .15 if a == b == '0402' else .18

    packages = {}
    shapes = {ref:[bodies[ref][1]] for ref in components}
    for p in pads:
        if p.ref not in components:
            continue
        assert packages.setdefault(p.ref,p.package) == p.package
        shapes[p.ref].append(box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2))
    assert packages.keys() == components.keys()
    outline = {ref:unary_union(shapes[ref]) for ref,pattern in packages.items() if pattern in guides}
    family = {ref:guides[packages[ref]] for ref in sorted(outline)}
    unknown = sorted(components.keys()-family.keys())
    approximate = sorted(ref for ref in family if packages[ref] in proxies)
    flagged = []
    compared = 0
    # Retain spacing at the eFuse, the charger corner, both load switches
    # and the microphone buffers. Include lands even on the same net.
    protected = {
        ('C11','R15'), ('C12','C43'), ('R2','U4'), ('U13','U14'),
        ('C28','U8'), ('R3','U8'), ('R49','U8'), ('C32','U5'),
        ('C19','U2'), ('C38','U13'), ('R6','U2'), ('C13','C3'),
        ('R32','U14'), ('C40','U15'), ('R33','U14'), ('C41','U15'),
    }
    for a,b in combinations(family,2):
        if bodies[a][0] != bodies[b][0]:
            continue
        compared += 1
        gap = outline[a].distance(outline[b])
        target = recommended(family[a],family[b])
        if (a,b) in protected:
            assert gap >= target-1e-6, (a,b,gap,target)
            protected.remove((a,b))
            print(f'SMT guide {a}/{b}: {gap:.4f} mm, target {target:.2f} mm')
        if gap < target-1e-6:
            flagged.append(dict(refs=[a,b], gap_mm=round(gap,5), guide_mm=target,
                                proxy=a in approximate or b in approximate))
    assert not protected, ('missing spacing check', protected)
    flagged.sort(key=lambda row: row['gap_mm']-row['guide_mm'])
    print('SMT spacing:', len(family), 'classified,', len(unknown), 'unclassified,',
          compared, 'pairs,', len(flagged), 'below guide including',
          sum(row['proxy'] for row in flagged), 'proxy comparisons')
    return dict(family=family, unclassified=unknown, proxy=approximate, pairs=compared,
                below_guide=flagged, source='https://jlcpcb.com/help/article/minimum-spacing-for-smd-components')


def placement_screen(pads, components, flash, *, report=True):
    """Bound independent pick errors on both faces, including unclassified parts."""
    from itertools import combinations, product
    from math import cos, sin, radians
    from shapely.geometry import MultiPoint, box
    from shapely.ops import unary_union

    angles = tuple(range(-3,4))  # half degrees
    shift = .050
    samples = {}
    swept = {}

    def corners(w,h,t):
        c,s = cos(t),sin(t)
        for u,v in product((w/2,-w/2),(h/2,-h/2)):
            yield u*c-v*s, u*s+v*c

    def expanded(points, d):
        return MultiPoint([(u+i,v+j) for u,v in points for i,j in product((-d,d), repeat=2)]).convex_hull

    for ref,(_,x,y,w,h) in components.items():
        # Keep the narrower flash region distinct from the lead envelope.
        for size in ([(w,h),flash[ref]] if ref in flash else [(w,h)]):
            positions = [[(x+u,y+v) for u,v in corners(*size,radians(i/2))] for i in angles]
            # Between samples a corner follows an arc. Enclose the chord
            # plus the maximum sagitta in either coordinate. Translation
            # adds a square, not a disc. Convexification may overstate risk.
            # Taking one convex hull across the full yaw range can
            # invent contacts midway along a long side. Union the bounds
            # of short intervals so separate orientations stay distinct.
            fine = [[(x+u,y+v) for u,v in corners(*size,radians(i/8))] for i in range(-12,13)]
            error = hypot(*size)/2*(1-cos(radians(1/16)))
            bound = unary_union([expanded(a+b,shift+error) for a,b in zip(fine,fine[1:])])
            swept[ref] = swept[ref].union(bound) if ref in swept else bound
            samples.setdefault(ref,[]).append(positions)

    # Refine hits with independent angles. At any *one* angle the hull of
    # a rectangle translated by four extreme offsets covers exactly the
    # translations in the square. A positive intersection area is a witness
    # of possible overlap for the modeled rectangles, not a measured defect.
    from functools import lru_cache
    @lru_cache(None)
    def at(ref,i):
        return unary_union([expanded(group[i],shift) for group in samples[ref]])

    hits = []
    nearest = {}
    checked = Counter()
    def compare(a,b,side,other,pin=None):
        if components[a][0] != side:
            return
        kind = 'body' if pin is None else 'pad'
        checked[kind] += 1
        gap = swept[a].distance(other)
        if a not in nearest or gap < nearest[a][0]:
            nearest[a] = (gap,b,pin)
        if pin is None and (b not in nearest or gap < nearest[b][0]):
            nearest[b] = (gap,a,None)
        if gap > 1e-9:
            return
        def witness():
            order = sorted(range(len(angles)),key=lambda i:abs(angles[i]))
            pairs = product(order,order if pin is None else [None])
            for i,j in sorted(pairs,key=lambda p:max(abs(angles[k]) for k in p if k is not None)):
                area = at(a,i).intersection(other if j is None else at(b,j)).area
                if area > 1e-12:
                    return [angles[k]/2 if k is not None else None for k in (i,j)]
        hits.append(dict(refs=[a,b],kind=kind,pin=pin,angles_deg=witness()))

    for a,b in combinations(sorted(components),2):
        compare(a,b,components[b][0],swept[b])
    for p in pads:
        land = box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2)
        for ref in sorted(components):
            if p.ref!=ref:
                compare(ref,p.ref,p.side,land,p.pin or 'anchor')
    assert swept.keys()==components.keys()
    assert checked['body'] and checked['pad']
    if report:
        print('Placement sensitivity:', len(components), 'bodies,', dict(checked),
              'potential contacts', len(hits))
        for row in hits:
            print('Placement review', *row['refs'], row['kind'], row['pin'], row['angles_deg'])
        assert nearest.keys()==components.keys()
        for ref,(gap,other,pin) in sorted(nearest.items(),key=lambda item:item[1][0])[:10]:
            print('Closest after placement', ref, other, pin or 'body', round(gap,6), 'mm')
    return dict(translation_mm=shift, yaw_deg=max(angles)/2, checked=checked, contacts=hits,
                nearest={ref:dict(other=b, pin=pin, gap_mm=round(gap,6))
                         for ref,(gap,b,pin) in nearest.items()}), swept


def test_placement_screen():
    # Parallel at rest. Near the long end, translation alone clears both
    # neighbors but combined translation and rotation can touch them.
    parts = {'A':('B',0,0,1,10), 'B':('B',.78,4.5,.2,.2), 'C':('F',0,0,1,10)}
    pads = [Pad('TP','1','GND',-.70,-4.5,.10,.20), Pad('A','1','GND',0,0,.5,.5)]
    screen, _ = placement_screen(pads,parts,{},report=False)
    assert screen['checked'] == {'body':1,'pad':3}
    assert [(row['refs'],row['kind']) for row in screen['contacts']] == [
        (['A','B'],'body'), (['A','TP'],'pad')]
    assert all(row['angles_deg'] and row['angles_deg'][0] for row in screen['contacts'])
    parts['B'] = ('B',.90,4.5,.2,.2)
    screen, swept = placement_screen(pads[1:],parts,{},report=False)
    assert not screen['contacts']

    # A fixed rear land and a rotating body can each spoil the bond,
    # even when the nominal support clears both. Ignore the opposite face.
    from shapely.geometry import box
    clear = box(.70,-4.7,.80,-4.5)
    front = Pad('F','1','GND',.75,-4.6,.2,.2,'F')
    assert support_gap(clear, pads+[front], parts, swept)[0] > 0
    assert support_gap(box(.58,-4.7,.80,-4.5), pads, parts, swept) == (0, 'A')
    assert support_gap(box(-.85,-4.7,-.72,-4.5), pads, parts, swept) == (0, 'TP.1')


def support_gap(foot, pads, components, swept):
    from shapely.geometry import box
    choices = [(foot.distance(swept[ref]),ref)
               for ref,part in components.items() if part[0]=='B']
    for p in pads:
        if p.side=='B':
            land = box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2)
            choices.append((foot.distance(land),p.ref+'.'+(p.pin or 'anchor')))
    return min(choices)


def support_room(support, insulation, pads, components, swept):
    """Reserve the entire possible bond footprint, including the rounded corners."""
    from shapely.geometry import MultiPoint, box
    sheet = MultiPoint([v[:2] for v in insulation['vertices']]).convex_hull
    assert support.geom_type == 'MultiPolygon' and len(support.geoms)==5
    shift = .150
    results = []
    for a,b,c,d in sorted(piece.bounds for piece in support.geoms):
        foot = box(a-shift,b-shift,c+shift,d+shift)
        assert sheet.contains(foot), ('overhang at insulation', foot.bounds)
        gap, ref = support_gap(foot,pads,components,swept)
        center = [round((a+c)/2,4), round((b+d)/2,4)]
        assert gap > 0, ('support contact', center, ref)
        results.append(dict(center_mm=center, closest=ref, gap_mm=round(gap,6),
                            edge_mm=round(foot.distance(sheet.boundary),6)))
        print('Bonded support', center, 'after allowance', ref, round(gap,6), 'mm')
    return dict(allowance_mm=shift, feet=results)


def assembly_gaps(pads, components, reservations, parts):
    """Screen pad overhang against other packages and actual support faces.

    Copper spacing alone misses a solder joint under an unrelated body.
    Use bounding rectangles even on round or stepped pads. Include the
    larger CAD envelopes and future bodies where a reservation exists.
    """
    from shapely.geometry import box, MultiPoint
    from shapely.ops import unary_union

    def rect(x,y,w,h):
        return box(x-w/2,y-h/2,x+w/2,y+h/2)

    supports = parts['Bonded supports']
    support = unary_union([MultiPoint([supports['vertices'][i][:2] for i in face]).convex_hull
                           for face in supports['faces']])
    bodies = {ref:(side,rect(x,y,w,h)) for ref,(side,x,y,w,h) in components.items()}
    for ref, spot in reservations.items():
        side = 'F' if spot['side']=='front' else 'B'
        area = rect(*spot['center_mm'], *spot['span_mm'][:2])
        if ref in bodies:
            assert side == bodies[ref][0]
            area = area.union(bodies[ref][1])
        bodies[ref] = (side,area)
    # TI DBV0006A note 3 and DBV0005A note 4. Allow 0.25 mm per molded edge.
    # Add DCK0005A note 6 and DCK0006A note 3. The lead spans
    # themselves receive no additional molding allowance.
    # The extra projection participates in the ordinary pad screen below.
    mold = (1.75+2*.25,3.05+2*.25)
    single = (1.4+2*.25,2.15+2*.25)
    dual = (1.4+2*.15,2.15+2*.15)
    flash = {'U5':mold[::-1], 'U8':mold, 'U15':mold, 'U2':single, 'U13':single[::-1], 'U14':dual[::-1]}
    # A nominal coil outline can hide a collision with the output capacitor.
    assert components['L2'][3:] == tuple(reservations['L2']['span_mm'][:2]) == (1.8,2.2)
    placement, swept = placement_screen(pads, components, flash)
    for ref,size in flash.items():
        side,x,y,w,h = components[ref]
        if ref in ('U13','U14'):
            assert (side,w,h)==('F',2.15,2.4)
        else:
            leads = (2.4,2.15) if ref=='U2' else (3.05,3) if ref=='U5' else (3,3.05)
            assert side=='B' and (w,h)==leads
        bodies[ref] = (side,bodies[ref][1].union(rect(x,y,*size)))
    # Include both solar buffer parts and the close VINT/series-resistor
    # pair. A clean copper check does not bound the assembled body gap.
    for ref in (*flash, 'U17', 'C13', 'C14', 'C45', 'C15', 'R17'):
        side,area = bodies[ref]
        gap, other = min((area.distance(b),key) for key,(face,b) in bodies.items()
                         if key!=ref and face==side)
        assert gap >= .15-1e-6, (ref,other,gap)
        trial = swept[ref]
        stressed, near = min((trial.distance(b),key) for key,b in swept.items()
                             if key!=ref and components[key][0]==side)
        copper, land = min((trial.distance(rect(p.x,p.y,p.w,p.h)),p.ref+'.'+p.pin)
                           for p in pads if p.ref!=ref and p.side==side)
        assert stressed > 0 and copper > 0, (ref,near,stressed,land,copper)
        category = 'SOT' if ref in flash else 'charge circuit'
        print(f'{ref} {category} maximum outline: {other} {gap:.4f} mm, '
              f'placement screen {near} {stressed:.4f} mm, pad {land} {copper:.4f} mm')

    # KEMET T2076 table 2, case A, density C. The courtyard extends
    # beyond both ends of the pads. Screen foreign pads on the same net
    # too, even if the copper rules would allow them to touch.
    side,x,y,w,h = components['C13']
    assert (side,w,h) == ('B',1.8,3.4)
    yard = rect(x,y,2.04,4.06)
    neighbors = [(area,ref) for ref,(face,area) in bodies.items() if face==side and ref!='C13']
    neighbors += [(rect(p.x,p.y,p.w,p.h),p.ref+'.'+p.pin)
                  for p in pads if p.side==side and p.ref!='C13']
    gap,closest = min((yard.distance(area),ref) for area,ref in neighbors)
    assert gap >= .010-1e-6, ('C13 courtyard',closest,gap)
    print(f'C13 density C courtyard to {closest}: {gap:.4f} mm')

    # Guard the placement improvements at the USB shell, converter and
    # charger. These limits detect regressions in this model only.
    for a,b,minimum in [('C13','C3',.090), ('C15','R17',.040),
                        ('R38','R40',.035), ('R38','BZ1',.030),
                        ('J2','R10',.090), ('U6','C19',.040), ('U6','C20',.040),
                        ('L2','C20',.030), ('L2','C14',.010)]:
        assert components[a][0] == components[b][0] == 'B'
        gap = swept[a].distance(swept[b])
        assert gap >= minimum, (a,b,gap,minimum)
        print(f'{a} to {b} at ±50 µm and ±1.5°: {gap:.4f} mm projected gap')

    for ref in components:
        side,area = bodies[ref]
        if side=='B':
            assert area.disjoint(support), ref

    result = {}
    for p in pads:
        area = rect(p.x,p.y,p.w,p.h)
        choices = [(area.distance(b),ref) for ref,(side,b) in bodies.items()
                   if side == p.side and ref != p.ref]
        if p.side=='B':
            choices.append((area.distance(support),'Bonded supports'))
        distance, other = min(choices)
        assert distance >= .12-1e-6, (p.ref,p.pin,other,distance)
        if p.ref == 'D2':
            neighbor = {'K':'U11', 'A':'BZ1'}[p.pin]
            assert area.distance(bodies[neighbor][1]) >= .17-1e-6, (p.pin,neighbor)
        if distance < .20:
            key = p.ref+'.'+p.pin if p.pin else f'{p.ref} anchor {p.y}'
            result[key] = dict(nearest=other, gap_mm=round(distance,5))
    test_placement_screen()
    spacing = assembly_spacing(pads, bodies, components)
    spacing['placement'] = placement
    spacing['lcd_path'] = flex_room(parts, components, swept, pads)
    assert spacing['lcd_path']['clear'], spacing['lcd_path']['projected_overlap_mm2']
    spacing['supports'] = support_room(support, parts['Insulation'], pads, components, swept)
    # Expand the package envelopes at the nominal antenna strip as well
    # as checking copper in antenna.py. U1 contains the antenna itself.
    _, _, (_, _, _, edge) = next(e for e in exclusions() if e[0]=='BLE antenna')
    gap, ref = min((body.bounds[1]-edge, name) for name,body in swept.items() if name!='U1')
    print('Closest placed package to BLE strip', ref, round(gap,6), 'mm')
    assert gap > 0, ('BLE body',ref,gap)
    spacing['antenna'] = dict(closest=ref, gap_mm=round(gap,6))
    assert not spacing['placement']['contacts'], spacing['placement']['contacts']
    return result, spacing


def flex_room(parts, components, swept, pads):
    """Cross-check the LCD cable against every populated rear footprint.

    Include the last insertion stroke on both faces. Reserve the entire
    path even for a part with no qualified installed height. The stiffener
    fits inside J1 by design. See display.md for the assumptions.
    """
    from shapely.geometry import box

    rear = min(z for _,_,z in parts['Board']['vertices'])
    left, bottom, right, top, _ = FLEX_SLOT
    sections = {}
    for name in ('Stiffener','Folded tail'):
        points = [(x,y,z) for x,y,z in parts[name]['vertices'] if z < rear]
        x,y,z = zip(*points)
        # The free end turns through the slot. Reserve the entire path to
        # its lip. The highest point at the flat end sets the flat gap.
        stop = max(x) if name=='Stiffener' else left
        gap = rear-max(c for a,b,c in points if abs(a-min(x)) < 1e-5)
        assert min(x)<stop and bottom<min(y)<max(y)<top and gap>0
        sections[name] = dict(box_mm=[min(x),min(y),stop,max(y)],flat_gap_mm=round(gap,5))
    tip = sections['Stiffener']['box_mm']
    neck = sections['Folded tail']['box_mm']
    assert isclose(tip[2],neck[0],abs_tol=.0001) and min(x)<left<max(x)
    assert neck[1]<tip[1]<tip[3]<neck[3]
    assert sections['Stiffener']['flat_gap_mm']==.350
    assert sections['Folded tail']['flat_gap_mm']==.445
    mouth = max(x for x,y,z in parts['LCD connector']['vertices'])
    assert isclose(mouth, components['J1'][1]+components['J1'][3]/2)
    stroke = round(mouth-tip[0],5)
    assert stroke == 1.30
    # Total possible shadow. Stiffener and free cable occupy their
    # shared region at different times. Use the smaller gap there.
    tip[2] = round(tip[2]+stroke,5)
    assert tip[2] < left
    # Same error budget as the slot sweep in fit.py. Reserve axial
    # registration plus skew and lateral registration plus width error.
    for section in sections.values():
        a,b,c,d = section['box_mm']
        section['box_mm'] = [a-.14,b-.25,c+.14,d+.25]
    assert components['J1'][4] == 7.15

    envelope = dict(swept)
    for p in pads:
        land = box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2)
        if p.ref in components:
            assert p.side == components[p.ref][0]
            envelope[p.ref] = envelope[p.ref].union(land)
        else:
            assert p.side == 'B' and p.ref.startswith('TP')
            envelope[p.ref] = land

    front = {ref for ref,part in components.items() if part[0]=='F'}
    checks = {}
    for name in ('LCD module','Folded tail','Mic gasket'):
        x,y = zip(*[(x,y) for x,y,z in parts[name]['vertices'] if z>=0])
        # The glass and start of the front flat both move toward nine.
        a = min(x)-(0 if name=='Mic gasket' else stroke)
        area = box(a,min(y),max(x),max(y))
        gap, ref = min((area.distance(envelope[r]),r) for r in sorted(front))
        assert gap > 0, ('front assembly', name, ref)
        checks[name] = dict(closest=ref, gap_mm=round(gap,6))
    print('Front assembly sweep', checks)

    def overlaps(regions, skip):
        result = {}
        for ref,body in sorted(regions.items()):
            if ref in skip:
                continue
            for name,zone in sections.items():
                area = body.intersection(box(*zone['box_mm'])).area
                if area>1e-9:
                    result.setdefault(ref,{})[name] = round(area,6)
        return result

    # A land beyond the seated stiffener can still touch during insertion.
    probe = box(neck[0]+.1,-.4,neck[0]+.5,.4)
    assert overlaps({'test':probe},set()) == {'test':{'Stiffener':.32,'Folded tail':.32}}
    assert not overlaps({'front':probe,'clear':box(left,top,right,top+1)}, {'front'})
    refs = overlaps(envelope,front|{'J1'})
    for zone in sections.values():
        area = box(*zone['box_mm'])
        gap, ref = min((area.distance(envelope[r]),r) for r in sorted(envelope)
                       if r not in front and r!='J1')
        zone.update(closest=ref, gap_mm=round(gap,6))
        assert refs or gap>1e-6, ('rear flex contact',ref)
    print('Rear LCD path', sections, 'placement holds', sorted(refs))
    return dict(sections=sections, projected_overlap_mm2=refs, clear=not refs,
                insertion_mm=stroke, front=checks)


def supply_copper(text, sto_ma):
    """Series sum for routed conductors only. No planes, pads or contacts."""
    from math import dist
    from bom import fields, pair, read_board

    board = read_board(text)
    segments, holes = defaultdict(list), Counter()
    for segment in fields(board,'segment'):
        name, = fields(segment,'net')[0]
        width = float(fields(segment,'width')[0][0])
        length = dist(pair(segment,'start'),pair(segment,'end'))
        assert width > 0 and length > 0
        segments[name].append((length,width))
    for hole in fields(board,'via'):
        name, = fields(hole,'net')[0]
        assert float(fields(hole,'drill')[0][0]) == .25
        holes[name] += 1

    # Sensitivity to the stack and routing. Apply the full test current to
    # each branch in series with every via, even for stubs and parallel paths.
    # Assume 1.25 mΩ/square and 2 mΩ per via. See the power study.
    result = {}
    assert sto_ma >= 160
    for name,ma in [('STO',sto_ma), ('VBUS',70), ('VSAFE',70), ('VLIM',70), ('VIN5',70)]:
        assert segments[name], name
        length = sum(d for d,w in segments[name])
        squares = sum(d/w for d,w in segments[name])
        resistance = 1.25*squares+2*holes[name]
        result[name] = dict(length_mm=round(length,3), squares=round(squares,2),
                            vias=holes[name], modeled_series_mOhm=round(resistance,2),
                            test_mA=ma, modeled_drop_mV=round(ma*resistance/1000,2))
    return result


def render(scene, design):
    assert scene['id'] == 'D2'
    parts = {obj['name']: obj for obj in scene['parts']}
    board = parts['Board']
    depths = {z for x,y,z in board['vertices']}
    assert depths == {0, -.8}
    outer, slot, bore = sorted(rims(board,0), key=lambda p: bounds(p)[2]-bounds(p)[0], reverse=True)
    body, cutout = profile(outer), profile(slot)
    assert body == (-21.95,-14.7,23.95,16.7,.8)
    assert cutout == FLEX_SLOT
    a,b,c,d = bounds(bore)
    center = (round((a+c)/2,3),round((b+d)/2,3))
    assert center == (11.15,7.15)
    assert all(isclose(hypot(x-center[0],y-center[1]),.30,abs_tol=.00002) for x,y in bore)

    layers = ''.join(f'({index} "{name}" {"signal" if name in COPPER else "user"})'
                     for index,name in LAYERS.items())
    lines = ['(kicad_pcb (version 20260206)(generator "w1d")',
             f'(general (thickness {-min(depths)}))(paper "A4")(layers {layers})',
             '(setup (pad_to_mask_clearance 0))',
             *outline('body', body), *outline('flex', cutout),
             feature('H1',center,'Mic NPTH',
                     '"" np_thru_hole circle (at 0 0)(size 0.6 0.6)(drill 0.6)(layers "*.Cu" "*.Mask")',False)]

    left, bottom, right, top, _ = body
    _,edge,_,base = bounds(v[:2] for v in parts['BLE antenna zone']['vertices'])
    assert edge == bottom and isclose(base-bottom,3.8)
    assert (left,bottom,right,base) == (-21.95,-14.7,23.95,-10.9)
    lines.extend(markings(scene, design))
    layout, pads, components = lands(design, xy)
    lines.extend(keepout(*area) for area in exclusions())
    lines.extend(layout)
    for ref,(x,y,w,h) in LANDS.items():
        spot = design['cad_reservations'][ref]
        assert spot['side'] == 'rear' and spot['center_mm'][0] == x
        assert abs(spot['center_mm'][1]-y) <= .051 and top-y-h/2 >= .4
    # Match the panel lands against the independent 3D solder allowances.
    pv = {p.pin:p for p in pads if p.ref == 'PV1'}
    assert set(pv) == {'POS','NEG'} and pv['POS'].net == 'PV' and pv['NEG'].net == 'GND'
    toes = sorted(map(bounds, rims(parts['Solar end lands'],0)), key=lambda toe: toe[1])
    for p,(x1,y1,x2,y2) in zip([pv['NEG'],pv['POS']], toes, strict=True):
        assert p.side == 'F'
        assert [round(v,5) for v in ((x1+x2)/2,(y1+y2)/2,x2-x1,y2-y1)] == [p.x,p.y,p.w,p.h]
        assert min(y1-base, top-y2) >= .60-1e-6
    for layer,net in [('In1.Cu','GND'), ('In3.Cu','V3'), ('In4.Cu','GND')]:
        margin = [(left,top),(left,base+.2),(right,base+.2),(right,top),
                  (-14.85,top),(-14.85,10.4),(-19.55,10.4),(-19.55,top)]
        points = ''.join(f'(xy {xy(x,y)})' for x,y in margin)
        lines.append(f'(zone (net "{net}")(layer "{layer}")(uuid "{uid("board/"+layer)}")'
                     '(hatch edge 0.5)(connect_pads yes (clearance .15))(min_thickness .15)'
                     '(fill yes (thermal_gap .3)(thermal_bridge_width .3))'
                     f'(polygon (pts {points})))')

    contacts = sorted((profile(ring) for ring in rims(parts['SWD and GPIO'],-.8)),
                      key=lambda item: (item[1],item[0]))
    assert len(contacts) == 14
    nets = {}
    for i, (x1,y1,x2,y2,r) in enumerate(contacts,1):
        ref = f'TP{i}'
        spot = design['cad_reservations'][ref]
        x,y = spot['center_mm']
        w,h,_ = spot['span_mm']
        assert spot['side'] == 'rear'
        assert [round(v,5) for v in ((x1+x2)/2,(y1+y2)/2,x2-x1,y2-y1,r)] == [x,y,w,h,.22]
        net = design['parts'][ref]['nets']['1']
        assert ref+'.1' in design['nets'][net]
        pads.append(Pad(ref,'1',net,x,y,w,h))
        nets[ref] = net, (round(100+x, 5), round(100-y, 5))
        pad = (f'"1" smd roundrect (at 0 0)(size {w} {h})(layers "B.Cu" "B.Mask")'
               f'(roundrect_rratio {r/min(w,h):.9f})(net "{net}")')
        lines.append(feature(ref,(x,y),net,pad,True))

    for ref,(side,x,y,w,h) in components.items():
        for other,spot in design['cad_reservations'].items():
            if other == ref or spot['side'] != ('rear' if side=='B' else 'front'):
                continue
            a,b = spot['center_mm']
            u,v,_ = spot['span_mm']
            assert abs(a-x)>=(u+w)/2 or abs(b-y)>=(v+h)/2, (ref,other)
        for other,(face,a,b,u,v) in components.items():
            if ref != other and side==face:
                gap = max(abs(a-x)-(u+w)/2, abs(b-y)-(v+h)/2)
                assert gap >= .15 - 1e-9, (ref,other,gap)
        for a,b in TARGETS[side]:
            assert hypot(max(0,abs(x-a)-w/2),max(0,abs(y-b)-h/2))>1, ref
    assert components['J1'][1:3] == (-.145,0)
    assert components['U1'][1:3] == (-9.95,-6.95)
    assert components['U11'][1:3] == (8.92,14.85)
    for pad in pads:
        for a,b in TARGETS[pad.side]:
            assert hypot(max(0,abs(a-pad.x)-pad.w/2),max(0,abs(b-pad.y)-pad.h/2))>1
        assert pad.y-pad.h/2 >= base-1e-6
    gaps, spacing = assembly_gaps(pads, components, design['cad_reservations'], parts)
    mic_clearance = check_pair(components, pads)
    routes, optical = connect(pads,components,xy)
    routes.extend(vias(components,xy))
    lines.extend(routes)
    placed = sorted(set(components)|set(nets))
    assert set(placed) == design['parts'].keys(), 'Every reference needs a footprint'
    modeled = json.loads((OUT/'checks.json').read_text())['modeled']
    tracks = supply_copper('(kicad_pcb'+''.join(routes)+')', modeled['sto_trace_test_mA'])
    print('Routed VBUS', tracks['VBUS'])
    # Regression limits for the linear copper sensitivity model only.
    assert tracks['STO']['modeled_drop_mV'] < 40
    assert sum(t['modeled_drop_mV'] for n,t in tracks.items() if n!='STO') < 25
    report = dict(supply_tracks=tracks, assembly_spacing=spacing, placed=placed, microphone_bypass=mic_clearance,
                  connected_pads=sum(map(len,design['nets'].values())),
                  assembly_gaps_under_0_2_mm=gaps, optical_lands=optical, outline=dict(body=body, slot=cutout),
                  status='Unqualified engineering layout. Refill zones before checking. No fabrication.',
                  land_nets={ref:design['parts'][ref]['nets'] for ref in placed},
                  segments=sum(line.startswith('(segment ') for line in routes),
                  vias=sum(line.startswith('(via ') for line in routes))
    print(len(report['placed']), 'placed,', report['connected_pads'], 'connected pads,',
          report['segments'], 'segments,', report['vias'], 'vias.')
    (OUT/'layout.json').write_text(json.dumps(report,indent=2)+'\n')
    for label,y in [('D2   /   ENGINEERING LAYOUT',19),
                    ('UNQUALIFIED   /   NOT FOR FABRICATION',-18)]:
        lines.append(f'(gr_text "{label}" (at {xy(0,y)})(layer "Dwgs.User")'
                     f'(effects (font (size 1 1)(thickness 0.15)))(uuid "{uid(label)}"))')
    return '\n'.join(lines+[')\n']), nets


def verify(nets):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        copy = directory / DEST.name
        copy.write_bytes(DEST.read_bytes())
        copyfile(OUT/'fp-lib-table', directory/'fp-lib-table')
        rules = DEST.with_suffix('.kicad_dru')
        copyfile(rules, directory/rules.name)
        copytree(OUT/'W1D.pretty', directory/'W1D.pretty')
        project = DEST.with_suffix('.kicad_pro')
        (directory/project.name).write_bytes(project.read_bytes())

        def cli(*args):
            run(['kicad-cli', 'pcb', *args, copy.name], check=True, cwd=directory)

        cli('export', 'stats', '--format', 'json', '--units', 'mm',
            '--subtract-holes-from-board', '-o', 'stats.json')
        stats = json.loads((directory/'stats.json').read_text())
        board = stats['board']
        assert board['has_outline']
        assert [float(board[k].split()[0]) for k in ('width','height','board_thickness')] == [45.9,31.4,.8]
        area = 45.9*31.4 - 2.12*10.96 - (4-pi)*(.80**2-.55**2) - pi*.3**2
        layout = json.loads((OUT/'layout.json').read_text())
        assert stats['vias']['through'] == layout['vias']
        area -= layout['vias']*pi*.125**2
        assert isclose(float(board['area'].split()[0]),area,abs_tol=.05)
        assert stats['pads']['npth'] == 1 and any(stats['vias'].values())
        hole, = [h for h in stats['drill_holes'] if not h['plated']]
        assert float(hole['x_size'].split()[0]) == .60

        cli('drc', '--format', 'json', '--refill-zones', '--save-board', '-o', 'report.json')
        report = json.loads((directory/'report.json').read_text())
        warnings = Counter(v['type'] for v in report['violations'])
        for failure in (report['violations'] + report['unconnected_items'])[:50]:
            print(failure['description'], failure['items'])
        assert not warnings, warnings
        missing = Counter(re.search(r'\[([^]]+)\]',v['items'][0]['description'])[1]
                          for v in report['unconnected_items'])
        print('Open connections after refill',dict(missing),'warnings',dict(warnings))
        assert not missing, missing

        saved = ' '.join(copy.read_text().split())
        assert saved.count('(gr_arc ') == saved.count('(gr_line ') == 8
        assert '(segment ' in saved and '(via ' in saved
        assert '(at 111.15 92.85)' in saved and '(drill 0.6)' in saved
        check_exclusions(saved)
        assert saved.count('(segment ') == layout['segments']
        assert saved.count('(via ') == layout['vias']
        check_planes(saved)
        check_compass_loop(saved)
        # Inspect the actual plots independently of the keepout declarations.
        # The temporary IPC export never enters a release or the source tree.
        cli('export', 'ipc2581', '--version', 'C', '--units', 'mm', '-o', 'copper.xml')
        antenna.verify(directory/'copper.xml', COPPER, layout)

        # Compare the schematic to geometry that has been through the
        # plotters. Keep these engineering trials out of release artifacts.
        layers = (*COPPER, 'F.Mask', 'B.Mask', 'F.Paste', 'B.Paste')
        cli('export', 'gerbers', '--no-protel-ext', '--no-x2', '--no-netlist',
            '--disable-aperture-macros', '--layers', ','.join(layers), '-o', 'plots')
        cli('export', 'drill', '-o', 'plots/')
        cli('export', 'ipcd356', '-o', 'plots/pads.d356')
        layout['copper_dc'] = connectivity.verify(directory/'plots', OUT/'nets.xml', COPPER)

        landing = {}
        for fp in saved.split('(footprint "')[1:]:
            ref = re.search(r'\(property "Reference" "([^"]+)"',fp)[1]
            if ref not in layout['land_nets']:
                continue
            assert f'(path "/{uid(ref)}")' in fp
            landing[ref] = {}
            for pin in fp.split('(pad "')[1:]:
                key = pin.split('"')[0]
                if key:
                    name = re.search(r'\(net "([^"]+)"',pin.split('(uuid ')[0])
                    landing[ref][key] = name[1] if name else '-'
        assert landing == layout['land_nets']
        connected = sum(net!='-' for pins in landing.values() for net in pins.values())
        assert connected == layout['connected_pads']
        print('Verified',sum(map(len,landing.values())), 'numbered pads including',
              connected, 'connected schematic terminals.')
        actual = {}
        for feature in saved.split('(footprint "W1D:Contact"')[1:]:
            ref = re.search(r'\(property "Reference" "(TP\d+)"',feature)[1]
            point = tuple(map(float, re.search(r'\(at ([\d.]+) ([\d.]+)\)',feature).groups()))
            assert f'(path "/{uid(ref)}")' in feature
            assert '(layers "B.Cu" "B.Mask")' in feature
            actual[ref] = re.search(r'\(net "([^"]+)"\)',feature)[1], point
        assert actual == nets
        (OUT/'layout.json').write_text(json.dumps(layout, indent=2)+'\n')


def main():
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kicad',action='store_true',help='Verify the engineering layout with KiCad 10')
    args = parser.parse_args()
    text,nets = render(json.loads((OUT.parent/'scene.json').read_text()),
                       json.loads((OUT/'design.json').read_text()))
    DEST.write_text(text)
    # Use a separate different-net pad limit. The trace clearance is .125.
    DEST.with_suffix('.kicad_dru').write_text("""(version 1)
(rule "SMD gap screen"
 (constraint clearance (min 0.15mm))
 (condition "A.Type == 'Pad' && B.Type == 'Pad'"))
(rule "TVS mask to unrelated track"
 (constraint clearance (min 0.16mm))
 (condition "A.Type == 'Pad' && A.Reference == 'TVS*' && B.Type == 'Track'"))
(rule "FET mask to unrelated track"
 (constraint clearance (min 0.14mm))
 (condition "A.Type == 'Pad' && A.Reference == 'Q*' && B.Type == 'Track'"))
(rule "Fiducial mask to unrelated track"
 (constraint clearance (min 0.59mm))
 (condition "A.Type == 'Pad' && A.Reference == 'FID*' && B.Type == 'Track'"))
""")
    write_library(text)
    if args.kicad:
        verify(nets)
    print('D2 routed engineering preview. Not for fabrication.')


if __name__ == '__main__':
    main()
