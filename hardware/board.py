"""Generate the KiCad board from the circuit, placement and routes.

Board coordinates are millimetres in the front view: x to the right, y up,
origin at the lower left corner. Rear parts are mirrored about their own X
axis and then turned counterclockwise as seen from the front.
"""
import csv
import json
from math import cos, hypot, pi, radians, sin
from uuid import NAMESPACE_URL, uuid5

from circuit import HERE, PADS, PARTS, nets
from sexp import dump, find, one, parse, text

WIDTH, HEIGHT, THICKNESS, CORNER = 39.6, 34.0, 0.8, 1.0
# The display's tail folds through this slot to its connector on the rear.
TAIL_SLOT, SLOT_CORNER = (30.2, 15.2, 32.4, 25.4), .5
ANTENNA = 4.70  # u-blox BMD-340 fig. 16 clears 4.40 board wide; 0.3 more for module and placement tolerance
# U4 reads the pack through a soft pad between them. Without copper planes around it,
# the board tells it little. The pad covers this area of the rear.
SENSOR, SENSOR_COPPER = (22.4, 24.3, 27.6, 26.3), .3  # most of it that tracks may cover
ORIGIN = 100.0, 100.0 + HEIGHT
LAYERS = ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu']
RULES = dict(clearance=.125, track=.15, edge=.30, drill=.20, via=.45, annular=.10,
             hole_copper=.20, hole_hole=.20, part_hole=.45, mask=0, silk=.15)
POWER = {'VBUS', 'SYS', 'BAT', 'LDO_IN'}
POWER_TRACK = .25
POUR_MIN = .20
POURS = {'F.Cu': 'GND', 'In1.Cu': 'GND', 'In2.Cu': 'V3', 'B.Cu': 'GND'}
PAD_Y, PAD_SIZE = 29.9, 1.2
CATHODE_BAR, MARK_REACH, MARK_GAP = .60, 3.0, .30
BODY = ('fp_line', 'fp_rect', 'fp_poly')
PAD_X = {label: 1.9 + 2.5*i for i, label in enumerate(PADS)}
PAD_MARKS = dict(zip(PADS, 'GVRES1B2U34'))

WORDS = [('+', 10.5, 6.15, 'B'), ('-', 15.5, 6.15, 'B'), ('github.com/bddap-bot/w1', 14.3, 20.0, 'F')]

# The frame is square and the board sits in its middle. Tabs sit where no part
# is near the edge, or behind D9 and D10, which lie along the bend and are neither
# ceramic nor sensors; each names its edge in perimeter() and its middle.
FRAME, SLOT, TAB = 72.0, 2.0, 5.0
FRAME_X, FRAME_Y = (WIDTH-FRAME)/2, (HEIGHT-FRAME)/2
TABS = [(0, (9.0, 0)), (0, (20.2, 0)), (4, (19.5, HEIGHT)), (4, (9.3, HEIGHT)), (6, (0, 23.5))]
BITE, BITE_PITCH, BITE_INSET = .60, .85, .10


def uid(key):
    return f'"{uuid5(NAMESPACE_URL, "github.com/bddap-bot/w1/" + key)}"'


def q(value):
    return f'"{value}"'


def num(value):
    return f'{round(value, 6):g}' if abs(value) < 1e5 else str(value)


def xy(x, y):
    return [num(ORIGIN[0]+x), num(ORIGIN[1]-y)]


def placement():
    with (HERE/'placement.csv').open() as f:
        rows = list(csv.DictReader(f))
    assert sorted(r['ref'] for r in rows) == sorted(PARTS), 'placement.csv must place every part once'
    return {r['ref']: (r['side'], float(r['x']), float(r['y']), int(r['rotation'])) for r in rows}


def turn(x, y, angle):
    a = radians(angle)
    return x*cos(a)-y*sin(a), x*sin(a)+y*cos(a)


def gap(a, b):
    """Distance between two outlines, 0 if they touch. Two points are a line, one is a point."""
    def inside(p, q):
        odd = False
        for (x1, y1), (x2, y2) in zip(q, q[-1:]+q[:-1]):
            if (y1 > p[1]) != (y2 > p[1]) and p[0] < (x2-x1)*(p[1]-y1)/(y2-y1)+x1:
                odd = not odd
        return odd

    def point(p, q):
        best = 1e9
        for (x1, y1), (x2, y2) in zip(q, q[-1:]+q[:-1]):
            dx, dy = x2-x1, y2-y1
            d = dx*dx+dy*dy
            t = max(0, min(1, ((p[0]-x1)*dx+(p[1]-y1)*dy)/d)) if d else 0
            best = min(best, hypot(p[0]-x1-t*dx, p[1]-y1-t*dy))
        return best

    def turns(p, q, r):
        return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])

    def cross(p, q, r, s):
        return turns(p, q, r)*turns(p, q, s) < 0 and turns(r, s, p)*turns(r, s, q) < 0
    if inside(a[0], b) or inside(b[0], a) or any(
            cross(p, q, r, s) for p, q in zip(a, a[-1:]+a[:-1]) for r, s in zip(b, b[-1:]+b[:-1])):
        return 0
    return min(min(point(p, b) for p in a), min(point(p, a) for p in b))


def place(where, x, y):
    """Front view position of a library point. KiCad's library Y points down."""
    side, cx, cy, angle = where
    dx, dy = turn(x, y if side == 'B' else -y, angle)
    return cx+dx, cy+dy


def library(name):
    return parse((HERE/'W1.pretty'/f'{name}.kicad_mod').read_text())


def pad_outlines():
    """Yield name, net, side or None for a bare hole, centre and polygon of every pad on the board."""
    where = placement()
    steps = [i*pi/12 for i in range(7)]
    for ref, part in PARTS.items():
        for pad in find(library(part.item.footprint), 'pad'):
            if not any('.Cu' in layer for layer in one(pad, 'layers')[1:]):
                continue  # a stencil opening
            at = [float(v) for v in one(pad, 'at')[1:]]
            w, h = [float(v)/2 for v in one(pad, 'size')[1:]]
            shape = pad[3]
            if shape == 'custom':
                drawn, = find(one(pad, 'primitives'), 'gr_poly')
                points = [(float(x), float(y)) for _, x, y in one(drawn, 'pts')[1:]]
            else:
                r = {'rect': 0, 'circle': min(w, h)}.get(shape)
                if r is None:
                    r = 2*min(w, h)*float(one(pad, 'roundrect_rratio')[1])
                corners = [(w-r, h-r, 0), (r-w, h-r, pi/2), (r-w, r-h, pi), (w-r, r-h, 3*pi/2)]
                points = [(x+r*cos(a+s), y+r*sin(a+s)) for x, y, a in corners for s in (steps if r else [0])]
            points = [turn(x, y, -at[2] if len(at) > 2 else 0) for x, y in points]
            number = text(pad[1])
            yield (f'{ref}.{number or "x"}', part.nets[number] if number else '-',
                   None if pad[2] == 'np_thru_hole' else where[ref][0], place(where[ref], at[0], at[1]),
                   [place(where[ref], at[0]+x, at[1]+y) for x, y in points])
    for name, net in PADS.items():
        x, y = PAD_X[name], PAD_Y
        yield (f'TP_{name}.1', net, 'B', (x, y),
               [(x+PAD_SIZE/2*cos(i*pi/24), y+PAD_SIZE/2*sin(i*pi/24)) for i in range(48)])
    x0, y0, x1, y1 = TAIL_SLOT
    yield 'slot.x', '-', None, ((x0+x1)/2, (y0+y1)/2), [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for i, (x, y) in enumerate(tab_holes()):
        yield f'tab{i}.x', '-', None, (x, y), [(x+BITE/2*cos(k*pi/12), y+BITE/2*sin(k*pi/12)) for k in range(24)]


def flip(node):
    """Mirror library geometry about the local X axis and swap its layers."""
    if not isinstance(node, list):
        return node.replace('"F.', '"B.') if node.startswith('"F.') else node
    if node and node[0] in ('start', 'end', 'mid', 'center', 'xy', 'at', 'offset') and len(node) > 2:
        return [node[0], node[1], num(-float(node[2]))] + [num(-float(v)) for v in node[3:]]
    return [flip(n) for n in node]


def footprint(ref, part, where):
    side, x, y, angle = where
    body = library(part.item.footprint)
    out = ['footprint', q('W1:'+part.item.footprint), ['layer', q(side+'.Cu')], ['uuid', uid(ref)],
           ['at', *xy(x, y), str(angle)]]
    fab = side+'.Fab'
    for name, value in [('Reference', ref), ('Value', part.item.value), ('Manufacturer', part.item.maker),
                        ('MPN', part.item.mpn), ('LCSC', part.item.lcsc)]:
        effects = ['effects', ['font', ['size', '.5', '.5'], ['thickness', '.08']]]
        if side == 'B':
            effects.append(['justify', 'mirror'])
        out.append(['property', q(name), q(value), ['at', '0', '0', str(angle)], ['layer', q(fab)],
                    *([['hide', 'yes']] if name != 'Reference' else []), ['uuid', uid(ref+name)], effects])
    out += [['path', q('/'+text(uid('symbol/'+ref)))], ['attr', 'smd']]
    for index, node in enumerate(n for n in body[2:] if isinstance(n, list)):
        if node[0] != 'pad' and not node[0].startswith('fp_'):
            continue
        if side == 'B':
            node = flip(node)
        else:
            node = list(node)
        if node[0] == 'pad':
            at = one(node, 'at')
            own = float(at[3]) if len(at) > 3 else 0
            node[node.index(at)] = ['at', at[1], at[2], num((own+angle) % 360)]
            number = text(node[1])
            if number:
                net = part.nets[number]
                if net == '-':
                    net = f'unconnected-({ref}-{part.pins[number]}-Pad{number})'
                node.append(['net', q(net)])
                node += [['pinfunction', q(part.pins[number])], ['pintype', q('passive')]]
        out.append(node+[['uuid', uid(f'{ref}/{index}')]])
    return out


def test_pad(label, net):
    x = PAD_X[label]
    return ['footprint', q('W1:Pad'), ['layer', q('B.Cu')], ['uuid', uid('TP_'+label)], ['at', *xy(x, PAD_Y)],
            ['property', q('Reference'), q('TP_'+label), ['at', '0', '0'], ['layer', q('B.Fab')], ['hide', 'yes'],
             ['uuid', uid('ref/TP_'+label)], ['effects', ['font', ['size', '.5', '.5']], ['justify', 'mirror']]],
            ['property', q('Value'), q(net), ['at', '0', '0'], ['layer', q('B.Fab')], ['hide', 'yes'],
             ['uuid', uid('val/TP_'+label)], ['effects', ['font', ['size', '.5', '.5']], ['justify', 'mirror']]],
            ['path', q('/'+text(uid('symbol/TP_'+label)))],
            ['attr', 'smd', 'exclude_from_pos_files', 'exclude_from_bom'],
            ['pad', q('1'), 'smd', 'circle', ['at', '0', '0'], ['size', str(PAD_SIZE), str(PAD_SIZE)],
             ['layers', q('B.Cu'), q('B.Mask')], ['net', q(net)], ['uuid', uid('pad/TP_'+label)]]]


def label(words, x, y, side, size=1.2, angle=0, stroke=.2):
    effects = ['effects', ['font', ['size', str(size), str(size)], ['thickness', str(stroke)]]]
    if side == 'B':
        effects.append(['justify', 'mirror'])
    return ['gr_text', q(words), ['at', *xy(x, y), str(angle)], ['layer', q(side+'.SilkS')],
            ['uuid', uid(f'text/{words}/{x}/{y}')], effects]


def mark(x, y, side, key, tilt, size):
    """A dot for pin 1, or a bar along the cathode."""
    reach = CATHODE_BAR/2 if tilt else 0
    dx, dy = (reach, 0) if tilt == 'x' else (0, reach)
    return ['gr_line', ['start', *xy(x-dx, y-dy)], ['end', *xy(x+dx, y+dy)],
            ['stroke', ['width', str(size)], ['type', 'solid']], ['layer', q(side+'.SilkS')],
            ['uuid', uid('mark/'+key)]]


def extents(where):
    """Each part's side and corners: its lands and its body, whichever reaches further."""
    points = {ref: [] for ref in PARTS}
    for name, _, side, _, outline in pad_outlines():
        if side and name.split('.')[0] in PARTS:
            points[name.split('.')[0]] += outline
    for ref, part in PARTS.items():
        for node in library(part.item.footprint)[2:]:
            if isinstance(node, list) and node[0] in BODY and text(one(node, 'layer')[1]) == 'F.Fab':
                drawn = [one(node, end)[1:3] for end in ('start', 'end') if one(node, end)]
                drawn += [p[1:3] for p in (one(node, 'pts') or [0])[1:]]
                points[ref] += [place(where[ref], float(x), float(y)) for x, y in drawn]
    return {ref: (where[ref][0], *map(min, zip(*p)), *map(max, zip(*p))) for ref, p in points.items()}


def marked(part):
    """The pin to mark, or None where the lands fit only one way round or either way is right."""
    cathode = [number for number, name in part.pins.items() if name == 'K']
    if cathode:
        return cathode[0]
    return '1' if '1' in part.pins and 'MP' not in part.pins and not set(part.pins.values()) <= {'1', '2'} else None


def mark_spots(where, vias):
    """Yield centre, side, part, direction and width of each first-pin mark.

    The assembler follows these over the placement file, so each sits nearer its own pin than any other.
    """
    def apart(a, b):
        return hypot(max(0, a[0]-b[2], b[0]-a[2]), max(0, a[1]-b[3], b[1]-a[3]))

    lands = {'F': {}, 'B': {}}
    for name, _, side, _, outline in pad_outlines():
        if side:
            lands[side].setdefault(name, (*map(min, zip(*outline)), *map(max, zip(*outline))))
    vias = [via*2 for via in vias]
    bodies = extents(where)
    steps = [i*.05 for i in range(-60, 61)]
    offsets = sorted(((x, y) for x in steps for y in steps if hypot(x, y) < MARK_REACH), key=lambda o: hypot(*o))
    drawn = {'F': [], 'B': []}
    for ref, part in PARTS.items():
        first = marked(part)
        if not first:
            continue
        side = where[ref][0]
        own = lands[side][f'{ref}.{first}']
        others = [box for name, box in lands[side].items() if name != f'{ref}.{first}' and apart(box, own) < 2*MARK_REACH]
        solid = [box[1:] for box in bodies.values() if box[0] == side and apart(box[1:], own) < 2*MARK_REACH]
        holes = [via for via in vias if apart(via, own) < 2*MARK_REACH]
        px, py = (own[0]+own[2])/2, (own[1]+own[3])/2

        def bounds(x, y, tilt, size):
            a, b = (size/2+(CATHODE_BAR/2 if tilt == way else 0) for way in 'xy')
            return x-a, y-b, x+a, y+b

        def fits(x, y, tilt, size, lead):
            box = bounds(x, y, tilt, size)
            mine = apart(box, own)
            return (min(box[0], box[1], WIDTH-box[2], HEIGHT-box[3]) > .5 and mine > RULES['silk']-1e-6
                    and not any(apart(box, body) == 0 for body in solid)
                    and all(apart(box, other) > MARK_GAP for other in drawn[side])
                    and all(apart(box, via) > RULES['drill']/2 for via in holes)
                    and all(apart(box, land) > max(RULES['silk'], mine+lead) for land in others))

        # Shape, width and how much nearer its own pin it is, best first.
        tries = [[('x', .2, .2), ('y', .2, .2)]] if part.pins[first] == 'K' else [[('', .4, .25)], [('', .25, .10)], [('', .2, .04)]]
        found = next(((px+x, py+y, side, ref, tilt, size) for shapes in tries for x, y in offsets
                      for tilt, size, lead in shapes if fits(px+x, py+y, tilt, size, lead)), None)
        assert found, f'no room to mark the first pin of {ref}'
        x, y, *_, tilt, size = found
        drawn[side].append(bounds(x, y, tilt, size))
        yield found


def pin_marks(where):
    vias = [(float(r['x1']), float(r['y1'])) for r in route_rows() if r['kind'] == 'via']
    for spot in mark_spots(where, vias):
        yield mark(*spot)


def perimeter():
    """The board edge, counterclockwise from the bottom left: start, end, corner centre or None."""
    w, h, r = WIDTH, HEIGHT, CORNER
    return [((r, 0), (w-r, 0), None), ((w-r, 0), (w, r), (w-r, r)), ((w, r), (w, h-r), None),
            ((w, h-r), (w-r, h), (w-r, h-r)), ((w-r, h), (r, h), None), ((r, h), (0, h-r), (r, h-r)),
            ((0, h-r), (0, r), None), ((0, r), (r, 0), (r, r))]


def outline():
    """One board in a break-away frame: the assembly line needs 70 x 70."""
    edge = [['stroke', ['width', '.05'], ['type', 'solid']], ['layer', q('Edge.Cuts')]]
    made = []

    def line(a, b):
        made.append(['gr_line', ['start', *xy(*a)], ['end', *xy(*b)], *edge, ['uuid', uid(f'edge/{len(made)}')]])

    def arc(a, m, b):
        made.append(['gr_arc', ['start', *xy(*a)], ['mid', *xy(*m)], ['end', *xy(*b)], *edge,
                     ['uuid', uid(f'edge/{len(made)}')]])

    def side(piece, reach):
        (x0, y0), (x1, y1), centre = piece
        if centre:
            cx, cy = centre
            k = (CORNER+reach)/CORNER
            a, b = (cx+(x0-cx)*k, cy+(y0-cy)*k), (cx+(x1-cx)*k, cy+(y1-cy)*k)
            mx, my = x0+x1-2*cx, y0+y1-2*cy
            m = cx+mx*(CORNER+reach)/hypot(mx, my), cy+my*(CORNER+reach)/hypot(mx, my)
            return a, b, m
        long = hypot(x1-x0, y1-y0)
        dx, dy = (y1-y0)/long*reach, -(x1-x0)/long*reach
        return (x0+dx, y0+dy), (x1+dx, y1+dy), None

    left, bottom, right, top = FRAME_X, FRAME_Y, FRAME_X+FRAME, FRAME_Y+FRAME
    for a, b in [((left, bottom), (right, bottom)), ((right, bottom), (right, top)),
                 ((right, top), (left, top)), ((left, top), (left, bottom))]:
        line(a, b)
    x0, y0, x1, y1 = TAIL_SLOT
    r, c = SLOT_CORNER, SLOT_CORNER*(1-cos(pi/4))
    for a, b in [((x0+r, y0), (x1-r, y0)), ((x1, y0+r), (x1, y1-r)), ((x1-r, y1), (x0+r, y1)), ((x0, y1-r), (x0, y0+r))]:
        line(a, b)
    for a, m, b in [((x1-r, y0), (x1-c, y0+c), (x1, y0+r)), ((x1, y1-r), (x1-c, y1-c), (x1-r, y1)),
                    ((x0+r, y1), (x0+c, y1-c), (x0, y1-r)), ((x0, y0+r), (x0+c, y0+c), (x0+r, y0))]:
        arc(a, m, b)
    half = TAB/2+SLOT/2
    runs, run = [], []
    for index, (start, end, centre) in enumerate(perimeter()):
        at = start
        long = hypot(end[0]-start[0], end[1]-start[1])
        ux, uy = (end[0]-start[0])/long, (end[1]-start[1])/long
        for x, y in sorted((t for e, t in TABS if e == index), key=lambda t: hypot(t[0]-start[0], t[1]-start[1])):
            run.append((at, (x-ux*half, y-uy*half), None))
            runs.append(run)
            run, at = [], (x+ux*half, y+uy*half)
        run.append((at, end, centre))
    runs[0] = run+runs[0]
    for run in runs:
        for reach in (0, SLOT):
            for piece in run:
                a, b, m = side(piece, reach)
                if m:
                    arc(a, m, b)
                else:
                    line(a, b)
        for (start, end, _), tip, way in ((run[0], run[0][0], -1), (run[-1], run[-1][1], 1)):
            long = hypot(end[0]-start[0], end[1]-start[1])
            ux, uy = (end[0]-start[0])/long, (end[1]-start[1])/long
            out = tip[0]+uy*SLOT, tip[1]-ux*SLOT
            mid = (tip[0]+out[0])/2+way*ux*SLOT/2, (tip[1]+out[1])/2+way*uy*SLOT/2
            arc(tip, mid, out)
    return made


def tab_holes():
    for edge, (x, y) in TABS:
        (x0, y0), (x1, y1), _ = perimeter()[edge]
        long = hypot(x1-x0, y1-y0)
        ux, uy = (x1-x0)/long, (y1-y0)/long
        for k in range(-5, 6, 2):
            s = k*BITE_PITCH/2
            yield x+ux*s-uy*BITE_INSET, y+uy*s+ux*BITE_INSET


def frame():
    """Tab holes, tooling holes and placement marks. None of them is a part."""
    def bare(key, x, y, *pads):
        return ['footprint', q('W1:Frame'), ['layer', q('F.Cu')], ['uuid', uid('frame/'+key)], ['at', *xy(x, y)],
                ['attr', 'board_only', 'exclude_from_pos_files', 'exclude_from_bom', 'allow_missing_courtyard'], *pads]

    def hole(size):
        return ['pad', q(''), 'np_thru_hole', 'circle', ['at', '0', '0'], ['size', num(size), num(size)],
                ['drill', num(size)], ['layers', q('*.Cu'), q('*.Mask')]]

    def mark(side):
        return ['pad', q(''), 'smd', 'circle', ['at', '0', '0'], ['size', '1', '1'],
                ['layers', q(side+'.Cu'), q(side+'.Mask')], ['solder_mask_margin', '.5'], ['clearance', '.5']]
    for i, (x, y) in enumerate(tab_holes()):
        yield bare(f'bite{i}', x, y, hole(BITE))
    a, b, c, d = FRAME_X+5, FRAME_Y+5, FRAME_X+FRAME-5, FRAME_Y+FRAME-5
    for i, (x, y) in enumerate([(a, b), (c, b), (c, d), (a, d)]):
        yield bare(f'tool{i}', x, y, hole(2))
    for i, (x, y) in enumerate([(a+5, b), (c-5, b), (a+5, d)]):
        yield bare(f'mark{i}', x, y, mark('F'), mark('B'))


def polygon(points):
    return ['polygon', ['pts', *[['xy', *xy(*p)] for p in points]]]


def zones():
    e = RULES['edge']
    area = [(e, ANTENNA), (WIDTH-e, ANTENNA), (WIDTH-e, HEIGHT-e), (e, HEIGHT-e)]
    for layer, net in POURS.items():
        yield ['zone', ['net', q(net)], ['layer', q(layer)], ['uuid', uid('zone/'+layer)],
               ['name', q(f'{net} {layer[:-3]}')], ['hatch', 'edge', '.5'], ['priority', '0'],
               ['connect_pads', ['clearance', '.15']], ['min_thickness', num(POUR_MIN)],
               ['fill', 'yes', ['thermal_gap', '.2'], ['thermal_bridge_width', '.25'],
                ['island_removal_mode', '0']], polygon(area)]
    x0, y0, x1, y1 = SENSOR
    for name, tracks, area in [('antenna', 'not_allowed', [(0, 0), (WIDTH, 0), (WIDTH, ANTENNA-.001), (0, ANTENNA-.001)]),
                               ('sensor', 'allowed', [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])]:
        yield ['zone', ['net', q('')], ['layers', *map(q, LAYERS)], ['uuid', uid('zone/'+name)],
               ['name', q(name.capitalize())], ['hatch', 'edge', '.5'], ['connect_pads', ['clearance', '0']],
               ['min_thickness', '.1'],
               ['keepout', ['tracks', tracks], ['vias', 'not_allowed'], ['pads', 'allowed'],
                ['copperpour', 'not_allowed'], ['footprints', 'allowed']],
               ['fill', ['thermal_gap', '.2'], ['thermal_bridge_width', '.25']], polygon(area)]


def route_rows():
    with (HERE/'routes.csv').open() as f:
        return list(csv.DictReader(f))


def routes():
    for i, r in enumerate(route_rows()):
        common = [['net', q(r['net'])], ['uuid', uid(f'route/{i}')]]
        if r['kind'] == 'via':
            yield ['via', ['at', *xy(float(r['x1']), float(r['y1']))], ['size', num(RULES['via'])],
                   ['drill', num(RULES['drill'])], ['layers', q('F.Cu'), q('B.Cu')],
                   ['tenting', ['front', 'yes'], ['back', 'yes']], *common]
        else:
            yield ['segment', ['start', *xy(float(r['x1']), float(r['y1']))],
                   ['end', *xy(float(r['x2']), float(r['y2']))], ['width', r['width']],
                   ['layer', q(r['kind'])], *common]


def marks(where):
    # One letter or digit fits between two pads. GND's has no neighbour to sit beside.
    for name, x in PAD_X.items():
        at = (x, PAD_Y+1.4) if name == 'GND' else (x-1.25, PAD_Y)
        yield label(PAD_MARKS[name], *at, 'B', 1.0, stroke=.15)
    for words, x, y, side in WORDS:
        yield label(words, x, y, side)


def board():
    where = placement()
    setup = ['setup',
             ['stackup', *[['layer', q(n), ['type', q(t)], *rest] for n, t, rest in [
                 ('F.SilkS', 'Top Silk Screen', []), ('F.Paste', 'Top Solder Paste', []),
                 ('F.Mask', 'Top Solder Mask', [['color', q('Green')], ['thickness', '0.01']]),
                 ('F.Cu', 'copper', [['thickness', '0.035']]),
                 ('dielectric 1', 'prepreg', [['thickness', '0.2104'], ['material', q('FR4')], ['epsilon_r', '4.4'], ['loss_tangent', '0.02']]),
                 ('In1.Cu', 'copper', [['thickness', '0.0152']]),
                 ('dielectric 2', 'core', [['thickness', '0.25'], ['material', q('FR4')], ['epsilon_r', '4.5'], ['loss_tangent', '0.02']]),
                 ('In2.Cu', 'copper', [['thickness', '0.0152']]),
                 ('dielectric 3', 'prepreg', [['thickness', '0.2104'], ['material', q('FR4')], ['epsilon_r', '4.4'], ['loss_tangent', '0.02']]),
                 ('B.Cu', 'copper', [['thickness', '0.035']]),
                 ('B.Mask', 'Bottom Solder Mask', [['color', q('Green')], ['thickness', '0.01']]),
                 ('B.Paste', 'Bottom Solder Paste', []), ('B.SilkS', 'Bottom Silk Screen', [])]],
              ['copper_finish', q('ENIG')], ['dielectric_constraints', 'no']],
             ['pad_to_mask_clearance', num(RULES['mask'])], ['solder_mask_min_width', '0'],
             ['tenting', ['front', 'yes'], ['back', 'yes']],
             ['aux_axis_origin', *xy(FRAME_X, FRAME_Y)], ['grid_origin', *xy(FRAME_X, FRAME_Y)]]
    names = [['0', q('F.Cu'), 'signal'], ['4', q('In1.Cu'), 'power'], ['6', q('In2.Cu'), 'power'], ['2', q('B.Cu'), 'signal']]
    names += [[str(i), q(n), 'user', *([q(a)] if a else [])] for i, n, a in [
        (13, 'F.Paste', ''), (15, 'B.Paste', ''), (5, 'F.SilkS', 'F.Silkscreen'), (7, 'B.SilkS', 'B.Silkscreen'),
        (1, 'F.Mask', ''), (3, 'B.Mask', ''), (17, 'Dwgs.User', 'User.Drawings'), (19, 'Cmts.User', 'User.Comments'),
        (25, 'Edge.Cuts', ''), (27, 'Margin', ''), (31, 'F.CrtYd', 'F.Courtyard'), (29, 'B.CrtYd', 'B.Courtyard'),
        (35, 'F.Fab', ''), (33, 'B.Fab', '')]]
    return ['kicad_pcb', ['version', '20260206'], ['generator', q('w1')], ['generator_version', q('10.0')],
            ['general', ['thickness', str(THICKNESS)], ['legacy_teardrops', 'no']], ['paper', q('A4')],
            ['title_block', ['title', q('W1')]], ['layers', *names], setup,
            *[footprint(ref, PARTS[ref], where[ref]) for ref in PARTS],
            *[test_pad(name, net) for name, net in PADS.items()],
            *frame(), *outline(), *marks(where), *pin_marks(where), *routes(), *zones()]


def project():
    r = RULES
    classes = [dict(name='Default', clearance=r['clearance'], track_width=r['track'], via_diameter=r['via'],
                    via_drill=r['drill'], priority=2147483647),
               dict(name='Power', clearance=r['clearance'], track_width=POWER_TRACK, via_diameter=r['via'],
                    via_drill=r['drill'], priority=0)]
    return dict(board=dict(design_settings=dict(rules=dict(
        min_clearance=r['clearance'], min_track_width=r['track'], min_copper_edge_clearance=r['edge'],
        min_through_hole_diameter=r['drill'], min_via_diameter=r['via'], min_via_annular_width=r['annular'],
        min_hole_clearance=r['hole_copper'], min_hole_to_hole=r['hole_hole'], min_silk_clearance=r['silk'],
        solder_mask_to_copper_clearance=0.0, min_text_height=1.0, min_text_thickness=.15, min_resolved_spokes=1),
        rule_severities=dict(lib_footprint_issues='ignore'))),
        net_settings=dict(classes=classes, meta=dict(version=5),
                          netclass_patterns=[dict(netclass='Power', pattern=n) for n in sorted(POWER)]),
        meta=dict(filename='W1.kicad_pro', version=3))


def write(out=HERE):
    (out/'W1.kicad_pcb').write_text(dump(board())+'\n')
    (out/'W1.kicad_pro').write_text(json.dumps(project(), indent=2)+'\n')
    (out/'fp-lib-table').write_text('(fp_lib_table (version 7)\n  (lib (name "W1")(type "KiCad")(uri "${KIPRJMOD}/W1.pretty")(options "")(descr "W1 land patterns")))\n')


if __name__ == '__main__':
    write()
    print(len(PARTS), 'parts placed,', len(nets()), 'nets')
