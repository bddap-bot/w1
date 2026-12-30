"""Draft D2 footprint geometry in front-view CAD coordinates, millimetres."""
from dataclasses import dataclass

from schematic import uid


@dataclass(frozen=True)
class Pad:
    ref: str
    pin: str
    net: str
    x: float
    y: float
    w: float
    h: float
    side: str = 'B'


def raytac():
    """Raytac K pp. 7–12. Offsets from package centre, rear view rotated to six o’clock."""
    points = [(4.65, y, .6, .4) for y in (3.75, 2.65, 1.85)]
    points += [(4.65 if i%2 == 0 else 3.75, .25-.4*i, .6, .4) for i in range(11)]
    for i in range(13):
        points.append((4.8-.8*i, -7.15, .4, .6))
        if 3 <= i <= 8:
            points.append((4.4-.8*i, -6.25, .4, .6))
    for x,y in [(4.65,-6.15),(4.65,-5.35),(3.75,-4.95),(4.65,-4.55),
                (3.75,-4.15),(4.65,-3.75),(3.75,-3.35),(4.65,-2.95),
                (3.75,-2.55),(3.75,-1.75),(4.65,-1.35),(3.75,-.95),
                (4.65,-.55),(3.75,-.15),(4.65,.25),(3.75,.65),(3.75,1.45),
                (4.65,1.85),(3.75,2.25),(4.65,2.65),(3.75,3.05),(4.65,3.75)]:
        points.append((-x,y,.6,.4))
    points += [(2-.8*i, -.55, .4, .6) for i in range(6)]
    assert len(points) == 61
    return [(-x,-y,w,h) for x,y,w,h in points]


def lands(design, xy):
    """Geometry only. All pad assignments are read from the circuit."""
    positions = design['cad_reservations']
    pads, components = [], {}

    def put(ref, package, size, coordinates, at=None, side='B', radius=0):
        if at is None:
            p = positions[ref]
            assert p['side'] == ('front' if side == 'F' else 'rear')
            at = p['center_mm']
            assert all(a <= b for a,b in zip(size, p['span_mm']))
        x,y = at
        part = design['parts'][ref]
        assert ref not in components
        components[ref] = (side, x, y, *size)
        body = [f'(footprint "W1D:{package}" (layer "{side}.Cu")(locked yes)'
                f'(uuid "{uid("board/"+ref)}")(at {xy(x,y)})(path "/{uid(ref)}")']
        for key, value in [('Reference',ref),('Value',part['value'])]:
            body.append(f'(property "{key}" "{value}" (at 0 0)(layer "{side}.Fab")(hide yes)'
                        f'(effects (font (size .5 .5))) (uuid "{uid(ref+key)}"))')
        a,b = [round(v/2,6) for v in size]
        body.append(f'(attr smd)(fp_rect (start {-a} {-b})(end {a} {b})(stroke (width .05)'
                    f'(type default))(fill no)(layer "{side}.Fab")(uuid "{uid(ref+"/body")}"))')
        assert len(coordinates) == len(part['nets']) + (2 if ref == 'J1' else 0)
        for index, (dx,dy,w,h) in enumerate(coordinates,1):
            number = '' if ref == 'J1' and index > 10 else str(index)
            dx,dy = round(dx,6),round(dy,6)
            net = part['nets'][number] if number else '-'
            pads.append(Pad(ref, number, net, round(x+dx,6), round(y+dy,6), w,h, side))
            label = f'(net "{net}")' if net != '-' else ''
            shape = 'roundrect' if radius else 'rect'
            rounded = f'(roundrect_rratio {radius})' if radius else ''
            paste = f'"{side}.Paste"'
            if ref == 'J1' and number:
                # Hirose's reduced, eccentric stencil aperture.
                paste = ''
                body.append(f'(pad "" smd rect (at {dx-.075:.6f} {-dy})(size .65 .25)'
                            f'(layers "B.Paste")(uuid "{uid("paste/"+ref+number)}"))')
            body.append(f'(pad "{number}" smd {shape} (at {dx} {-dy})(size {w} {h})'
                        f'(layers "{side}.Cu" "{side}.Mask" {paste}){rounded}{label}'
                        f'(uuid "{uid("pad/"+ref+"/"+str(index))}"))')
        lines.append(''.join(body)+')')

    def passive(ref, x, y, direction='R', large=False):
        # The direction runs from pad 1 to pad 2.
        d,w,h = (.775,.9,.95) if large else ((.51,.54,.64) if ref[0]=='R' else (.48,.56,.62))
        u,v = {'R':(1,0),'L':(-1,0),'U':(0,1),'D':(0,-1)}[direction]
        a,b = (1.6,.8) if large else (1,.5)
        if v:
            w,h,a,b = h,w,b,a
        put(ref, ref[0]+('_0603' if large else '_0402'), (a,b),
            [(k*u*d,k*v*d,w,h) for k in (-1,1)], (x,y),radius=.25)

    lines = []
    put('U1','MDBT50Q_1MV2',(10.5,15.5),raytac())
    put('J1','FH34SRJ_10',(3.8,7),
        [(-1.15, -.5*4.5+.5*i, .8,.3) for i in range(10)]
        + [(1.35, s*3.25,.8,.4) for s in (-1,1)])
    put('L1','AANI_CH_0029',(3.2,2.5),[(s*1.25,0,1.5,2) for s in (1,-1)])
    put('D4','APHF1608LSEEQBDZGKC',(.8,1.6),
        [(x,y,.4,.5) for x,y in [(-.35,-.65),(.35,-.65),(.35,.65),(-.35,.65)]], side='F')
    put('Y1','ABS06',(2,1.2),[(-.725,0,.75,1.4),(.725,0,.75,1.4)],(-13.2,1.95))
    put('U2','DCK0005A',(2.1,2.0),
        [(-x,-y,.95,.4) for x,y in [(1.1,.65),(1.1,0),(1.1,-.65),(-1.1,-.65),(-1.1,.65)]],
        (.1,5.05),radius=.125)
    put('U7','LGA16_3x3',(3,3),
        [(1.225,1-.5*i,.55,.35) for i in range(5)] +
        [(.5-.5*i,-1.225,.35,.55) for i in range(3)] +
        [(-1.225,-1+.5*i,.55,.35) for i in range(5)] +
        [(-.5+.5*i,1.225,.35,.55) for i in range(3)], radius=.25)
    put('U10','LGA12_2x2',(2,2),
        [(.7625,.75-.5*i,.375,.35) for i in range(4)] +
        [(.25-.5*i,-.7625,.35,.375) for i in range(2)] +
        [(-.7625,-.75+.5*i,.375,.35) for i in range(4)] +
        [(-.25+.5*i,.7625,.35,.375) for i in range(2)])
    # Rotate the barometer clockwise to escape between TP7 and the IR LED.
    barometer = ([(.7625,.25-.5*i,.425,.35) for i in range(2)] +
                 [(.5-.5*i,-.7625,.35,.425) for i in range(3)] +
                 [(-.7625,-.25+.5*i,.425,.35) for i in range(2)] +
                 [(-.5+.5*i,.7625,.35,.425) for i in range(3)])
    put('U11','HLGA10_2x2',(2,2),[(y,-x,h,w) for x,y,w,h in barometer],radius=.25)

    passive('C1',-6.25,1.94,'R',True)
    passive('C2',-8.26,1.95,'U')
    passive('C3',-14.85,1.95,'U')
    passive('C4',-11.55,1.95,'U')
    for i,y in enumerate((12.78,13.78),5):
        passive('C'+str(i),-14.14,y)
    for ref,y in [('R53',-2.85),('R54',-1.95),('R5',-1.05),('R7',-.15),
                  ('C7',.75),('C8',1.65),('C9',2.55)]:
        passive(ref,-3.45,y,'L')
    passive('C10',1.24,6.82,'L')
    passive('R6',-.85,6.82,'L')
    passive('R8',3.98,9.12,'D')
    passive('R9',6.52,9.12,'D')
    passive('R1',-17.5,-7.5)
    passive('C23',1.5,-8.92,'L')
    passive('C24',-1.92,-5.4,'L')
    passive('C25',-3.89,-6.4,'U',True)
    passive('R26',-3.17,-4.51)
    passive('R27',-3.17,-3.67)
    passive('R28',-1.93,-6.53,'R')
    passive('C31',4.05,-4.66)
    passive('C32',5.92,-6.18,'D')
    passive('C33',3.8,-8.45)
    passive('C34',8.85,10.64)
    passive('C35',10.80,11.28,'D')
    for i,(x,y) in enumerate(((5.15,6.85),(5.1,8.91),(7.09,6.85)),42):
        passive(f'R{i}',x,y,'U')

    return lines, pads, components
