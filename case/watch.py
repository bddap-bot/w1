"""W1 fit model. All dimensions in mm in the board's front view."""
from functools import cache
from itertools import combinations, product
from pathlib import Path
import sys

import cadquery as cq
import numpy as np

import thermal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hardware'))
import board
from analysis.power import MODELLED
from sexp import find, one, text

OUT = ROOT / 'dist' / 'case'
P = board.placement()
T = board.THICKNESS
W, H = board.WIDTH, board.HEIGHT
PRINT = .2
REGISTER = .1
XY = .15  # mounted body outline and placement
LEFT, RIGHT, SOUTH, NORTH = -2.69, 41.5, -1.25, 35.25
WEST, EAST, LOW, HIGH = -1.95, 40.26, -.55, 34.55
BACK, FACE = -7.30, 2.15
SHEET, BOND = .508, .2
USB_W, USB_H = 7, 4
AFT = BOND-BACK
FORE = FACE+BOND
PACK_X, PACK_Y = 1.52, 18.95
FOAM = 1.35
GLASS = (-.8, 29.5, 7., 33.6)
PAD = .20
# Nominal or allocated installed height. Use an additional allowance in fit().
HEIGHTS = dict(U1=1.9, U2=.8, U3=1.1, U4=.6, U5=.8, U6=1.1, U7=1.1,
               U8=.75, U9=.8, U10=.75, U11=.6, U12=.8, MK1=1.1,
               J1=3.25, J2=5.5, J3=1, J4=2.95, BZ1=1.9, Y1=.9,
               D8=1.12, D9=.8, D10=.8, D11=1, D12=.7)
CHIPS = {'SC-70-6': 1.1, 'C_0603': .9, 'C_0402': .55, 'R_0402': .4, 'R_0603': .55, 'SOT-23': 1.12, 'SOT-553': .62, 'SOT-523': .8,
         'SOD-523': .7, 'DPY0002A': .55, 'EVQP7J01P': 1.35}


def box(x0, x1, y0, y1, z0, z1, radius=0):
    s = cq.Workplane().box(x1-x0, y1-y0, z1-z0)
    if radius:
        s = s.edges('|Z').fillet(radius)
    return s.val().translate(((x0+x1)/2, (y0+y1)/2, (z0+z1)/2))


@cache
def bounds(s):
    b = s.BoundingBox()
    return np.array([[b.xmin, b.ymin, b.zmin], [b.xmax, b.ymax, b.zmax]])


def limits(points):
    a = np.array(points)
    return (a[:, 0].min(), a[:, 0].max(), a[:, 1].min(), a[:, 1].max())


def fab(ref):
    part = board.PARTS[ref].item
    fp = board.library(part.footprint)
    points = []
    for kind in ('fp_rect', 'fp_line', 'fp_poly'):
        for item in find(fp, kind):
            if text(one(item, 'layer')[1]) != 'F.Fab':
                continue
            nodes = (find(one(item, 'pts'), 'xy') if kind == 'fp_poly'
                     else [one(item, k) for k in ('start', 'end')])
            points.extend(board.place(P[ref], *map(float, p[1:])) for p in nodes)
    h = HEIGHTS[ref] if ref in HEIGHTS else CHIPS[part.footprint]
    return box(*limits(points), *((0, h) if P[ref][0] == 'F' else (-T-h, -T)))


def local(ref, x0, x1, y0, y1, h0, h1):
    rect = limits([board.place(P[ref], x0, y0), board.place(P[ref], x1, y1)])
    return box(*rect, -T-h1, -T-h0)


def port():
    fp = board.library(board.PARTS['MK1'].item.footprint)
    hole, = (p for p in find(fp, 'pad') if p[2] == 'np_thru_hole')
    return board.place(P['MK1'], *map(float, one(hole, 'at')[1:]))


def plug(ref, insertion=False):
    # JST PH p2/3 and SH p1/2. Include the full housing up to first contact.
    # PH socket mouth at +4.4; allow 2 mm proud (9.6 minus 7.6).
    if ref == 'J2':
        return local(ref, -2.9, 2.9, 4.4 if insertion else 6.4-6.85,
                     4.4+6.85 if insertion else 6.4, .35, 4.85)
    assert ref == "J4"
    return local(ref, -2, 2, 2.575 if insertion else 4.575-5,
                 2.575+5 if insertion else 4.575, .10, 2.90)


def bent(points, radii):
    """Round a 3D harness centreline by tangent arcs, preserving both ends."""
    p = np.asarray(points, dtype=float)
    lengths = np.linalg.norm(np.diff(p, axis=0), axis=1)
    directions = np.diff(p, axis=0) / lengths[:, None]
    edges = []
    start = p[0]
    for a, b, corner, r in zip(directions[:-1], directions[1:], p[1:-1], radii, strict=True):
        angle = np.arccos(np.dot(a, b))
        run = r*np.tan(angle/2)
        u, v = corner-run*a, corner+run*b
        mid = corner + (b-a)/np.linalg.norm(b-a)*r*(1/np.cos(angle/2)-1)
        assert np.dot(u-start, a) > 0, (corner, r)
        edges.extend([cq.Edge.makeLine(tuple(start), tuple(u)), cq.Edge.makeThreePointArc(tuple(u), tuple(mid), tuple(v))])
        start = v
    assert np.dot(p[-1]-start, directions[-1]) > 0
    edges.append(cq.Edge.makeLine(tuple(start), tuple(p[-1])))
    return cq.Wire.assembleEdges(edges)


def lead(i, length=105):
    _, x, y, angle = P['J2']
    assert angle == 0
    # Stack the pair around the north end. Red crosses behind black at PH.
    def route(fold):
        z = -5.8 if i == 0 else -3.95
        end = y+6.4
        points = [(PACK_X, PACK_Y+6.15, z), (-.55, PACK_Y+6.15, z),
                  (-.55, 33.1, z), (38.35, 33.1, z), (38.35, fold, z),
                  (24.2, fold, z), (24.2, end+1.8, z)]
        if i == 0:
            points += [(x+1, end+1.8, z), (x-1, end+1.8, -3.5), (x-1, end, -3.5)]
        else:
            points += [(x+1, end+1.8, -3.5), (x+1, end, -3.5)]
        return bent(points, [1.5]*(len(points)-2))
    f = 8
    for _ in range(3):
        f += (route(f).Length()-length)/2
    path = route(f)
    print(f'PH wire {i+1} length {path.Length():.2f}, fold y {f:.2f}')
    assert abs(path.Length()-length) < .02
    return cq.Workplane('YZ', origin=path.startPoint()).circle(.7).sweep(path).val()


FILM = .04
ACTIVE = GLASS[1]-17.23, 20.3
LCD_SIDE, WINDOW = 23.04, 24.95
VENT = (14., 3.3)
KEY_R, RESET_R = 2.5, 2.35
KEYS = ('SW1', 'SW2', 'SW3')
KEY_Z, KEY_W, KEY_H = -T-1, 7.2, 7.0
STOP, CUSHION, HEAD = .51, 1., 1.1
FENCE = 1.90
SHIELD, SHIELD_Z = 2.45, BACK+.85
STEM, PLAY = 2.2, .07
SLOT, BAR, SPAN = 1.55, 1.2, 21
COST = {  # purchase quantities for five except filament and ink
    'ANBEER 20 mm': 5*6.95, 'SF2': 5*1.89, 'Dura-Lar .020': 10.99,
    '61395': 14.95, '410H': 9.98, 'Tegaderm': 9.19, '4993': 1.50,
    'TG-A6200': .58, 'PETG and ink': 2.,
}


def disk(x, y, r, bottom, top):
    return cq.Solid.makeCylinder(r, top-bottom, (x, y, bottom))


def ring(x, y, outer, inner, bottom, top):
    return disk(x, y, outer, bottom, top).cut(disk(x, y, inner, bottom-1, top+1))


def centered_box(x, y, w, h, bottom, top):
    return box(x-w/2, x+w/2, y-h/2, y+h/2, bottom, top)


def face_ports():
    return {'Mic': (*port(), .6), 'Sound': (P['BZ1'][1], P['BZ1'][2]-6.65, 1.8),
            'Air': (*VENT, 1.05)}


def covers(parts):
    face = FORE+SHEET
    for name, (x, y, r) in face_ports().items():
        parts['Lens'] = parts['Lens'].cut(disk(x, y, r, FORE-1, face+1))
        if name != 'Air':
            parts[name+' skin'] = disk(x, y, r+1.5, face, face+FILM)
    # SF2 body inverted, feet removed and base lapped by .25, venting the entire cavity.
    x, y = VENT
    seat = FORE-BOND
    parts['Vent bond'] = centered_box(x, y, 5.9, 5.9, seat, FORE).cut(centered_box(x, y, 4.3, 4.3, seat-.1, FORE+.1))
    parts['SF2'] = centered_box(x, y, 6, 6, seat-1.15, seat).fuse(
        disk(x, y, 3.2, seat-1.15, seat), disk(x, y, 2.525, seat-1.65, seat-1.15)
    ).cut(centered_box(x, y, 4, 4, seat-.9, seat+.1), disk(x, y, 1.5, seat-2, seat+.1)).clean()
    parts['Filter'] = disk(x, y, 2.525, seat-1.80, seat-1.65)
    parts['Mic boot'] = ring(*port(), 1.34, .63, 0, FORE)
    for i, (x, y) in enumerate([(4, 3.4), (25, 3.4), (37.6, 22.3)]):
        parts[f'Standoff {i}'] = centered_box(x, y, 3, 1, 0, FORE)
    for i, (x, y) in enumerate([(3, 8), (26, 8), (3, 32.5), (26, 32.5)]):
        parts[f'LCD pad {i}'] = centered_box(x, y, 3, 1, 0, PAD)
    for i, (x, y) in enumerate([(6, 29.8), (13, 19.95), (25, 29.8)]):
        parts[f'Pack pad {i}'] = centered_box(x, y, 3, 1, -T-FOAM, -T)
    x0, y0, x1, y1 = board.SENSOR
    parts['Heat pad'] = box(x0, x1, y0, y1, -T-FOAM, -T).cut(*(parts[n] for n in P if P[n][0] == 'B'))
    for name, z in [('Front bond', FACE), ('Rear bond', -AFT)]:
        parts[name] = box(LEFT, RIGHT, SOUTH, NORTH, z, z+BOND, 1.5).cut(
            box(WEST, EAST, LOW, HIGH, z-.5, z+.5, .8))
    y = P['J1'][2]
    # A replaceable film bridges the entire port including the shell seam.
    parts['USB skin'] = box(LEFT-FILM, LEFT, y-9, y+9, -AFT-SHEET, face)
    parts['Stopper'] = box(-2.48, -2.05, y-6.55, y+6.55, -5.3, .4).fuse(
        box(-2.05, -.95, y-4, y+4, -3.55, -1.41))
    x = P['J4'][1]
    parts['Debug skin'] = box(x-4.3, x+4.3, SOUTH-FILM, SOUTH, -5.6, 1.2)
    parts['Keys'] = box(RIGHT, RIGHT+FILM, P['SW3'][2]-4, P['SW1'][2]+4, -6, 2.1)
    for i, ref in enumerate(KEYS, 1):
        key(parts, i, P[ref][2], bounds(parts[ref])[1, 0])
    x = P['SW4'][1]
    parts['Reset skin'] = box(x-3.2, x+3.2, NORTH, NORTH+FILM, -5, 1.4)
    start = NORTH+FILM
    parts['Guard bond'] = box(x-3.1, x+3.1, start, start+BOND, -4.9, 1.3).cut(
        box(x-2.5, x+2.5, start-1, start+1, -4.3, .7))
    start += BOND
    parts['Guard'] = box(x-3.1, x+3.1, start, start+SHEET, -4.9, 1.3).cut(
        cq.Solid.makeCylinder(.85, 2, (x, NORTH, -T-1), (0, 1, 0)))
    parts['Optics'] = box(P['D11'][1]-3.7, P['D10'][1]+3.7,
                          NORTH, NORTH+FILM, -4.3, 1.05)


def key(parts, i, y, tip):
    """Sandwich an unbroken diaphragm. Feet land outside the port."""
    def pad(a, b):
        return box(a, b, y-STEM/2, y+STEM/2, KEY_Z-STEM/2, KEY_Z+STEM/2)
    parts[f'Stem {i}'] = pad(tip+PLAY, RIGHT-BOND)
    parts[f'Stem bond {i}'] = pad(RIGHT-BOND, RIGHT)
    film = RIGHT+FILM
    base = film+CUSHION
    face = base+HEAD
    parts[f'Cushion {i}'] = pad(film, base)
    z0, z1 = KEY_Z-KEY_H/2, KEY_Z+KEY_H/2
    cap = box(film+STOP, face, y-KEY_W/2, y+KEY_W/2, z0, z1).cut(
        box(film, base, y-2.65, y+2.65, z0-1, z1+1))
    # Flat, one notch, two notches. Print the finger surface on the bed.
    for dz in ((), (-2.,), (-2.5, -.9))[i-1]:
        cap = cap.cut(box(face-.35, face+1, y-3, y-1.15, KEY_Z+dz-.4, KEY_Z+dz+.4))
    parts[f'Cap {i}'] = cap
    # Secondary captive strap. Form over the key, slackening on depression.
    def strip(a, b, low, high):
        return box(a, b, y-.9, y+.9, low, high)
    keeper = strip(face, face+FILM, z0-FILM, z1+FILM)
    for z, sign, end in [(z0, -1, -6), (z1, 1, 2.1)]:
        keeper = keeper.fuse(strip(film, face, *sorted((z, z+sign*FILM))),
                             strip(film, film+FILM, *sorted((z+sign*FILM, end))))
    parts[f'Keeper {i}'] = keeper.clean()


def charging(parts):
    return {name: s for name, s in parts.items() if name not in ('USB skin', 'Stopper')}


def closed(parts):
    return {name: s for name, s in parts.items() if name != 'USB'}


def frame():
    s = box(LEFT, RIGHT, SOUTH, NORTH, BACK, FACE, 1.5)
    s = s.cut(box(WEST, EAST, LOW, HIGH, BACK-1, FACE+1, .8))
    for edge, sign in [(SOUTH, -1), (NORTH, 1)]:
        def lug(x, a, b):
            return box(W/2-x, W/2+x, *sorted((edge+sign*a, edge+sign*b)), BACK, BACK+2.35)
        s = s.fuse(lug(12.5, -.3, SLOT+BAR).cut(lug(SPAN/2, 0, SLOT)))
    # Integral wrist-side guard starts on the bed.
    s = s.fuse(box(RIGHT-.5, RIGHT+SHIELD, P['SW3'][2]-4, P['SW1'][2]+4, BACK, SHIELD_Z))
    # End pillars take pad pressure outside the row, like a fourth key.
    for ref, sign in [('SW1', 1), ('SW3', -1)]:
        y = P[ref][2]
        s = s.fuse(box(RIGHT-.5, RIGHT+FENCE, *sorted((y+sign*4.25, y+sign*7.5)),
                       BACK, KEY_Z+3.5))
    # SH pigtail goes straight through the south wall above the strap rail.
    x = P['J4'][1]
    s = s.cut(box(x-2.7, x+2.7, SOUTH-1, 0, -4.25, -.2))
    y = P['J1'][2]
    z = -T-1.68
    s = s.cut(box(LEFT-1, 0, y-USB_W, y+USB_W, z-USB_H, z+USB_H))
    # Reinforce the first layers behind the full-height overmold relief.
    s = s.fuse(box(-2.05, -1.12, y-7.3, y+7.3, BACK, -5.6))
    for ref in KEYS:
        y = P[ref][2]
        s = s.cut(box(W, RIGHT+1, y-KEY_R, y+KEY_R, -4.6, 1))
    x = P['SW4'][1]
    s = s.cut(box(x-RESET_R, x+RESET_R, H, NORTH+1, KEY_Z-RESET_R, KEY_Z+RESET_R))
    for ref in ['D9', 'D10', 'D11']:
        x = P[ref][1]
        s = s.cut(box(x-2.5, x+2.5, H, NORTH+1, -3.35, -.15))
    return s.clean()


# Sharp LD-28410A fig 14-1. 5.5 is only the tongue. Enclose the
# shoulders out to s=6, including the small reliefs in the edges.
FLEX, RADIUS, INSERT = .14, .54, 1.5
LENGTH, ROOT_WIDTH, SHOULDER, TONGUE, CONTACT = 13.63, 9.47, 6., 5.5, 4.5


def fold_geometry(mouth, edge, length, drop, insertion):
    # Two tangent quarter circles, vertical between them.
    turn = drop+(np.pi-2)*RADIUS
    tip = mouth-insertion
    start = (length+tip-edge-turn)/2
    return start, start+turn, edge+start+RADIUS, tip


def ribbon(mouth):
    x, y = GLASS[1], P['J3'][2]
    front, rear = PAD+.30, -T-.5
    a, b, mid, tip = fold_geometry(mouth, x, LENGTH, front-rear, INSERT)
    shoulder = tip+LENGTH-SHOULDER
    path = bent([(x, y, front), (mid, y, front), (mid, y, rear),
                 (shoulder, y, rear)], [RADIUS]*2)
    assert abs(path.Length()-SHOULDER) < 1e-6
    wide = cq.Workplane('YZ', origin=path.startPoint()).rect(ROOT_WIDTH, FLEX).sweep(path).val()
    return wide.fuse(box(tip+CONTACT, shoulder, y-TONGUE/2, y+TONGUE/2, rear-FLEX/2, rear+FLEX/2),
                     box(tip, tip+CONTACT, y-TONGUE/2, y+TONGUE/2, rear-.15, rear+.15)).clean()


def model():
    parts = {ref: fab(ref) for ref in board.PARTS}
    for ref in ('SW1', 'SW2', 'SW3', 'SW4'):
        parts[ref] = parts[ref].fuse(local(ref, 1.45, 2.1, -.55, .55, .7, 1.3))
    x, y = port()
    pcb = box(0, W, 0, H, -T, 0, board.CORNER)
    a, b, c, d = board.TAIL_SLOT
    pcb = pcb.cut(box(a, c, b, d, -T-1, 1, board.SLOT_CORNER))
    parts['PCB'] = pcb.cut(cq.Solid.makeCylinder(.3, T, (x, y, -T)))
    # Split mating volumes so STEP includes the inserted portions.
    ph = plug('J2')
    parts['J2'] = parts['J2'].cut(ph)
    parts['PH'] = ph
    parts['Frame'] = frame()
    x = bounds(parts['J1'])[0, 0]
    y, z = P['J1'][2], -T-1.68
    p = box(x-1.85, x+4.8, y-4.13, y+4.13, z-1.2, z+1.2)
    parts['J1'] = parts['J1'].cut(p)
    # Cut PET lining bonded to the mouth with flexible sealant.
    parts['Collar'] = box(-2.05, -2.05+SHEET, y-6.65, y+6.65, -5.2, -.10).cut(
        box(-3, 0, y-4.55, y+4.55, z-1.55, z+1.55))
    # Trim the soft lining in place to the printed opening and J1 shell.
    lining = box(-2.05, x+.25, y-USB_W, y+USB_W, z-USB_H, z+USB_H)
    parts['Lining'] = lining.cut(parts['Collar'], parts['Frame'],
        box(-3, x, y-4.55, y+4.55, z-1.65, z+1.68), fab('J1'),
        box(-1.65, 0, y-8, y+8, -.10, 2))
    parts['USB'] = p.fuse(box(x-16, x-1.85, y-6.175, y+6.175, z-3.25, z+3.25))
    parts['Glass'] = box(*GLASS, PAD, PAD+.741)
    tail = ribbon(bounds(parts['J3'])[1, 0])
    parts['Tail'] = tail
    parts['J3'] = parts['J3'].cut(tail)
    parts['Pack'] = box(PACK_X, PACK_X+32, PACK_Y, PACK_Y+12.3, -T-FOAM-4, -T-FOAM)
    parts['Red'], parts['Black'] = lead(0), lead(1)
    for name, base in [('Lens', FACE+BOND), ('Back', BACK-BOND-SHEET)]:
        parts[name] = box(LEFT, RIGHT, SOUTH, NORTH, base, base+SHEET, 1.5)
    covers(parts)
    return parts


def gap(a, b):
    lo, hi = bounds(a)
    l, h = bounds(b)
    return np.maximum(l-hi, lo-h)


def envelope():
    return RIGHT+SHIELD-LEFT+2*PRINT+.12, NORTH-SOUTH+2*(SLOT+BAR)+2*PRINT, FACE-BACK+PRINT+2*(.55+BOND+.02)+.08



def interfaces(watch, check):
    electronics = set(P) | {'PCB', 'Glass', 'Tail', 'Pack', 'Red', 'Black', 'PH'}
    insulating = {
        'PETG': {'Frame'},
        'PET': {'Lens', 'Back', 'Collar', 'Guard'},
        'silicone': {'Stopper', 'Heat pad'},
        'PBT and PTFE': {'SF2', 'Filter'},
        'urethane film': {'Mic skin', 'Sound skin', 'USB skin', 'Debug skin', 'Keys',
                          'Optics', 'Reset skin'},
        'adhesive and shims': {'Mic boot', 'Lining', 'Front bond', 'Rear bond',
                               'Vent bond', 'Guard bond',
                               *(f'Pack pad {i}' for i in range(3)),
                               *(f'Standoff {i}' for i in range(3)),
                               *(f'LCD pad {i}' for i in range(4))},
    }
    for i in range(1, 4):
        insulating['PETG'].update((f'Cap {i}', f'Stem {i}'))
        insulating['adhesive and shims'].update((f'Cushion {i}', f'Stem bond {i}'))
        insulating['urethane film'].add(f'Keeper {i}')
    check('B1 IO3 IO6 added conductive or unclassified parts', 0,
          len(set(watch)-electronics-set.union(*insulating.values())))
    check('IO5 clearance to added case parts', min(watch['U8'].distance(watch[n])
          for n in set(watch)-electronics), XY+PRINT+REGISTER)
    # Hold the free ends away from the board while mating. At first contact
    # the PH tail is closest to the wall. Sweep both leads back out of the rim.
    x = P['J2'][1]
    y = bounds(plug('J2', True))[1, 1]
    for tip in [x-1, x+1]:
        path = bent([(tip, y, -3.5), (tip, y+1.5, -3.5), (tip, y+1.5, BACK-2)], [1.45])
        bend = cq.Workplane('XZ', origin=path.startPoint()).circle(.7).sweep(path).val()
        check('J2 insertion wire bend to wall', bend.distance(watch['Frame']), PRINT+REGISTER+XY)
        lo, hi = bounds(bend)
        travel = y-bounds(watch['PH'])[1, 1]
        sweep = box(lo[0], hi[0], lo[1]-travel, hi[1], lo[2], hi[2])
        check('J2 lead insertion travel', travel, 4.8)
        check('J2 swept bend to wall', sweep.distance(watch['Frame']), PRINT+REGISTER+XY)
        check('J2 swept bend to parts', min(sweep.distance(watch[n]) for n in P
              if max(gap(sweep, watch[n])) < 6), XY+.1)
    def film(name, axis, outside, centre, half, bottom, top):
        margin = PRINT+.10+.35
        u, v = centre-half-margin, centre+half+margin
        a, b = sorted((outside, outside+np.sign(outside)*FILM))
        rect = (a, b, u, v) if axis == 0 else (u, v, a, b)
        seal = box(*rect, bottom-margin, top+margin)
        check('W3 '+name+' continuous coverage mm²',
              seal.intersect(watch[name]).Volume()/FILM, seal.Volume()/FILM)

    for ref in KEYS:
        film('Keys', 0, RIGHT, P[ref][2], KEY_R, -4.6, 1)
    for ref in ['D9', 'D10', 'D11']:
        film('Optics', 1, NORTH, P[ref][1], 2.5, -3.35, -.15)
    film('Debug skin', 1, SOUTH, P['J4'][1], 2.7, -4.25, -.2)
    film('Reset skin', 1, NORTH, P['SW4'][1], RESET_R, KEY_Z-RESET_R, KEY_Z+RESET_R)
    z = -T-1.68
    film('USB skin', 0, LEFT, P['J1'][2], USB_W, z-USB_H, z+USB_H)
    for label, radius in [('Mic', 1.5), ('Sound', 1.5)]:
        x, y, r = face_ports()[label]
        top = FORE+SHEET
        seal = disk(x, y, r+radius-.01, top, top+FILM)
        check('W3 '+label+' film area mm²', seal.intersect(watch[label+' skin']).Volume()/FILM,
              seal.Volume()/FILM)
    for label, target in [('Keys', 'Frame'), ('Reset skin', 'Frame'), ('Debug skin', 'Frame'),
                          ('Optics', 'Frame'), ('USB skin', 'Frame'), ('Filter', 'SF2'),
                          ('SF2', 'Vent bond'), ('Vent bond', 'Lens'), ('Mic boot', 'PCB'),
                          ('Mic boot', 'Lens'), ('Lining', 'Frame'), ('Guard bond', 'Guard')]:
        check('W3 seam gap '+label+' to '+target, 0, watch[label].distance(watch[target]))


def pad_load(force, pitch, stroke, broad, end, cross, aim):
    """Integrate pressure over the depressed key, neighbour(s) and guard.

    Parabolic pad with independent linear springs. Match gross area at 2 N
    from Dzidek et al., Tables 1 and 2. A = 2 pi R d, F = k A d/2.
    The y axis points toward the neighbour, z toward the crystal.
    """
    r, area = (20.5, 119.) if broad else (14.5, 91.)
    k = 8*np.pi*r/area**2
    step = .05
    y, z = np.mgrid[-14:14:step, -7:5:step]+step/2
    target = (abs(y) < KEY_W/2-PRINT) & (abs(z) < KEY_H/2-PRINT)
    neighbour = (abs(y-pitch) < KEY_W/2+PRINT) & (abs(z) < KEY_H/2+PRINT)
    # Minimise surrounding support for inadvertent activation. Otherwise
    # maximise it to find the least load delivered to the intended switch.
    sign = -1 if cross else 1
    guard = (z < SHIELD_Z-KEY_Z+sign*.35) & (z > BACK-KEY_Z-sign*.35)
    fence = (y < -4.25+sign*.35) & (y > -7.5-sign*.35) & (z < 3.5+sign*.35)
    if end:
        guard &= y > -4-sign*.35
    # Match assembled faces to .05, end pillars to .10 setback tolerance.
    # Include the keeper step. At the neighbour's lowest click threshold
    # its cushion has already shortened by at least 1.12/32.
    front = HEAD+CUSHION+FILM
    near = PLAY-.02+.15+1.6*.7/32 if cross else 0
    plane = np.full_like(y, 10 if cross else front-.1)
    plane[guard] = front-SHIELD-sign*.25
    if end:
        plane[fence & (z > BACK-KEY_Z-sign*.35)] = front-FENCE-sign*.10
    else:
        # For cross-triggering, the opposite key may be farther away,
        # bottomed and lower. Bound its notches by the full lower strip.
        opposite = pitch+(.4 if cross else 0)
        spare = (abs(y+opposite) < KEY_W/2+sign*PRINT) & (abs(z) < KEY_H/2+sign*PRINT)
        plane[spare] = stroke+.05+.55*(z[spare] < -.3) if cross else -.05
    plane[neighbour] = near-.05
    # Include the combined envelope of both tactile recesses.
    lateral = abs(y[target]) if cross else -y[target]
    marks = (abs(lateral-2.075) < 1.125) & (abs(z[target]+1.7) < 1.4)
    plane[target] = stroke+FILM+.55*marks
    gap = plane+((y-aim)**2+(z-1.2)**2)/(2*r)
    low, high = 0., 6.
    for _ in range(24):
        depth = (low+high)/2
        load = np.maximum(0, depth-gap)*k*step**2
        if load.sum() > force:
            high = depth
        else:
            low = depth
    return depth, load[target].sum(), load[neighbour].sum()


def button_fit(watch, check):
    # Select the assembled compliant stack by compression test. Include
    # both adhesive interfaces. The case, not switch bottoming, stops the cap.
    force = 1.6*1.3
    error = PRINT+REGISTER+.2+.1
    click = PLAY+.02+.25
    def membrane(radius, depth, punch, limit):
        span = radius-PRINT-punch
        strain = np.hypot(span, depth)/span-1
        check('film strain allowance', limit, strain)
        # Upper perimeter, secant modulus 3 MPa, no applied pretension.
        return 2*np.pi*(radius+PRINT)*FILM*3*strain*depth/np.hypot(span, depth)

    film = membrane(KEY_R, click, STEM/2+PRINT+.15, .3)
    stroke = click+(force+film)/20
    pitch = min(P[a][2]-P[b][2] for a, b in zip(KEYS, KEYS[1:]))
    z = KEY_Z
    for i, ref in enumerate(KEYS, 1):
        cap, stem = watch[f'Cap {i}'], watch[f'Stem {i}']
        y = P[ref][2]
        tip = bounds(watch[ref])[1, 0]
        check(ref+' untrimmed stem stock', 2.1-PRINT, RIGHT-tip+error-.05-(BOND-.02))
        check(ref+' shortest trimmed stem', RIGHT-tip-error-.09-(BOND+.02), .45)
        check(ref+' rest clearance', stem.distance(watch[ref]), PLAY)
        check(ref+' release after .04 set', PLAY-.02-.04, .01)
        check(ref+' stem to frame', stem.distance(watch['Frame']), PRINT*2+.15)
        shield = box(RIGHT, RIGHT+SHIELD, y-3, y+3, BACK, SHIELD_Z)
        check(ref+' guard solid', watch['Frame'].intersect(shield).Volume(), shield.Volume())
        # The touch marks must survive slicing and differ on every key.
        cuts = [box(RIGHT+FILM+CUSHION+HEAD-.3, RIGHT+FILM+CUSHION+HEAD,
                    y-2.9, y-1.2, z+h-.08, z+h+.08) for h in (-2.5, -.9, -1.75, 0)]
        for j, cut in enumerate(cuts):
            found = cap.intersect(cut).Volume()/cut.Volume()
            notch = (i == 2 and j == 2) or (i == 3 and j < 2)
            check(ref+' tactile section '+str(j), 1e-5, abs(found-int(not notch)))
        check(ref+' keeper attached to cap', 0, cap.distance(watch[f'Keeper {i}']))
        check(ref+' keeper attached to skin', 0, watch['Keys'].distance(watch[f'Keeper {i}']))
        check(ref+' cap above wall at full travel', bounds(cap)[1, 0]-RIGHT-STOP-.1, 1)
        check(ref+' clear of guard', bounds(cap)[0, 2]-SHIELD_Z, PRINT*2+.15)
        # Translate the cap to the measured stop. Require supported strips
        # on BOTH sides even at max opening, minimum face and lateral error.
        check(ref+' stop travel', bounds(cap)[0, 0]-bounds(watch['Keys'])[1, 0]-.03, stroke)
        for side in (-1, 1):
            outer = KEY_W/2-PRINT-.15
            inner = max(KEY_R+PRINT, 2.65+PRINT+.15)
            check(ref+' shoulder width', outer-inner, .2)
            a, b = sorted([y+side*inner, y+side*outer])
            probe = box(RIGHT-.1, RIGHT, a, b, z-2.5, z+2.5)
            for name, shape in [('frame', watch['Frame']), ('foot', cap.translate((-STOP-FILM-.1, 0, 0)))]:
                check(ref+' stop bearing '+name, probe.intersect(shape).Volume(), probe.Volume())
    check('IO1 max compression', .4, STOP+.03-(PLAY-.02)-.15)
    check('IO1 switch load at stop N', 30, 32*(STOP+.03-(PLAY-.02)-.15))
    check('IO1 separate heads', pitch-KEY_W-2*(PRINT+.15), .5)
    check('IO1 wrist guard projection', SHIELD-PRINT, HEAD+CUSHION+.05+2*FILM)
    check('IO1 sleeve 10 kPa N', 1.6*.7, .01*(KEY_W+.4)*(KEY_H+.4))

    check('IO1 film increment N', .2, film)
    print(f'IO1 worst click {stroke:.3f} mm, {force+film:.3f} N, film {film:.3f} N')
    for ref, sign in [('SW1', 1), ('SW3', -1)]:
        y = P[ref][2]
        probe = box(RIGHT, RIGHT+FENCE, *sorted((y+sign*4.25, y+sign*7.5)), BACK, KEY_Z+3.5)
        check(ref+' end pillar', probe.intersect(watch['Frame']).Volume(), probe.Volume())
        check(ref+' end gap', 4.25-KEY_W/2-PRINT*2-.1, .1)
    # Jig y to ±.10 (the stop-bearing screen separately allows .15).
    for broad, end in product((False, True), repeat=2):
        for f in (2, 4):
            depth, centre, adjacent = min((pad_load(f, pitch-.2, stroke, broad, end, False, aim)
                                           for aim in (-.3, .3)), key=lambda r: r[1])
            print(f'IO1 pad {30 if broad else 45} deg, {"end" if end else "middle"}, {f} N: '
                  f'approach {depth:.3f} mm, key {centre:.3f} N, near neighbour {adjacent:.3f} N')
            if f == 4 and not broad:
                check('IO1 deliberate click at 45 degrees', centre, force+film)
        other = max(pad_load(4, pitch-.2, STOP+.03, broad, end, True, aim)[2] for aim in (-.3, .3))
        if broad:
            print(f'IO1 flat approach sensitivity {other:.3f} N adjacent vs {1.6*.7:.3f} N threshold')
        else:
            check('IO1 adjacent below low operating force at 45 degrees', 1.6*.7, other)
    slack = bounds(watch['Reset skin'])[0, 1]-bounds(watch['SW4'])[1, 1]
    reach = slack+error+.25
    check('IO2 no preload', slack-error-FILM-.04, .05)
    check('IO2 clip length', 3, reach+.55+BOND+.02)
    check('IO2 probe force N', 4, force+membrane(RESET_R, reach, .45+.2, 1))
    check('IO2 guard rim', (6.2-5)/2-.2, .35)
    check('IO2 blunt probe radius incl centring', .85-.1, .45+.2)
    check('IO2 5 mm finger radius penetration limit', SHEET-.04, 5-np.sqrt(25-1**2))
    probe = cq.Solid.makeCylinder(.45, 3, (P['SW4'][1], NORTH+1, KEY_Z), (0, -1, 0))
    check('IO2 through guard', probe.distance(watch['Guard']), .3)
    check('IO2 hits knob', probe.intersect(watch['SW4']).Volume(), .1)


def requirements(parts, check):
    """Analytic screens. Hardware-dependent assumptions are acceptance limits."""
    watch = closed(parts)
    interfaces(watch, check)
    corners = np.stack([bounds(s) for s in watch.values()])
    size = corners[:, 1].max(axis=0)-corners[:, 0].min(axis=0)
    print('W1 closed nominal', size.round(3), f'{size.prod()/1000:.3f} cm³')
    for axis, actual, budget, error in zip('XYZ', size, envelope(), [.48, .4, .364]):
        check('W1 '+axis+' including seals and error', budget, actual+error)
    for label in ['Stopper', 'Guard bond', 'Filter', 'Lining', 'Collar', 'Mic boot']:
        check('W3 '+label+' material mm³', watch[label].Volume(), .01)
    for kind, count in [('LCD pad', 4), ('Pack pad', 3), ('Standoff', 3)]:
        check('B5 '+kind+' count', sum(name.startswith(kind) for name in watch), count)
    for name, (x, y, r) in face_ports().items():
        probe = disk(x, y, r-.01, FORE-.1, FORE+SHEET+.1)
        check(name+' clear through lens mm³', 0, probe.intersect(watch['Lens']).Volume())
    for edge, direction in [(NORTH, 1), (SOUTH, -1)]:
        def rail_probe(start, end):
            return box(W/2-10.3, W/2+10.3, *sorted((edge+start*direction, edge+end*direction)),
                       BACK, BACK+2.35)
        slot = rail_probe(PRINT, SLOT-PRINT)
        bar = rail_probe(SLOT+PRINT, SLOT+BAR-PRINT)
        check('W2 slot obstruction mm³', 0, slot.intersect(watch['Frame']).Volume())
        check('W2 strap retention mm³', bar.intersect(watch['Frame']).Volume(), bar.Volume())
    # Start the board and attached LCD against the southwest stops with buttons depressed.
    # Once their tips are in the reliefs, centre the assembly.
    for ref in P:
        lo, hi = bounds(watch[ref])
        if ref.startswith('SW'):
            hi = hi.copy()
            axis = int(ref == 'SW4')
            hi[axis] += .30-XY-.15+.04  # cap error, depressed travel, guide film
        g = min(lo[0]-.18-WEST, lo[1]-.17-LOW, EAST-hi[0]+.18, HIGH-hi[1]+.17)
        if g < .6:
            check('B5 front entry '+ref, g, PRINT+XY+.02)
    entry = box(GLASS[0]-.6-.18-PRINT-.02, GLASS[1]+.6, GLASS[2]-.2-.17-PRINT-.02,
                GLASS[3]+.2-.17+PRINT+.02, .18, 1.1)
    check('B5 LCD during board entry', entry.distance(watch['Frame']), .01)
    check('B5 residual tab budget after filing mm', -LOW-.17-PRINT-.1-.02, 0)
    check('B5 front entry board', min(-.17-LOW, -.18-WEST, EAST-W+.18, HIGH-H+.17),
          PRINT+.1+.02)
    check('W2 clear width', SPAN-2*PRINT, 20.2)
    check('W2 strap slot after skin', SLOT-2*PRINT-FILM, 1.05)
    check('B5 rail section', BAR-2*PRINT, .8)
    check('B5 vertical walls', min(WEST-LEFT, RIGHT-EAST, LOW-SOUTH, NORTH-HIGH)-PRINT, .4)
    check('B5 longest roof bridge', 15, 2*USB_W+2*PRINT)
    check('B5 PCB front to glass', PAD, .18)
    check('B5 lens to glass', FORE-.05, PAD+.02+.851)
    check('B5 pack foam minimum vs installed height cap', FOAM-.05, 1.25)
    check('B5 pack projection at 10% swelling', AFT-PRINT-.04-.05-T-.08-FOAM-.05, 4.3*1.1)
    for name in [n for n in watch if n.startswith(('Standoff', 'Pack pad', 'LCD pad'))]:
        pad = watch[name]
        side = 'B' if name.startswith('Pack') else 'F'
        check('B5 '+name+' to part', min(max(gap(pad, watch[n])[:2])
                                         for n in P if P[n][0] == side), XY+.15)
    button_fit(watch, check)
    widths = {}
    for name in ['Front bond', 'Rear bond']:
        face = max(watch[name].Faces(), key=lambda f: f.Area())
        outer, inner = face.Wires()
        widths[name] = outer.distance(inner)-PRINT-.1
        check('W3 '+name+' contacts frame', 0, watch[name].distance(watch['Frame']))
    widths.update({
              'Mic skin': 1.5-.2, 'Sound skin': 1.5-.2, 'Vent bond': (5.9-4.3)/2-.2,
              'USB skin': min(USB_H*-1-T-1.68+AFT+SHEET, FORE+SHEET+T+1.68-USB_H)-.38,
              'Keys': min(4-KEY_R, 2.1-1)-PRINT-.1, 'Reset skin': 3.2-RESET_R-PRINT-.1,
              'Debug skin': 5.6-4.25-PRINT-.1, 'Optics': 4.3-3.35-PRINT-.1})
    for name, land in widths.items():
        check('W3 '+name+' minimum bond', land if name in watch else 0, .35)
    check('W3 stopper after flush trimming', -2.05-LEFT-PRINT-.1, .20)
    check('W3 skin covers J1 relief', bounds(watch['USB skin'])[1, 1]-P['J1'][2]-USB_W-PRINT-.15, .35)
    print('W3 SF2 filter >100 mbar. Seams, porosity, adhesive ageing and 20 s tap UNPROVEN.')
    nets = board.PARTS['J1'].nets
    protected = {board.PARTS[n].nets['1'] for n in ('D1', 'D2', 'D3')
                 if board.PARTS[n].item.mpn.startswith('TPD1E05U06') and board.PARTS[n].nets['2'] == 'GND'}
    check('W4 exposed USB pads grounded or clamped', sum(net in protected | {'GND'}
                                                        for net in nets.values()), len(nets))
    check('W4 TPD1E05U06 air kV', 15, 8)
    check('W4 TPD1E05U06 contact kV', 12, 4)
    check('W4 shell to lining', 0, watch['Lining'].distance(watch['J1']))
    check('W4 collar land at J1 sides', USB_W-4.55-PRINT-REGISTER-XY, .5)
    check('W4 collar land above and below', USB_H-1.68-PRINT-REGISTER-XY, .5)
    for pitch in (.5, .75, 1):
        for state, peak in thermal.screen(watch, P, bounds, board.TAIL_SLOT, board.SENSOR, board.SENSOR_COPPER, pitch).items():
            check(f'W5 {state}, {pitch} mm mesh, analysis allows for', MODELLED[state][1], round(peak, 2))
    # For the record, a pad and a pack that conduct half as well.
    thermal.screen(watch, P, bounds, board.TAIL_SLOT, board.SENSOR, board.SENSOR_COPPER, 1,
                   pad=thermal.PAD/2, spread=2*thermal.SPREAD)
    print('W4 insulating covers and USB collar modelled. IEC strike and dielectric breakdown UNPROVEN.')
    for w in ('Red', 'Black'):
        check('IO6 '+w+' to compass', watch[w].distance(watch['U10']), .25)
        check('IO3 '+w+' to antenna strip', bounds(watch[w])[0, 1]-board.ANTENNA, 1)
    print('IO4 no case coil. IO3 link and IO6 calibrated heading require hardware.')
    for ref in ('D9', 'D10', 'D11'):
        s = watch[ref]
        (x0, _, z0), (x1, y1, z1) = bounds(s)
        # Whole emitting edge, including the shallowest side-view package.
        beam = box(x0-XY-REGISTER-PRINT, x1+XY+REGISTER+PRINT,
                   y1, NORTH+1, z0-.53, z1+.53)
        check('IO11/13 '+ref+' window overlap mm³',
              beam.intersect(watch['Optics']).Volume(), FILM*(x1-x0+.9)*(z1-z0+1.06))
        check('IO11/13 '+ref+' unobstructed beam mm³', 0, beam.intersect(watch['Frame']).Volume())

        # Parts share the PCB datum. Require clearance even where the two
        # outlines move in opposite directions. Include the harness.
        path = box(x0, x1, y1, NORTH+1, z0, z1)
        for name, body in watch.items():
            if name in ('Red', 'Black'):
                check(f'IO11/13 {ref} light path to {name}', body.distance(path), .20+.1)
            elif name in P and P[name][0] == 'B' and name != ref:
                g = max(gap(body, path))
                if g < 1:
                    check(f'IO11/13 {ref} light path to {name}', g, 2*XY)

    from analysis.loads import FILM as transmission, POLYESTER
    # The board analysis applies these coupon limits to intensity and range.
    # Reject a case spec that promises less than the calculation assumes.
    check('IO11/13 film and IR coupon vs assumed transmission', .80, transmission)
    check('IO8/12 PET coupon vs assumed transmission', .85, POLYESTER)
    # Clear, unprinted PET. Test the entire package projection plus registration.
    for ref in ('U11', 'D12', 'D8'):
        (x0, y0, _), (x1, y1, top) = bounds(watch[ref])
        r = XY+REGISTER+.15
        beam = box(x0-r, x1+r, y0-r, y1+r, top+.01, FORE+SHEET+1)
        check('IO8/12/13 '+ref+' clear face path',
              min(beam.distance(s) for n, s in watch.items() if n not in (ref, 'Lens')
                  and max(gap(s, beam)) < 6), .01)
        check(ref+' continuous lens', beam.intersect(watch['Lens']).Volume(),
              (x1-x0+2*r)*(y1-y0+2*r)*SHEET)
    for ref in ('U11', 'D12'):
        w = bounds(watch[ref])
        check('IO8/12 '+ref+' package radius with drift', 1.65, np.linalg.norm(w[1, :2]-w[0, :2])/2+XY+.2)
        print(ref, 'clear polyester assumed transmission', POLYESTER)
    aperture = centered_box(*ACTIVE, WINDOW, WINDOW, bounds(watch['Glass'])[1, 2], FORE+SHEET+1)
    check('T1 clear LCD projection', min(aperture.distance(s) for n, s in watch.items()
          if n not in ('Glass', 'Lens') and max(gap(aperture, s)) < 4), .05)
    check('T1 visible area mm²', min(LCD_SIDE**2, aperture.intersect(watch['Lens']).Volume()/SHEET), 500)
    check('T1 window each side', (WINDOW-LCD_SIDE)/2, .4+.2+REGISTER+.15)
    check('IO7 filter above board', bounds(watch['Filter'])[0, 2]-.05-.02-.1, .15)
    check('IO7 filter to glass', watch['SF2'].distance(watch['Glass']), .2+.1+.1)
    check('IO7 filter to frame', watch['SF2'].distance(watch['Frame']), PRINT+REGISTER+.1+.1)
    check('IO7 open air diameter', 2*face_ports()['Air'][2]-.2, 1)
    check('IO7 SF2 clipped height', FORE-.05-(BOND+.02), 1.80+.1+.15)
    x, y = port()
    for name in P:
        if P[name][0] == 'F':
            d = watch['Mic boot'].distance(watch[name])
            if d < 1:
                check('IO9 boot to '+name, d, XY+.1)
    check('IO9 bore margin', .63-.1-.15, .3)
    check('IO9 face port overlap radius', face_ports()['Mic'][2]-.1-.15, .3)
    bx, by, br = face_ports()['Sound']
    exhaust = box(bx-1, bx+1, by, bounds(watch['BZ1'])[0, 1], .2, FORE)
    for name in P:
        if name != 'BZ1' and P[name][0] == 'F' and max(gap(exhaust, watch[name])) < 1:
            check('IO10 duct clearance '+name, exhaust.distance(watch[name]), XY+.15)
    check('IO10 side exhaust to face opening area', np.pi*(br-.1)**2, 2*.3)
    for ref, hz in [('Mic', 8000), ('Sound', 4000)]:
        # Limp-sheet normal-incidence mass law, 50 g/m² including PSA.
        loss = 10*np.log10(1+(np.pi*hz*.05/(1.2*343))**2)
        print(f'{ref} {hz} Hz film estimate {loss:.2f} dB, tension and cavity response UNPROVEN')
        if ref == 'Sound':
            check('IO10 dBA at 10 cm incl 4 dB duct allowance', 65-loss-4, 55)
    times = {'inspect': 2, 'display': 4, 'align lens': 4, 'frame': 3, 'PH and pad': 4,
             'dress pair': 4, 'close': 3, 'covers and strap': 4}
    print('B4 prepared parts, tool minutes', times)
    check('B4 minutes, zero solder joints', 30, sum(times.values()))
    print('B6 basket USD', COST)
    check('B6 per watch', 20, sum(COST.values())/5)
    print('Bench gates: W3–5, IO1–3/6–13, B1/4/5. See case/README.md.')


def tail_fit(parts, check):
    mouth = bounds(parts['J3'])[1, 0]
    check('J3 engagement', mouth-bounds(parts['Tail'])[0, 0], INSERT)
    left, bottom, right, top = board.TAIL_SLOT
    y = P['J3'][2]
    # Gauge assembled stack. x float is adjustment, NOT another independent
    # error. Search the interval for each tolerance corner, and check both
    # extremes of float at nominal dimensions. Distances are developed lengths.
    def margins(edge, length, drop, dx, insertion):
        a, b, mid, _ = fold_geometry(mouth+dx, edge, length, drop, insertion)
        # At either PCB surface the bend can still be on the arc. Bound
        # the inward excursion using the lowest accepted exit height.
        cut = .1
        r = RADIUS-FLEX/2
        arc = r-np.sqrt(r*r-(RADIUS-.4)**2)
        x = min(mid-left-FLEX/2-arc, right-mid-FLEX/2)
        side = min(y-bottom, top-y)-9.47/2-.05-.10  # width and y registration
        c = board.SLOT_CORNER
        corner = c-np.hypot(max(0, c-x), max(0, c-side))
        return np.array([a-.8, 6-b, corner-cut])
    for offset in (-.4, 0, .4):
        a, b, mid, tip = fold_geometry(mouth, GLASS[1]+offset, 13.63, T+PAD+.8, INSERT)
        print(f'LCD x {offset:+.2f}: straight {a:.3f}, bend {b-a:.3f} to s={b:.3f}, '
              f'web x {mid:.3f}, return {13.63-b-INSERT:.3f}, seat {INSERT:.3f}')
        check('Sharp nominal float margins', min(margins(GLASS[1]+offset, 13.63, T+PAD+.8, 0, INSERT)))
    corners = product((13.23, 14.03), (T-.08+.8, T+.08+1.2), (-XY, XY), (1.2, 1.6))
    check('Sharp adjustable float worst residual', min(
        max(min(margins(GLASS[1]+d, *corner)) for d in np.linspace(-.4, .4, 81))
        for corner in corners))
    check('Sharp inner radius', RADIUS-FLEX/2, .45)
    check('Sharp bends', 3, len([f for f in parts['Tail'].Faces() if f.geomType() == 'CYLINDER'])/2)
    check('Sharp two quadrants present', len([f for f in parts['Tail'].Faces()
          if f.geomType() == 'CYLINDER']), 4)
    # Intersect the actual ribbon independently of the swept path recipe.
    tail = parts['Tail']
    tip = bounds(tail)[0, 0]
    for label, a, b, width, gauge in [('shoulder', GLASS[1], GLASS[1]+.7, 9.47, .14),
                                      ('tongue', tip+4.5, tip+7.5, 5.5, .14),
                                      ('contacts', tip, tip+4.5, 5.5, .3)]:
        section = tail.intersect(box(a, b, y-6, y+6, 0 if label == 'shoulder' else -T-1, 1))
        check('Sharp '+label+' section error', 1e-5, abs(section.Volume()/(b-a)-width*gauge))
    check('Sharp nominal slot clearance', parts['Tail'].distance(parts['PCB']), .1)
    # Swept envelopes of both widths. The tongue advances straight with
    # the lever up and pack absent. Keep lands and SMT out of both paths.
    shoulder = mouth-1.6-XY+13.23-6
    for ref in P:
        if ref == 'J3':
            continue
        (x0, y0, _), (x1, y1, _) = bounds(parts[ref])
        for x, half, label in ([(GLASS[1]-.6, 9.47/2+.15, 'front')] if P[ref][0] == 'F' else
                               [(mouth-XY, 2.775+.10, 'tongue'), (shoulder, 9.47/2+.15, 'shoulder')]):
            clearance = max(x-x1, x0-right, y-half-y1, y0-y-half)
            if clearance < .8:
                check('LCD '+label+' to '+ref, clearance, XY)


def fit(parts):
    errors = []

    def check(name, value, minimum=0):
        print(f'{name} {value:.3f} >= {minimum:.3f}')
        if value < minimum-1e-6:
            errors.append(name)

    for name, s in parts.items():
        if not s.isValid() or s.Volume() <= 0:
            errors.append('invalid '+name)
    states = [closed(parts), charging(parts)]
    pairs = {pair for state in states for pair in combinations(state, 2)}
    for n, m in sorted(pairs):
        a, b = parts[n], parts[m]
        if max(gap(a, b)) < -1e-6 and a.intersect(b).Volume() > 1e-6:
            errors.append(f'{n}/{m} overlap')
    for ref, angle in dict(J1=90, J2=0, J3=0, J4=180, SW1=0, SW2=0,
                           SW3=0, SW4=90, D8=0, D9=0, D10=0, D11=0).items():
        if (P[ref][0], P[ref][3]) != ('F' if ref == 'D8' else 'B', angle):
            errors.append(ref+' facing')
    for ref in ['J2', 'J4']:
        extremes = np.stack([bounds(plug(ref, p)) for p in (True, False)])
        sweep = box(*np.column_stack((extremes[:, 0].min(axis=0), extremes[:, 1].max(axis=0))).ravel())
        print(ref, 'insertion', bounds(sweep).round(3).tolist())
        for name in P:
            if name != ref and P[name][0] == 'B':
                g = gap(sweep, parts[name])
                if max(g) < 1:
                    check(f'{ref} insertion to {name}', max(g), .3)
        check(ref+' to frame during insertion', sweep.distance(parts['Frame']), PRINT+REGISTER+XY)
    frame_solid = parts['Frame']
    for ref in P:
        s = parts[ref]
        d = s.distance(frame_solid)
        if d < 1:
            check(ref+' to frame', d, PRINT+REGISTER+XY)
        if P[ref][0] == 'B' and max(gap(parts['Pack'], s)[:2]) < XY+1:
            plan_gap = max(gap(parts['Pack'], s)[:2]-[XY+.15, XY+.1])
            if plan_gap < 0:
                check('pack over '+ref+' mounted height', 1.25, -T-bounds(s)[0, 2]+.10)
            else:
                check('pack to '+ref, plan_gap)
        if P[ref][0] == 'F':
            check('glass to '+ref, max(gap(parts['Glass'], s)[:2]-[XY+.6, XY+.2]))
    for i, name in enumerate(('Red', 'Black')):
        wire = parts[name]
        # Verify the flat cut faces at the pack exit and correct PH cavity.
        ends = [np.array(f.Center().toTuple()) for f in wire.Faces() if f.geomType() == 'PLANE']
        for point in [(PACK_X, PACK_Y+6.15, (-5.8, -3.95)[i]),
                      (P['J2'][1]-1+2*i, bounds(parts['PH'])[1, 1], -3.5)]:
            check(name+' termination error', .001, min(np.linalg.norm(e-point) for e in ends))
        # Every adjustable U-turn and both adjacent straight runs lie
        # inside this box. Check all intermediate folds against fixed solids.
        z = ends[np.argmin([e[0] for e in ends])][2]
        sweep = box(23.5, 39.05, bounds(wire)[0, 1], 17.75, z-.7, z+.7)
        check(name+' fold sweep', min(sweep.distance(parts[n]) for n in (*P, 'Tail', 'Pack')
              if max(gap(sweep, parts[n])) < 2), .30)
    for length in (100, 105):
        pair = [lead(i, length) for i in range(2)] if length == 100 else [parts['Red'], parts['Black']]
        check('wire isolation', pair[0].distance(pair[1]), .2)
        for wire in pair:
            check('wire to tail', wire.distance(parts['Tail']), .35)
            check('wire to frame', wire.distance(frame_solid), PRINT+REGISTER+.1)
            check('wire to rear', bounds(wire)[0, 2]+AFT, PRINT+REGISTER+.1)
            check('wire to parts', min(wire.distance(parts[n]) for n in P
                  if max(gap(wire, parts[n])) < 1), .20+.1)
    tail_fit(parts, check)
    check('J3 alignment', .4-abs(P['J3'][2]-20.3), .35)
    glass_limit = box(GLASS[0]-.6, GLASS[1]+.6, GLASS[2]-.2, GLASS[3]+.2, .2, .3+.851)
    drift = PRINT+REGISTER
    swept = box(GLASS[0]-.6-drift, GLASS[1]+.6+drift, GLASS[2]-.2-drift, GLASS[3]+.2+drift,
                .18, .22+.851)
    check('glass including corners after XY drift', swept.distance(frame_solid), .01)
    check('glass to soft lining', glass_limit.distance(parts['Lining']), .1)
    check('glass to USB collar', glass_limit.distance(parts['Collar']), .15)
    check('PCB edge', parts['PCB'].distance(frame_solid), PRINT+REGISTER+.1)
    check('glass left', GLASS[0]-WEST, .4+.2+PRINT+REGISTER)
    check('glass top', HIGH-GLASS[3], .2+PRINT+REGISTER)
    check('pack left', PACK_X-WEST, PRINT+REGISTER+.15)
    check('swollen pack depth', AFT-T-.08-FOAM-.05-4.3*1.1, PRINT+REGISTER)
    check('front depth', FORE-max(bounds(parts[n])[1, 2] for n in P), .15+.05)
    check('rear depth', AFT+min(bounds(parts[n])[0, 2] for n in P), .08+.2+PRINT+REGISTER)
    check('USB shoulder', bounds(parts['Collar'])[0, 0]-(bounds(parts['J1'])[0, 0]-1.85), .2+.25+.15)
    check('USB overmold half-height', USB_H-3.25, PRINT+REGISTER+.08+.2+.15)
    check('USB overmold half-width', USB_W-6.175, PRINT+REGISTER+.2+.15)
    check('USB collar bore', parts['USB'].distance(parts['Collar']), .10+.15)
    check('USB overmold to frame', parts['USB'].distance(frame_solid), PRINT+REGISTER+.2+.15)
    check('SWD through wall', local('J4', -2, 2, 2.575, 14, .10, 2.90).distance(frame_solid),
          PRINT+REGISTER+XY)
    for label, limit, size in zip('xyz', (50, 50, 13.5), envelope()):
        check('W1 '+label+' max', limit, size)
    check('W1 volume cm³ max', 23, np.prod(envelope())/1000)
    requirements(parts, check)
    if errors:
        raise SystemExit('Interferences: '+', '.join(errors))


if __name__ == '__main__':
    fit(model())
