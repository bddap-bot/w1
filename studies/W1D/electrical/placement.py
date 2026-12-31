"""Draft D2 footprint geometry in front-view CAD coordinates, millimetres."""
from dataclasses import dataclass

from efuse import front_end, terminal, switch_paddle
from buck import converter, exposed_pad
from drivers import drivers
from harvester import harvester, paddle
from microphone import annulus, microphone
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
    package: str = ''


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


def sideled(pin, label, dx, dy):
    """CUW Y3SH.B2 pp. 14–15. Local KiCad Y points away from the lens."""
    # Copper overall span 4.30, inner gap 2.30, shoulders 3.10.
    # Inset the entire contour 0.05 for paste, including the inside corners.
    inward = 1 if dx < 0 else -1
    def polygon(x, y, inset):
        a,b = .50-inset, .35-inset
        c,d = .10+inset, -.05+inset
        points = [(-a,b),(a,b),(a,-b),(c,-b),(c,d),(-a,d)]
        return ''.join(f'(xy {x+inward*u:.4f} {y+v:.4f})' for u,v in points)

    # Anchor inside the wide leg.
    return (f'(pad "{pin}" smd custom (at {dx} {-dy})(size .08 .08)'
            f'(layers "B.Cu" "B.Mask"){label}(uuid "{uid("pad/D3/"+pin)}")'
            '(options (clearance outline)(anchor rect))'
            f'(primitives (gr_poly (pts {polygon(0,0,0)})(width 0)(fill yes))))'
            f'(fp_poly (pts {polygon(dx,-dy,.05)})(stroke (width 0)(type default))'
            f'(fill yes)(layer "B.Paste")(uuid "{uid("paste/D3/"+pin)}"))')


def lands(design, xy):
    """Geometry only. All pad assignments are read from the circuit."""
    positions = design['cad_reservations']
    pads, components = [], {}

    def put(ref, package, size, coordinates, at=None, side='B', radius=0,
            *, names=(), mask=0, paste_inset=(), rotation=0):
        if at is None:
            p = positions[ref]
            assert p['side'] == ('front' if side == 'F' else 'rear')
            at = p['center_mm']
            assert all(a <= b for a,b in zip(size, p['span_mm']))
        x,y = at
        part = design['parts'][ref]
        assert ref not in components
        components[ref] = (side, x, y, *size)
        # Router and clearance checks use absolute axes. KiCad stores local
        # positions but absolute pad rotations. Use a single land pattern per part.
        assert rotation in (0,90,-90,180)
        angle = f' {rotation}' if rotation else ''
        body = [f'(footprint "W1D:{package}" (layer "{side}.Cu")(locked yes)'
                f'(uuid "{uid("board/"+ref)}")(at {xy(x,y)}{angle})(path "/{uid(ref)}")']
        for key, value in [('Reference',ref),('Value',part['value'])]:
            body.append(f'(property "{key}" "{value}" (at 0 0)(layer "{side}.Fab")(hide yes)'
                        f'(effects (font (size .5 .5))) (uuid "{uid(ref+key)}"))')
        a,b = [round(v/2,6) for v in size]
        if abs(rotation) == 90:
            a,b = b,a
        body.append(f'(attr smd)(fp_rect (start {-a} {-b})(end {a} {b})(stroke (width .05)'
                    f'(type default))(fill no)(layer "{side}.Fab")(uuid "{uid(ref+"/body")}"))')
        assert len(coordinates) == len(part['nets']) + (2 if ref in ('J1','J3') else 0)
        if names:
            assert len(names) == len(coordinates) and set(names) == set(part['nets'])
        if paste_inset:
            assert len(paste_inset) == len(coordinates) and ref not in ('J1','D3')
        margin = f'(solder_mask_margin {mask})' if mask else ''
        for index, (dx,dy,w,h) in enumerate(coordinates,1):
            number = names[index-1] if names else str(index)
            if ref in ('J1','J3') and index > len(part['nets']):
                number = ''
            dx,dy = round(dx,6),round(dy,6)
            net = part['nets'][number] if number else '-'
            pads.append(Pad(ref, number, net, round(x+dx,6), round(y+dy,6), w,h, side, package))
            if abs(rotation) == 90:
                dx,dy = (dy,-dx) if rotation == 90 else (-dy,dx)
                w,h = h,w
                assert not paste_inset
            elif rotation == 180:
                dx,dy = -dx,-dy
            label = f'(net "{net}")' if net != '-' else ''
            if ref == 'U3':
                body.append(terminal(number,dx,dy,w,h,label))
                continue
            if ref == 'U17' and number == 'EP':
                assert (side,dx,dy,w,h,net,rotation) == ('B',0,0,1,1.6,'GND',-90)
                body.extend(switch_paddle(label))
                continue
            if ref == 'U4' and number == 'EP':
                assert (side,dx,dy,w,h,net) == ('B',0,0,3.6,3.6,'GND')
                body.extend(paddle(label))
                continue
            if ref == 'U6' and number == 'EP':
                assert (dx,dy,w,h,side,rotation) == (0,0,2,1.2,'B',0)
                body.extend(exposed_pad(label))
                continue
            if ref == 'M1' and number == '3':
                body.extend(annulus(dx,dy,label))
                continue
            if ref == 'D3':
                assert side == 'B' and (abs(dx),w,h) == (1.65,1,.7)
                body.append(sideled(number, label, dx, dy))
                continue
            shape = 'roundrect' if radius else 'rect'
            rounded = f'(roundrect_rratio {radius})' if radius else ''
            # PV1 is fitted separately after ordinary SMT reflow.
            paste = '' if ref == 'PV1' else f'"{side}.Paste"'
            if paste_inset or (ref == 'J1' and number):
                # Hirose offsets its reduced stencil aperture toward the toes.
                u,v = paste_inset[index-1] if paste_inset else (.075,.025)
                px = dx if paste_inset else dx-.075
                assert 0 <= 2*u < w and 0 <= 2*v < h
                paste = ''
                body.append(f'(pad "" smd rect (at {px:.6f} {-dy}{angle})(size {w-2*u:.6f} {h-2*v:.6f})'
                            f'(layers "{side}.Paste")(uuid "{uid("paste/"+ref+number)}"))')
            body.append(f'(pad "{number}" smd {shape} (at {dx} {-dy}{angle})(size {w} {h})'
                        f'(layers "{side}.Cu" "{side}.Mask" {paste}){rounded}{margin}{label}'
                        f'(uuid "{uid("pad/"+ref+"/"+str(index))}"))')
        lines.append(''.join(body)+')')

    def passive(ref, x=None, y=None, direction='R', large=False, side='B'):
        # The direction runs from pad 1 to pad 2.
        assert (x is None) == (y is None)
        if ref.startswith('R'):
            # Half pitch, land size, then maximum body in the board plane.
            assert not large
            if ref=='R14':
                package = 'CPF0402'
                d,w,h,a,b = .50,.50,.55,1.05,.55
            elif ref=='R20':
                package = 'ERA2A_PMIC'
                d,w,h,a,b = .51,.50,.52,1.1,.6
            else:
                package = 'R_0402'
                d,w,h,a,b = .51,.50,.55,1.05,.55
        elif large:
            assert ref in ('C1','C25','C28')
            # GRM18 ±0.2 mm bodies. Gap 0.80, land 0.75 × 0.90.
            package = 'C_GRM18_X7R'
            d,w,h,a,b = .775,.75,.90,1.80,1.00
        else:
            assert ref.startswith('C')
            package = 'C1005'
            d,w,h,a,b = .45,.45,.55,1.05,.55
        u,v = {'R':(1,0),'L':(-1,0),'U':(0,1),'D':(0,-1)}[direction]
        if v:
            w,h,a,b = h,w,b,a
        put(ref, package, (a,b),
            [(k*u*d,k*v*d,w,h) for k in (-1,1)],
            None if x is None else (x,y),side=side,radius=.25,
            rotation={'R':0,'L':180,'U':90,'D':-90}[direction])

    def buffer(ref, at=None):
        # Keep a single DCK0005A land pattern across the two faces.
        row = [(-1.1,-.65),(-1.1,0),(-1.1,.65),(1.1,.65),(1.1,-.65)]
        if ref=='U2':
            put(ref,'DCK0005A',(2.40,2.15),[(x,y,.95,.4) for x,y in row],at,radius=.125)
        else:
            assert ref=='U13'
            put(ref,'DCK0005A',(2.15,2.40),[(y,x,.4,.95) for x,y in row],
                side='F',radius=.125,rotation=90)

    lines = []
    put('U1','MDBT50Q_1MV2',(10.7,15.7),raytac())
    # Rear Hirose contact 1 toward six accepts Sharp VSSA (terminal 10).
    put('J1','FH34SRJ_10',(3.8,7.15),
        [(-1.15, -.5*4.5+.5*i, .8,.3) for i in range(10)]
        + [(1.35, s*3.25,.8,.4) for s in (-1,1)])
    # GCT USB4135 A2, p.1. Flip the rear mounting pattern into LCD view.
    # The six lands end 0.13 inward of the adjacent 1.35 mm shell toes.
    assert positions['J2']['center_mm'] == [-19.85,-.50]
    put('J2','USB4135_GF_A',(6.9,8.94),
        [(3.035,sign*y,1.2,w) for y,w in ((2.75,.8),(1.52,.76),(.50,.7)) for sign in (-1,1)] +
        [(x,sign*5.125,w,1.8) for x,w in ((-.60,1.5),(2.98,1.35)) for sign in (-1,1)],
        names=('B12','A12','B9','A9','A5','B5','SH1','SH2','SH3','SH4'))
    # TI 4212149/B and 4217903/A. Pin 1 IO. Allow the maximum DPL
    # outline and center the parts between J2 copper and the radio.
    for i,y,sign in [(1,-2.50,-1), (2,-1.20,1), (3,.10,-1)]:
        put(f'TVS{i}','DPL0002',(.35,.65),
            [(0,-sign*.22,.25,.28),(0,sign*.22,.25,.28)], (-15.85,y),
            mask=.025, rotation=180 if sign<0 else 0)
    # Compact ERJ2R lands beside J2. Gap 0.50, total span 1.40.
    put('R10','R_0402_CC',(1.05,.55),[(s*.475,0,.45,.46) for s in (1,-1)],
        (-18.76,-5.415),radius=.25,rotation=180)
    passive('R11',-18.78,4.80,'L')
    # JST SUH p.1, top entry. Signal tails toward the flex slot, two
    # unconnected solder tabs toward three o'clock. Pin 1 toward six.
    put('J3','BM04B_SURS_TF',(2.2,5.4),
        [(-.85,y,1.10,.50) for y in (-1.20,-.40,.40,1.20)] +
        [(.55,y,1.70,1.20) for y in (-2.50,2.50)])
    put('L1','AANI_CH_0029',(3.2,2.5),[(s*1.25,0,1.5,2) for s in (1,-1)])
    put('D4','APHF1608LSEEQBDZGKC',(.8,1.6),
        [(x,y,.4,.5) for x,y in [(-.35,-.65),(.35,-.65),(.35,.65),(-.35,.65)]], side='F')
    # KXOB25-05X3F p. 3. Orient the marked positive end toward twelve.
    # Each 2 mm contact gets the 0.60 mm exposed toe from fit.py.
    put('PV1','KXOB25_05X3F',(8,23),
        [(0,dy,7.4,2.6) for dy in (10.8,-10.8)], side='F',names=('POS','NEG'))
    # NDKX01-00010-002 p. 4. Unpolarized crystal, 0.60 gap, 1.60 span.
    put('Y1','NX1610SA',(1.7,1.1),[(-.55,0,.5,1),(.55,0,.5,1)])
    buffer('U2',(1.80,5.800))
    # LIS3DH fig. 12 and TN0018 §3.7. Expand each terminal 50 µm per side.
    put('U7','LGA16_3x3',(3.15,3.15),
        [(1.225,1-.5*i,.45,.35) for i in range(5)] +
        [(.5-.5*i,-1.225,.35,.45) for i in range(3)] +
        [(-1.225,-1+.5*i,.45,.35) for i in range(5)] +
        [(-.5+.5*i,1.225,.35,.45) for i in range(3)], radius=.25, paste_inset=[(.026,.026)]*16)
    put('U10','LGA12_2x2',(2.10,2.10),
        [(.7625,.75-.5*i,.375,.35) for i in range(4)] +
        [(.25-.5*i,-.7625,.35,.375) for i in range(2)] +
        [(-.7625,-.75+.5*i,.375,.35) for i in range(4)] +
        [(-.25+.5*i,.7625,.35,.375) for i in range(2)], paste_inset=[(.026,.026)]*12)
    # LPS22HB fig. 23, TN0018 §3.7. Add 0.10 to 0.275 x 0.25 terminals.
    # Rotate the barometer clockwise to escape between TP7 and the IR LED.
    barometer = ([(.7625,.25-.5*i,.375,.35) for i in range(2)] +
                 [(.5-.5*i,-.7625,.35,.375) for i in range(3)] +
                 [(-.7625,-.25+.5*i,.375,.35) for i in range(2)] +
                 [(-.5+.5*i,.7625,.35,.375) for i in range(3)])
    put('U11','HLGA10_2x2',(2.10,2.10),[(y,-x,h,w) for x,y,w,h in barometer],
        radius=.25,paste_inset=[(.026,.026)]*10)

    passive('C1',-6.25,1.94,'R',True)
    passive('C2',-8.26,1.95,'U')
    # GRM1555C1H130JA01-01A Table 2. Gap .46, length .44, width .48.
    for ref,x in [('C3',-13.77),('C4',-10.74)]:
        put(ref,'C_0402_Xtal',(.55,1.05),[(0,s*.45,.48,.44) for s in (-1,1)],(x,1.95),radius=.25)
    for i,y in enumerate((12.78,13.73),5):
        passive('C'+str(i),-14.14,y)
    for ref,y in [('R53',2.55),('R54',1.65),('R5',.75),('R7',-.15),
                  ('C7',-1.05),('C8',-1.95),('C9',-2.85)]:
        passive(ref,-3.45,y,'L')
    passive('C10',2.65,4.0,'L')
    passive('R6',.80,7.605,'L')
    passive('R8',3.98,9.12,'D')
    passive('R9',6.52,9.12,'D')
    passive('R1',-17.46,6.005)
    # Panasonic ANCTB21E EVQP7J, straight terminals without bosses.
    # The inner row 1/1′ carries the active-low signal and 2/2′ is ground.
    # Mirrored through the board, pin 1 faces twelve on the right buttons.
    for i in range(1,5):
        sign = -1 if i == 1 else 1
        ref = f'SW{i}'
        assert positions[ref]['center_mm'][0] == (-19.87 if i == 1 else 21.87)
        put(ref,'EVQP7J01P',(2.9,3.5),
            [(sign*x,sign*y,1.05,1.4) for x in (-.725,.725) for y in (1.8,-1.8)],
            names=('1','1p','2','2p'), rotation=180 if i == 1 else 0)
    passive('R2',-14.635,9.65,'U')
    passive('R3',15.52,-.160,'L')
    passive('R4',19.35,-9.64,'L')
    # PUI SMTB-0940-T-3V-R p. 3. Rear top view rotated 90° CCW.
    # Drawing left at six, drawing right at twelve. Unpolarized land numbering.
    put('BZ1','SMTB_0940_T_3V_R',(9.30,9.30),[(0,y,4.4,2.1) for y in (-3.95,3.95)])
    passive('R45',19.35,0)
    passive('R46',19.35,1.45,'L')
    passive('R47',19.35,-2.35,'D')
    passive('R48',19.35,-8.15,'U')
    passive('C23',1.5,-8.92,'L')
    passive('C24',-1.92,-5.4,'L')
    passive('C25',-3.89,-6.4,'U',True)
    passive('R26',-3.17,-4.51)
    passive('R27',-3.17,-3.67)
    passive('R28',-1.93,-6.53,'R')
    passive('C31',4.05,-4.66)
    passive('C32',5.79,-6.18,'D')
    passive('C33',4.05,-8.10,'L')
    passive('C34',9.45,12.56)
    passive('C35',10.80,13.10,'D')
    for i,(x,y) in enumerate(((5.15,6.85),(5.1,8.91),(7.09,6.85)),42):
        passive(f'R{i}',x,y,'U')

    # View through LCD, optics aimed at twelve. K is left in all three
    # drawings after transforming to this view. Keep the actual terminal names.
    # VEMD2023SLX01 p. 4. Leads centred 1.60 - .85/2 from the package back.
    put('D1','VEMD2023SLX01',(3.8,2.55),
        [(x,-.10,.9,1.2) for x in (-1.65,1.65)], names=('K','A'))
    # VSMY14940 pp. 5–6. Centre lands on the substrate, excluding its lens.
    put('D2','VSMY14940',(3,1.1),
        [(x,0,.9,1.4) for x in (-1.35,1.35)], names=('K','A'))
    # CUW Y3SH.B2 underside rotated CCW. Centre the .70 deep land on
    # the nominal lead extending from .07 to .72 from the package back.
    put('D3','CUW_Y3SH_B2',(3.8,1),
        [(x,-.105,1,.7) for x in (-1.65,1.65)], names=('K','A'))
    drivers(put, passive, buffer)
    # VEML3328 figs. 8–9, top view rotated 90° CCW to bring VDD to C36.
    # Assume .40 toes on both ends. Follow the .60 inner dimension on
    # pin 3 for its longer terminal, despite the symmetric pad illustration.
    put('U12','VEML3328',(1.25,2),
        [(-.35,-.95,.35,.90),(.35,-.95,.35,.90),
         (.35,.90,.35,1),(-.35,.95,.35,.90)], side='F')
    passive('C36', side='F')
    harvester(put)
    microphone(put)
    # TI DBV0005A, rear viewed through the glass. RUN at upper left.
    put('U5','DBV0005A',(3.05,3),
        [(x,y,.6,1.1) for x,y in [(-.95,1.3),(0,1.3),(.95,1.3),(.95,-1.3),(-.95,-1.3)]],
        rotation=90,radius=1/12)
    for ref in ('C17','C18'):
        put(ref,'C1005_X7R',(1.05,.55),[(x,0,.4,.55) for x in (-.4,.4)],radius=.125)
    converter(put,passive)
    front_end(put, passive)
    return lines, pads, components
