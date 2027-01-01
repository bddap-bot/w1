"""W1 fit model. All dimensions in mm in the board's front view."""
from functools import cache
from itertools import combinations
from pathlib import Path
import sys

import cadquery as cq
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'hardware'))
import board
from sexp import find, one, text

OUT = ROOT / 'dist' / 'case'
P = board.placement()
T = board.THICKNESS
W, H = board.WIDTH, board.HEIGHT
PRINT = .2
REGISTER = .1
XY = .15  # mounted body outline and placement
LEFT, RIGHT, SOUTH, NORTH = -2.59, 46.85, -1.25, 35.25
WEST, EAST, LOW, HIGH = -1.77, 46.18, -.45, 34.45
BACK, FACE = -6.85, 2.15
SHEET, BOND = .508, .2
USB_W, USB_H = 7, 4
AFT = BOND-BACK
FORE = FACE+BOND
PACK_END = P['J2'][1]-6.6
GLASS = (-.8, 29.5, 7., 33.6)
PAD = .25
# Nominal or allocated installed height. Use an additional allowance in fit().
HEIGHTS = dict(U1=1.9, U2=.8, U3=1.1, U4=.6, U5=.8, U6=1.1, U7=1.1,
               U8=.75, U9=.8, U10=.75, U11=.6, U12=.8, MK1=1.1,
               J1=3.25, J2=5.5, J3=1, J4=2.95, BZ1=1.9, Y1=.9,
               D8=1.9, D9=.8, D10=.8, D11=1, D12=.7)
CHIPS = {'SC-70-6': 1.1, 'C_0603': .9, 'C_0402': .55, 'R_0402': .4, 'SOT-523': .8,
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
    # Stack the pair beside PH. Lay it flat across SH. Vary the left fold
    # to take up the measured free length without loading either termination.
    def route(fold):
        z = -3.65-1.85*i
        low = 6.4 + 1.8*i
        high = 16.7 - 1.8*i
        side = x+6.8-1.8*i
        tip = x-1+2*i
        turn = 32.6-1.8*i
        return bent([(PACK_END, 24.95, z), (x-5.0, 24.95, z),
                     (x-5.0, high, z), (fold, high, z),
                     (fold, low, z), (19.7, low, z), (23.45, low, -5.25), (side, low, -5.25),
                     (side, turn, -4.05), (tip, turn, -3.5),
                     (tip, y+6.4, -3.5)], [1.5, 2, 2.4, 2.4, 2, 2, 2.1, 1.45, 1.45])
    f = 13
    for _ in range(3):
        f += (route(f).Length()-length)/2
    path = route(f)
    print(f'PH wire {i+1} length {path.Length():.2f}, fold x {f:.2f}')
    assert abs(path.Length()-length) < .02
    return cq.Workplane('YZ', origin=path.startPoint()).circle(.7).sweep(path).val()


def frame():
    s = box(LEFT, RIGHT, SOUTH, NORTH, BACK, FACE, 1.5)
    s = s.cut(box(WEST, EAST, LOW, HIGH, BACK-1, FACE+1, .5))
    for edge, sign in [(SOUTH, -1), (NORTH, 1)]:
        def lug(x, a, b):
            return box(W/2-x, W/2+x, *sorted((edge+sign*a, edge+sign*b)), BACK, BACK+2.35)
        s = s.fuse(lug(12.5, -.3, 2.75).cut(lug(10.5, 0, 1.55)))
    # SH pigtail goes straight through the south wall above the strap rail.
    x = P['J4'][1]
    s = s.cut(box(x-2.7, x+2.7, SOUTH-1, 0, -4.25, -.2))
    y = P['J1'][2]
    z = -T-1.68
    s = s.cut(box(LEFT-1, 0, y-USB_W, y+USB_W, z-USB_H, z+USB_H))
    # Reinforce the first layers behind the full-height overmold relief.
    s = s.fuse(box(-2.05, -1.12, y-7.3, y+7.3, BACK, -5.6))
    for ref in ['SW1', 'SW2', 'SW3']:
        y = P[ref][2]
        s = s.cut(box(W, RIGHT+1, y-2.75, y+2.75, -4.6, 1))
    x = P['SW4'][1]
    s = s.cut(box(x-1.5, x+1.5, H, NORTH+1, -3.3, -.3))
    for ref in ['D8', 'D9', 'D10', 'D11']:
        x = P[ref][1]
        s = s.cut(box(x-2.5, x+2.5, H, NORTH+1, -3.35, -.15))
    return s.clean()


def model():
    parts = {ref: fab(ref) for ref in board.PARTS}
    for ref in ('SW1', 'SW2', 'SW3', 'SW4'):
        parts[ref] = parts[ref].fuse(local(ref, 1.45, 2.1, -.55, .55, .7, 1.3))
    x, y = port()
    pcb = box(0, W, 0, H, -T, 0, board.CORNER)
    parts['PCB'] = pcb.cut(cq.Solid.makeCylinder(.3, T, (x, y, -T)))
    # Split mating volumes so STEP includes the inserted portions.
    ph = plug('J2')
    parts['J2'] = parts['J2'].cut(ph)
    parts['PH'] = ph
    x = bounds(parts['J1'])[0, 0]
    y, z = P['J1'][2], -T-1.68
    p = box(x-1.85, x+4.8, y-4.13, y+4.13, z-1.2, z+1.2)
    parts['J1'] = parts['J1'].cut(p)
    # Cut PET lining bonded to the mouth with flexible sealant.
    parts['Collar'] = box(-2.05, -2.05+SHEET, y-6.65, y+6.65, -5.2, -.10).cut(
        box(-3, 0, y-4.55, y+4.55, z-1.55, z+1.55))
    parts['USB'] = p.fuse(box(x-16, x-1.85, y-6.175, y+6.175, z-3.25, z+3.25))
    parts['Glass'] = box(*GLASS, PAD, PAD+.741)
    y = 20.3
    tail = box(GLASS[1], GLASS[1]+13.63, y-2.75, y+2.75, .3, .6)
    parts['Tail'] = tail
    parts['J3'] = parts['J3'].cut(tail)
    parts['Pack'] = box(PACK_END-31.2, PACK_END, 18.8, 31.1, -T-5, -T-1)
    parts['Red'], parts['Black'] = lead(0), lead(1)
    parts['Frame'] = frame()
    for name, base in [('Lens', FACE+BOND), ('Back', BACK-BOND-SHEET)]:
        parts[name] = box(LEFT, RIGHT, SOUTH, NORTH, base, base+SHEET, 1.5)
    return parts


def gap(a, b):
    lo, hi = bounds(a)
    l, h = bounds(b)
    return np.maximum(l-hi, lo-h)


def envelope():
    return RIGHT-LEFT+2*PRINT+.16, NORTH-SOUTH+5.5+2*PRINT, FACE-BACK+PRINT+2*(.55+BOND+.02)+.08


def fit(parts):
    errors = []

    def check(name, value, minimum=0):
        print(f'{name} {value:.3f} >= {minimum:.3f}')
        if value < minimum-1e-6:
            errors.append(name)

    for name, s in parts.items():
        if not s.isValid() or s.Volume() <= 0:
            errors.append('invalid '+name)
    for (n, a), (m, b) in combinations(parts.items(), 2):
        if max(gap(a, b)) < -1e-6 and a.intersect(b).Volume() > 1e-6:
            errors.append(f'{n}/{m} overlap')
    for ref, angle in dict(J1=90, J2=0, J3=180, J4=180, SW1=0, SW2=0,
                           SW3=0, SW4=90, D8=0, D9=0, D10=0, D11=0).items():
        if (P[ref][0], P[ref][3]) != ('F' if ref == 'J3' else 'B', angle):
            errors.append(ref+' facing')
    for ref in ['J2', 'J4']:
        sweep = plug(ref, True)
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
        if P[ref][0] == 'F' and ref != 'J3' and max(gap(parts['Tail'], s)[:2]) < 1:
            check('tail to '+ref, max(gap(parts['Tail'], s)[:2]), .35)
        if P[ref][0] == 'B' and max(gap(parts['Pack'], s)[:2]) < XY+1:
            check('pack to '+ref, max(gap(parts['Pack'], s)-[XY+.15, XY+.1, .15]))
        if P[ref][0] == 'F':
            check('glass to '+ref, max(gap(parts['Glass'], s)[:2]-[XY+.6, XY+.2]))
    for length in (100, 105):
        pair = [lead(i, length) for i in range(2)] if length == 100 else [parts['Red'], parts['Black']]
        check('wire isolation', pair[0].distance(pair[1]), .2)
        for wire in pair:
            check('wire to frame', wire.distance(frame_solid), PRINT+REGISTER+.1)
            check('wire to rear', bounds(wire)[0, 2]+AFT, PRINT+REGISTER+.1)
            check('wire to parts', min(wire.distance(parts[n]) for n in P
                  if max(gap(wire, parts[n])) < 1), XY+.1)
    x = bounds(parts['J3'])[0, 0]
    check('J3 available float', .4-abs(GLASS[1]+13.63-x-1.3), .35)
    check('J3 alignment', .4-abs(P['J3'][2]-20.3), .35)
    glass_limit = box(GLASS[0]-.6, GLASS[1]+.6, GLASS[2]-.2, GLASS[3]+.2, .2, .3+.851)
    check('glass including corners', glass_limit.distance(frame_solid), PRINT+REGISTER)
    check('glass to USB collar', glass_limit.distance(parts['Collar']), .15)
    check('PCB edge', parts['PCB'].distance(frame_solid), PRINT+REGISTER+.1)
    check('glass left', GLASS[0]-WEST, .4+.2+PRINT+REGISTER)
    check('glass top', HIGH-GLASS[3], .2+PRINT+REGISTER)
    check('pack left', PACK_END-32-WEST, PRINT+REGISTER+.15)
    check('swollen pack depth', AFT-T-.08-1.05-4.3*1.1, PRINT+REGISTER)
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
    if errors:
        raise SystemExit('Interferences: '+', '.join(errors))


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    parts = model()
    assembly = cq.Assembly(name='W1')
    for name, solid in parts.items():
        assembly.add(solid, name=name)
    assembly.export(str(OUT/'watch.step'))
    fit(parts)
