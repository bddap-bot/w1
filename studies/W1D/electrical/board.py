"""Transfer the D2 mechanical constraints to an incomplete KiCad 10 board."""
import argparse
from collections import Counter, defaultdict
import json
from math import hypot, isclose, pi, sqrt
import re
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from schematic import OUT, uid

DEST = OUT / 'W1D.kicad_pcb'
COPPER = ('F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu')
LAYERS = {0:'F.Cu', 4:'In1.Cu', 6:'In2.Cu', 2:'B.Cu', 1:'F.Mask', 3:'B.Mask',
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


def render(scene, design):
    assert scene['id'] == 'D2'
    parts = {obj['name']: obj for obj in scene['parts']}
    board = parts['Board']
    depths = {z for x,y,z in board['vertices']}
    assert depths == {0, -.8}
    outer, slot, bore = sorted(rims(board,0), key=lambda p: bounds(p)[2]-bounds(p)[0], reverse=True)
    body, cutout = profile(outer), profile(slot)
    assert body == (-21.95,-14.7,21.95,14.7,1.7)
    assert cutout == (9.85,-5.46,11.63,5.46,.45)
    a,b,c,d = bounds(bore)
    center = (round((a+c)/2,3),round((b+d)/2,3))
    assert center == (11.15,-7.15)
    assert all(isclose(hypot(x-center[0],y-center[1]),.30,abs_tol=.00002) for x,y in bore)

    layers = ''.join(f'({index} "{name}" {"signal" if name in COPPER else "user"})'
                     for index,name in LAYERS.items())
    lines = ['(kicad_pcb (version 20260206)(generator "w1d")',
             f'(general (thickness {-min(depths)}))(paper "A4")(layers {layers})',
             '(setup (pad_to_mask_clearance 0))',
             *outline('body', body), *outline('flex', cutout),
             feature('H1',center,'Mic NPTH',
                     '"" np_thru_hole circle (at 0 0)(size 0.6 0.6)(drill 0.6)(layers "*.Cu" "*.Mask")',False)]

    left, _, right, top, _ = body
    _,base,_,end = bounds(v[:2] for v in parts['BLE antenna zone']['vertices'])
    assert end == top and isclose(top-base,3.8)
    strip = [(left,base),(right,base),(right,top),(left,top)]
    points = ''.join(f'(xy {xy(x,y)})' for x,y in strip)
    copper = ' '.join(f'"{name}"' for name in COPPER)
    lines.append(f'(zone (layers {copper})(uuid "{uid("board/rf")}")(name "BLE antenna")'
                 '(hatch edge 0.5)(connect_pads (clearance 0))(min_thickness 0.2)'
                 '(keepout (tracks not_allowed)(vias not_allowed)(pads not_allowed)'
                 '(copperpour not_allowed)(footprints allowed))'
                 f'(polygon (pts {points})))')

    contacts = sorted((profile(ring) for ring in rims(parts['SWD and GPIO'],-.8)),
                      key=lambda item: (-item[3],item[0]))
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
        nets[ref] = net, (round(100+x, 5), round(100-y, 5))
        pad = (f'"1" smd roundrect (at 0 0)(size {w} {h})(layers "B.Cu" "B.Mask")'
               f'(roundrect_rratio {r/min(w,h):.9f})(net "{net}")')
        lines.append(feature(ref,(x,y),net,pad,True))

    for label,y in [('D2   /   MECHANICAL TEMPLATE ONLY',18),
                    ('NO ROUTING   /   NOT FOR FABRICATION',-18)]:
        lines.append(f'(gr_text "{label}" (at {xy(0,y)})(layer "Dwgs.User")'
                     f'(effects (font (size 1 1)(thickness 0.15)))(uuid "{uid(label)}"))')
    return '\n'.join(lines+[')\n']), nets


def verify(nets):
    with TemporaryDirectory() as tmp:
        directory = Path(tmp)
        copy = directory / DEST.name
        copy.write_bytes(DEST.read_bytes())

        def cli(*args):
            run(['kicad-cli', 'pcb', *args, copy.name], check=True, cwd=directory)

        cli('export', 'stats', '--format', 'json', '--units', 'mm',
            '--subtract-holes-from-board', '-o', 'stats.json')
        stats = json.loads((directory/'stats.json').read_text())
        board = stats['board']
        assert board['has_outline']
        assert [float(board[k].split()[0]) for k in ('width','height','board_thickness')] == [43.9,29.4,.8]
        area = 43.9*29.4 - 1.78*10.92 - (4-pi)*(1.7**2-.45**2) - pi*.3**2
        assert isclose(float(board['area'].split()[0]),area,abs_tol=.05)
        assert stats['components']['smd']['back'] == stats['pads']['smd'] == 14
        assert stats['pads']['npth'] == 1 and not any(stats['vias'].values())
        hole, = stats['drill_holes']
        assert not hole['plated'] and float(hole['x_size'].split()[0]) == .60

        cli('drc', '--format', 'json', '--refill-zones', '--save-board', '-o', 'report.json')
        report = json.loads((directory/'report.json').read_text())
        warnings = Counter(v['type'] for v in report['violations'])
        assert set(warnings) <= {'lib_footprint_issues'}, warnings
        assert len(report['unconnected_items']) == 2
        print('Incomplete template. Two open ground connections and', dict(warnings))

        saved = ' '.join(copy.read_text().split())
        assert saved.count('(gr_arc ') == saved.count('(gr_line ') == 8
        assert '(segment ' not in saved and '(via ' not in saved
        assert '(at 111.15 107.15)' in saved and '(drill 0.6)' in saved
        zone = saved.split('(zone ')[1]
        assert set(re.search(r'\(layers ([^)]+)\)',zone)[1].replace('"','').split()) == set(COPPER)
        assert all(f'({item} not_allowed)' in zone for item in ('tracks','vias','pads','copperpour'))
        actual = {}
        for feature in saved.split('(footprint "W1D:Contact"')[1:]:
            ref = re.search(r'\(property "Reference" "(TP\d+)"',feature)[1]
            point = tuple(map(float, re.search(r'\(at ([\d.]+) ([\d.]+)\)',feature).groups()))
            assert f'(path "/{uid(ref)}")' in feature
            assert '(layers "B.Cu" "B.Mask")' in feature
            actual[ref] = re.search(r'\(net "([^"]+)"\)',feature)[1], point
        assert actual == nets


def main():
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kicad',action='store_true',help='Verify the template with KiCad 10')
    args = parser.parse_args()
    text,nets = render(json.loads((OUT.parent/'scene.json').read_text()),
                       json.loads((OUT/'design.json').read_text()))
    DEST.write_text(text)
    if args.kicad:
        verify(nets)
    print('D2 mechanical template, 14 rear contacts. Incomplete and unrouted.')


if __name__ == '__main__':
    main()
