"""Generate the KiCad board from the circuit, placement and routes.

Board coordinates are millimetres in the front view: x to the right, y up,
origin at the lower left corner. Rear parts are mirrored about their own X
axis and then turned counterclockwise as seen from the front.
"""
import csv
import json
from math import cos, hypot, radians, sin
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from circuit import PADS, PARTS, nets
from sexp import dump, find, one, parse, text

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT, THICKNESS, CORNER = 45.7, 34.0, 0.8, 1.0
ANTENNA = 4.40  # u-blox BMD-340 fig. 16: no copper below this line, board wide
ORIGIN = 100.0, 100.0 + HEIGHT
LAYERS = ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu']
RULES = dict(clearance=.125, track=.15, edge=.40, drill=.25, via=.50, annular=.125,
             hole_copper=.20, hole_hole=.20, silk=.20)
POWER = {'VBUS', 'SYS', 'BAT'}
POWER_TRACK = .25
PAD_Y, LABEL_Y, PAD_SIZE = 29.9, 28.3, 1.5
PAD_X = {label: 1.9 + 2.5*i for i, label in enumerate(PADS)}

WORDS = [('+', 35.2, 17.2, 'B'), ('-', 40.2, 17.2, 'B'), ('github.com/bddap-bot/w1', 14.3, 20.0, 'F')]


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
        return {r['ref']: (r['side'], float(r['x']), float(r['y']), int(r['rotation'])) for r in csv.DictReader(f)}


def turn(x, y, angle):
    a = radians(angle)
    return x*cos(a)-y*sin(a), x*sin(a)+y*cos(a)


def place(where, x, y):
    """Front view position of a library point. KiCad's library Y points down."""
    side, cx, cy, angle = where
    dx, dy = turn(x, y if side == 'B' else -y, angle)
    return cx+dx, cy+dy


def library(name):
    return parse((HERE/'W1.pretty'/f'{name}.kicad_mod').read_text())


def pad_positions():
    """Yield ref, pad number, x, y, side for every numbered copper pad."""
    where = placement()
    for ref, part in PARTS.items():
        for pad in find(library(part.item.footprint), 'pad'):
            if text(pad[1]):
                x, y = [float(v) for v in one(pad, 'at')[1:3]]
                yield ref, text(pad[1]), *place(where[ref], x, y), where[ref][0]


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


def label(words, x, y, side, size=1.2, angle=0):
    effects = ['effects', ['font', ['size', str(size), str(size)], ['thickness', '.2']]]
    if side == 'B':
        effects.append(['justify', 'mirror'])
    return ['gr_text', q(words), ['at', *xy(x, y), str(angle)], ['layer', q(side+'.SilkS')],
            ['uuid', uid(f'text/{words}/{x}/{y}')], effects]


def dot(x, y, side, key):
    return ['gr_circle', ['center', *xy(x, y)], ['end', *xy(x+.1, y)], ['stroke', ['width', '.2'], ['type', 'solid']],
            ['fill', 'yes'], ['layer', q(side+'.SilkS')], ['uuid', uid('dot/'+key)]]


def pad_boxes(where):
    boxes = {'F': [], 'B': []}
    for ref, part in PARTS.items():
        for pad in find(library(part.item.footprint), 'pad'):
            x, y = [float(v) for v in one(pad, 'at')[1:3]]
            own = float((one(pad, 'at')+[0])[3]) if len(one(pad, 'at')) > 3 else 0
            w, h = [float(v) for v in one(pad, 'size')[1:]]
            shapes = one(pad, 'primitives')
            if shapes:
                reach = [abs(float(v)) for s in shapes[1:] for p in (one(s, 'pts') or [s, *find(s, 'center')])[1:]
                         if isinstance(p, list) and p[0] in ('xy', 'center') for v in p[1:3]]
                w = h = 2*max(reach)+.3*(one(shapes, 'gr_circle') is not None)*5
            if round(own+where[ref][3]) % 180 == 90:
                w, h = h, w
            boxes[where[ref][0]].append((*place(where[ref], x, y), max(w, .5)/2, max(h, .5)/2))
    boxes['B'] += [(PAD_X[name], PAD_Y, PAD_SIZE/2, PAD_SIZE/2) for name in PADS]
    boxes['B'] += [(x, y, .6, .6) for _, x, y, side in WORDS if side == 'B']
    for side in boxes:
        boxes[side] += [(float(r['x1']), float(r['y1']), .1, .1) for r in route_rows() if r['kind'] == 'via']
    return boxes


def pin_marks(where):
    """Put a dot beside pin 1 or the cathode, outside every pad and body."""
    boxes = pad_boxes(where)
    bodies = {}
    for ref, part in PARTS.items():
        xs, ys = [], []
        for node in library(part.item.footprint)[2:]:
            if isinstance(node, list) and node[0] in ('fp_line', 'fp_rect') and text(one(node, 'layer')[1]) == 'F.Fab':
                for end in ('start', 'end'):
                    x, y = place(where[ref], *[float(v) for v in one(node, end)[1:3]])
                    xs.append(x)
                    ys.append(y)
        if xs:
            bodies[ref] = where[ref][0], min(xs), min(ys), max(xs), max(ys)
    for ref, part in PARTS.items():
        pins = part.pins
        first = 'K' if 'K' in pins else '1'
        if len(pins) < 2 or part.item.footprint[:5] in ('R_040', 'C_040', 'C_060', 'Cryst', 'PKMCS', 'EVQP7') or first not in pins:
            continue
        side, cx, cy, _ = where[ref]
        px, py = next((x, y) for r, p, x, y, _ in PAD_LIST if r == ref and p == first)
        best = None
        for i in range(-45, 46):
            for j in range(-45, 46):
                x, y = px+i*.1, py+j*.1
                if not (.6 < x < WIDTH-.6 and ANTENNA+.3 < y < HEIGHT-.6):
                    continue
                if any(abs(x-bx) < w+.42 and abs(y-by) < h+.42 for bx, by, w, h in boxes[side]):
                    continue
                if any(s == side and x0-.25 < x < x1+.25 and y0-.25 < y < y1+.25 for s, x0, y0, x1, y1 in bodies.values()):
                    continue
                cost = hypot(x-px, y-py)-.15*hypot(x-cx, y-cy)
                if best is None or cost < best[0]:
                    best = cost, x, y
        assert best, ref
        yield dot(best[1], best[2], side, ref)


def outline():
    w, h, r = WIDTH, HEIGHT, CORNER
    k = r*(1-2**-.5)
    edge = [['stroke', ['width', '.05'], ['type', 'solid']], ['layer', q('Edge.Cuts')]]
    for i, (a, b) in enumerate([((r, 0), (w-r, 0)), ((w, r), (w, h-r)), ((w-r, h), (r, h)), ((0, h-r), (0, r))]):
        yield ['gr_line', ['start', *xy(*a)], ['end', *xy(*b)], *edge, ['uuid', uid(f'edge/{i}')]]
    for i, (a, m, b) in enumerate([((w-r, 0), (w-k, k), (w, r)), ((w, h-r), (w-k, h-k), (w-r, h)),
                                   ((r, h), (k, h-k), (0, h-r)), ((0, r), (k, k), (r, 0))]):
        yield ['gr_arc', ['start', *xy(*a)], ['mid', *xy(*m)], ['end', *xy(*b)], *edge, ['uuid', uid(f'arc/{i}')]]


def polygon(points):
    return ['polygon', ['pts', *[['xy', *xy(*p)] for p in points]]]


def zones():
    e = RULES['edge']
    area = [(e, ANTENNA), (WIDTH-e, ANTENNA), (WIDTH-e, HEIGHT-e), (e, HEIGHT-e)]
    for layer, net, priority in [('F.Cu', 'GND', 0), ('In1.Cu', 'GND', 0), ('In2.Cu', 'V3', 0), ('B.Cu', 'GND', 0)]:
        yield ['zone', ['net', q(net)], ['layer', q(layer)], ['uuid', uid('zone/'+layer)],
               ['name', q(f'{net} {layer[:-3]}')], ['hatch', 'edge', '.5'], ['priority', str(priority)],
               ['connect_pads', ['clearance', '.15']], ['min_thickness', '.2'],
               ['fill', 'yes', ['thermal_gap', '.2'], ['thermal_bridge_width', '.25'],
                ['island_removal_mode', '0']], polygon(area)]
    bar = [(0, 0), (WIDTH, 0), (WIDTH, ANTENNA-.001), (0, ANTENNA-.001)]
    yield ['zone', ['net', q('')], ['layers', *map(q, LAYERS)], ['uuid', uid('zone/antenna')],
           ['name', q('Antenna')], ['hatch', 'edge', '.5'], ['connect_pads', ['clearance', '0']],
           ['min_thickness', '.1'],
           ['keepout', ['tracks', 'not_allowed'], ['vias', 'not_allowed'], ['pads', 'not_allowed'],
            ['copperpour', 'not_allowed'], ['footprints', 'allowed']],
           ['fill', ['thermal_gap', '.2'], ['thermal_bridge_width', '.25']], polygon(bar)]


def route_rows():
    path = HERE/'routes.csv'
    if not path.exists():
        return []
    with path.open() as f:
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
    for name in PADS:
        yield label(name, PAD_X[name], LABEL_Y, 'B', 1.0)
    for words, x, y, side in WORDS:
        yield label(words, x, y, side)


def board():
    where = placement()
    assert set(where) == set(PARTS), set(where) ^ set(PARTS)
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
             ['pad_to_mask_clearance', '0'], ['solder_mask_min_width', '0'],
             ['tenting', ['front', 'yes'], ['back', 'yes']],
             ['aux_axis_origin', *xy(0, 0)], ['grid_origin', *xy(0, 0)]]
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
            *outline(), *marks(where), *pin_marks(where), *routes(), *zones()]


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
        solder_mask_to_copper_clearance=0.0, min_text_height=1.0, min_text_thickness=.15, min_resolved_spokes=1))),
        net_settings=dict(classes=classes, meta=dict(version=5),
                          netclass_patterns=[dict(netclass='Power', pattern=n) for n in sorted(POWER)]),
        meta=dict(filename='W1.kicad_pro', version=3))


PAD_LIST = list(pad_positions())


def write():
    (HERE/'W1.kicad_pcb').write_text(dump(board())+'\n')
    (HERE/'W1.kicad_pro').write_text(json.dumps(project(), indent=2)+'\n')
    (HERE/'fp-lib-table').write_text('(fp_lib_table (version 7)\n  (lib (name "W1")(type "KiCad")(uri "${KIPRJMOD}/W1.pretty")(options "")(descr "W1 land patterns")))\n')


if __name__ == '__main__':
    write()
    print(len(PARTS), 'parts placed,', len(nets()), 'nets')
