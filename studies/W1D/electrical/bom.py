"""Report candidate parts and actual footprint coverage. No ordering or centroid files."""
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import json
from math import dist, isclose, pi
import re

from design import OUT, design
from markings import TARGETS
import passives
from schematic import uid

CONTACTS = {f'TP{i}' for i in range(1, 15)}
FIDUCIALS = {f'FID{s}{i}' for s, points in TARGETS.items() for i in range(1, len(points)+1)}
BOARD_ONLY = FIDUCIALS | {'H1'}


def read_board(text):
    """Read only the generator's KiCad dialect, before any editor reformatting."""
    stack = [[]]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^()\s"]+', text):
        if token == '(':
            stack.append([])
        elif token == ')':
            expr = stack.pop()
            stack[-1].append(expr)
        else:
            stack[-1].append(json.loads(token) if token.startswith('"') else token)
    assert len(stack) == len(stack[0]) == 1 and stack[0][0][0] == 'kicad_pcb'
    return stack[0][0]


def footprints(board):
    return [node for node in board if node[0] == 'footprint']


def fields(expr, key):
    return [item[1:] for item in expr if isinstance(item, list) and item[0] == key]


def verify_usb(ref, name, side, footprint):
    if ref == 'J2':
        # GCT USB4135 A2 p.1, viewed through the display toward B.Cu.
        # Local KiCad Y is inverted. Reference all toe depths to the lip.
        assert side == 'rear' and name == 'W1D:USB4135_GF_A'
        assert fields(footprint, 'at') == [['80.150000','100.500000']]
        expected = {
            'B12': (6.485, 2.75,1.20,.80), 'A12': (6.485,-2.75,1.20,.80),
            'B9':  (6.485, 1.52,1.20,.76), 'A9':  (6.485,-1.52,1.20,.76),
            'A5':  (6.485,  .50,1.20,.70), 'B5':  (6.485, -.50,1.20,.70),
            'SH1': (2.850,5.125,1.50,1.8), 'SH2': (2.850,-5.125,1.50,1.8),
            'SH3': (6.430,5.125,1.35,1.8), 'SH4': (6.430,-5.125,1.35,1.8),
        }
        for pad in fields(footprint, 'pad'):
            assert pad[1:3] == ['smd', 'rect'] and not fields(pad, 'drill')
            assert fields(pad, 'layers') == [['B.Cu','B.Mask','B.Paste']]
            ((x,y),) = fields(pad, 'at')
            ((w,h),) = fields(pad, 'size')
            assert (round(float(x)+3.45,4),float(y),float(w),float(h)) == expected.pop(pad[0])
        assert not expected
    if ref in ('TVS1','TVS2','TVS3'):
        # TI 4212149/B maximum package and 4217903/A land and stencil.
        assert side == 'rear' and name == 'W1D:DPL0002'
        body, = fields(footprint,'fp_rect')
        assert pair(body,'start')==(-.175,-.325) and pair(body,'end')==(.175,.325)
        pads = fields(footprint,'pad')
        assert sorted(p[0] for p in pads)==['1','2']
        for pad in pads:
            assert pad[1:3] == ['smd','rect']
            assert fields(pad, 'layers') == [['B.Cu','B.Mask','B.Paste']]
            w,h = pair(pad,'size')
            assert (w,h) == (.25,.28)
            assert list(map(float,fields(pad,'at')[0][:2])) == [0,{'1':.22,'2':-.22}[pad[0]]]
            assert fields(pad, 'solder_mask_margin') == [['0.025']]
            # Screen full-size apertures on 100 µm foil. Do not carry
            # this result over to 125 µm foil or reduced paste openings.
            foil_limit = w*h/(2*(w+h)*.66)
            assert .100 < foil_limit < .101 and .44-h-2*.025 >= .1099


def pair(element, key):
    (values,) = fields(element,key)
    a,b = map(float,values)
    return a,b


def verify_pack(name, side, footprint):
    """Check JST SUH top-entry copper and circuit order in local KiCad axes."""
    assert side == 'rear' and name == 'W1D:BM04B_SURS_TF'
    assert pair(footprint,'at') == (115.35,103.85)
    expected = {
        ('1',-.85,1.20,1.10,.50), ('2',-.85,.40,1.10,.50),
        ('3',-.85,-.40,1.10,.50), ('4',-.85,-1.20,1.10,.50),
        ('',.55,2.50,1.70,1.20), ('',.55,-2.50,1.70,1.20),
    }
    for pad in fields(footprint,'pad'):
        assert pad[1:3] == ['smd','rect']
        assert fields(pad,'layers') == [['B.Cu','B.Mask','B.Paste']]
        expected.remove((pad[0],*pair(pad,'at'),*pair(pad,'size')))
    assert not expected


def verify_load_switch(ref, footprint):
    """TI DBV0006A viewed through the LCD. KiCad Y increases toward six."""
    assert footprint[1]=='W1D:DBV0006A' and fields(footprint,'layer')==[['B.Cu']]
    assert pair(footprint,'at') == {'U8':(115.49,97.90),'U15':(114.25,108.925)}[ref]
    body, = fields(footprint,'fp_rect')
    assert pair(body,'start')==(-1.50,-1.525) and pair(body,'end')==(1.50,1.525)
    nets = {'U8':'V3 GND SENS_EN CT1 SENS SENS','U15':'V3 GND IR_EN CT2 IR3 IR3'}
    xy = [(1.3,-.95),(1.3,0),(1.3,.95),(-1.3,.95),(-1.3,0),(-1.3,-.95)]
    expected = {str(i):item for i,item in enumerate(zip(xy,nets[ref].split(),strict=True),1)}
    for pad in fields(footprint,'pad'):
        position, net = expected.pop(pad[0])
        assert pad[1:3]==['smd','roundrect'] and fields(pad,'net')==[[net]]
        assert pair(pad,'at')==position and pair(pad,'size')==(1.1,.6)
        assert isclose(float(fields(pad,'roundrect_rratio')[0][0])*.6,.05)
        assert fields(pad,'layers')==[['B.Cu','B.Mask','B.Paste']]
    assert not expected


def verify_fet(ref, footprint):
    """Nexperia SOT883B fig. 2. Local coordinates viewed through the LCD."""
    assert footprint[1]=='W1D:SOT883B' and fields(footprint,'layer')==[['B.Cu']]
    angle = fields(footprint,'at')[0][2:]
    assert angle == (['180'] if ref in ('Q2','Q5','Q6') else []), ref
    body, = fields(footprint,'fp_rect')
    assert pair(body,'start')==(-.325,-.525) and pair(body,'end')==(.325,.525)
    metal = {'1':(.225,.35,.25,.4), '2':(-.225,.35,.25,.4), '3':(0,-.35,.7,.4)}
    paste = {(.225,.35,.25,.3), (-.225,.35,.25,.3), (0,-.35,.6,.3)}
    for p in fields(footprint,'pad'):
        x,y,*rotation = fields(p,'at')[0]
        assert rotation == angle and p[1:3]==['smd','rect']
        geometry = float(x),float(y),*pair(p,'size')
        if p[0]:
            assert fields(p,'layers')==[['B.Cu','B.Mask']]
            assert fields(p,'solder_mask_margin')==[['0.05']]
            assert metal.pop(p[0]) == geometry
        else:
            assert fields(p,'layers')==[['B.Paste']]
            paste.remove(geometry)
    assert not metal and not paste


def verify_input(board):
    """Reconstruct RPW0010A in local KiCad axes, pin 1 at the lower left."""
    from shapely.geometry import Polygon, box

    def polygon(item, origin=(0,0)):
        (pts,) = fields(item,'pts')
        shape = Polygon([(float(a)+origin[0],float(b)+origin[1]) for a,b in fields(pts,'xy')])
        assert shape.is_valid
        return shape

    def elbow(sx,sy,edge):
        return box(sx*.6,sy*.55,sx*1.2,sy*edge).union(box(sx*.6,sy*.55,sx*edge,sy*1.2))

    fuse, = [f for f in footprints(board) if f[1]=='W1D:RPW0010A']
    assert fields(fuse,'layer') == [['B.Cu']]
    terminals = fields(fuse,'pad')
    pins = {p[0]:p for p in terminals if p[0]}
    assert len(terminals)==14 and set(pins)==set('1 2 3 4 5 6 7 8 9 10'.split())
    apertures = fields(fuse,'fp_poly')
    assert len(apertures)==4 and all(fields(f,'layer')==[['B.Paste']] for f in apertures)
    for number,(sx,sy) in {'1':(-1,1),'4':(-1,-1),'7':(1,-1),'10':(1,1)}.items():
        pad = pins[number]
        assert pad[1:3]==['smd','custom'] and fields(pad,'layers')==[['B.Cu','B.Mask']]
        primitive, = fields(pad,'primitives')
        outline, = fields(primitive,'gr_poly')
        copper = polygon(outline,pair(pad,'at'))
        paste, = [shape for shape in map(polygon,apertures) if shape.intersects(copper)]
        # Six R.05 corners per L, including the inside corner.
        assert copper.symmetric_difference(elbow(sx,sy,.85)).area < .0036
        assert paste.symmetric_difference(elbow(sx,sy,.825)).area < .0036
        assert paste.difference(copper).area < 1e-8
    for number,(x,y) in {'2':(-.9,.225),'3':(-.9,-.225),'8':(.9,-.225),'9':(.9,.225)}.items():
        p = pins[number]
        assert pair(p,'at')==(x,y) and pair(p,'size')==(.6,.25)
        assert fields(p,'layers')==[['B.Cu','B.Mask','B.Paste']]
    for number,x in [('5',-.25),('6',.25)]:
        p = pins[number]
        assert pair(p,'at')==(x,0) and pair(p,'size')==(.3,2.4)
        assert fields(p,'layers')==[['B.Cu','B.Mask']]
    assert all(float(fields(p,'solder_mask_margin')[0][0])==.035 for p in pins.values())
    assert {(pair(p,'at'), pair(p,'size')) for p in terminals
            if not p[0] and fields(p,'layers')==[['B.Paste']]} == {
                ((x,y),(.28,1.06)) for x in (-.25,.25) for y in (-.63,.63)}
    # TI DRV0006A/D. KiCad's local axes on the back are mirrored.
    # Validate the installed face and the actual rotation as well as pad order.
    switch, = [f for f in footprints(board) if f[1]=='W1D:DRV0006']
    assert fields(switch,'layer')==[['B.Cu']]
    a,b,angle = map(float,fields(switch,'at')[0])
    assert angle==-90
    lands = fields(switch,'pad')
    numbered = {p[0]:p for p in lands if p[0]}
    assert len(lands)==9 and set(numbered)=={'1','2','3','4','5','6','EP'}
    for i,(x,y) in enumerate([(.975,-.65),(.975,0),(.975,.65),
                              (-.975,.65),(-.975,0),(-.975,-.65)],1):
        p = numbered[str(i)]
        assert list(map(float,fields(p,'at')[0]))==[x,y,-90]
        assert pair(p,'size')==(.45,.30)
        assert fields(p,'layers')==[['B.Cu','B.Mask','B.Paste']]
        assert isclose(float(fields(p,'roundrect_rratio')[0][0])*.30,.05)
    ep = numbered['EP']
    assert list(map(float,fields(ep,'at')[0]))==[0,0,-90] and pair(ep,'size')==(1,1.6)
    assert fields(ep,'layers')==[['B.Cu','B.Mask']] and fields(ep,'net')==[['GND']]
    assert all(float(fields(p,'solder_mask_margin')[0][0])==.035 for p in numbered.values())
    assert {(tuple(map(float,fields(p,'at')[0])),pair(p,'size')) for p in lands
            if not p[0] and fields(p,'layers')==[['B.Paste']]}=={
                ((0,-.45,-90),(1,.7)), ((0,.45,-90),(1,.7))}
    for v in fields(board,'via'):
        x,y=pair(v,'at')
        assert abs(x-a)>1.05 or abs(y-b)>.75, 'Via in U17 ground pad'
    # Vishay 20043 p.9. Reflow dimensions for 0603 HP.
    r17, = [f for f in footprints(board) if f[1]=='W1D:R_0603_HP']
    assert fields(r17,'layer')==[['B.Cu']] and fields(r17,'at')[0][2]=='-90'
    assert {(p[0],tuple(map(float,fields(p,'at')[0])),pair(p,'size')) for p in fields(r17,'pad')}=={
        ('1',(-.75,0,-90),(.75,1)), ('2',(.75,0,-90),(.75,1))}
    # T520 case A, density C. The positive end must be on VIN5 toward twelve.
    cap, = [f for f in footprints(board) if f[1]=='W1D:T520_A']
    assert fields(cap,'layer')==[['B.Cu']] and len(fields(cap,'at')[0])==2
    assert {(p[0],pair(p,'at'),pair(p,'size'),fields(p,'net')[0][0]) for p in fields(cap,'pad')}=={
        ('1',(0,-1.2),(1.13,1.42),'VIN5'), ('2',(0,1.2),(1.13,1.42),'GND')}


def verify_supervisor(board):
    """Compare the emitted rear SOT-23 and local MLCCs with the TI and TDK drawings."""
    group = {}
    for fp in footprints(board):
        ref, = [p[1] for p in fields(fp,'property') if p[0]=='Reference']
        if ref in ('U5','C17','C18'):
            assert fields(fp,'layer') == [['B.Cu']]
            group[ref] = fp
    u5 = group['U5']
    assert u5[1] == 'W1D:DBV0005A'
    (at,) = fields(u5,'at')
    x,y,angle = map(float,at)
    assert angle == 90
    # In PCB axes, pads 1–3 are above centre. KiCad stores local X along -Y.
    points = [(-.95,-1.3),(0,-1.3),(.95,-1.3),(.95,1.3),(-.95,1.3)]
    layers = [['B.Cu','B.Mask','B.Paste']]
    pads = fields(u5,'pad')
    assert len(pads)==5
    for p in pads:
        (pos,) = fields(p,'at')
        dx,dy,rotation = map(float,pos)
        assert rotation == angle and (dy,-dx) == points[int(p[0])-1]
        assert pair(p,'size') == (1.1,.6) and fields(p,'layers') == layers
        assert p[1:3] == ['smd','roundrect']
        assert isclose(float(fields(p,'roundrect_rratio')[0][0])*.6,.05)
    for ref,pin in [('C17',2),('C18',5)]:
        cap = group[ref]
        assert cap[1] == 'W1D:C1005_X7R'
        u,v = pair(cap,'at')
        # TDK PA/PB/PC = .40/.40/.55. Require the nearest end to be pin 1.
        for p in fields(cap,'pad'):
            assert fields(p,'layers') == layers and pair(p,'size') == (.4,.55)
            assert pair(p,'at') == ((-.4 if p[0]=='1' else .4),0)
        dx,dy = points[pin-1]
        assert dist((u-.4,v),(x+dx,y+dy)) <= 1.1


def verify_converter(board):
    """Reconstruct U6 and L3 from the emitted KiCad file in rear-layer coordinates."""
    def package(name, ref):
        part, = [fp for fp in footprints(board) if fp[1]=='W1D:'+name]
        assert [p[1] for p in fields(part,'property') if p[0]=='Reference'] == [ref]
        assert fields(part,'layer') == [['B.Cu']]
        return part

    u6 = package('DSK0010A','U6')
    l3 = package('DFE201612E','L3')
    # TI DSK0010A, viewed through the board. KiCad Y points toward six.
    cx,cy = pair(u6,'at')
    pads = fields(u6,'pad')
    assert len(pads)==13
    assert {(pair(p,'at'),pair(p,'size')) for p in pads if not p[0]} == {
        ((-.555,0),(.89,1.13)), ((.555,0),(.89,1.13))}
    assert {p[0] for p in pads} == {'','EP',*map(str,range(1,11))}
    smd = ['B.Cu','B.Mask','B.Paste']
    for p in pads:
        assert p[1:3] == ['smd','roundrect']
        layers, = fields(p,'layers')
        w,h = pair(p,'size')
        radius, = fields(p,'roundrect_rratio')
        assert isclose(float(radius[0])*min(w,h),.05,abs_tol=1e-8)
        if not p[0]:
            assert layers==['B.Paste'] and not fields(p,'net')
        elif p[0]=='EP':
            assert layers==['B.Cu','B.Mask'] and fields(p,'net')==[['GND']]
            assert pair(p,'at')==(0,0) and (w,h)==(2,1.2)
        else:
            i = int(p[0])
            assert layers==smd and (w,h)==(.25,.60)
            assert pair(p,'at') == ((1.5-.5*i,1.15) if i<=5 else (.5*i-4,-1.15))
    # Murata J(E)TE243A-0006-01 p. 5. Switch nodes must stay short on B.Cu.
    x,y = pair(l3,'at')
    assert isclose(x,cx) and y < cy
    lands = fields(l3,'pad')
    assert len(lands)==2 and {p[0] for p in lands}=={'1','2'}
    for p in lands:
        assert p[1:3]==['smd','rect'] and fields(p,'layers')==[smd]
        assert pair(p,'size')==(.8,1.8) and pair(p,'at')==({'1':.8,'2':-.8}[p[0]],0)
    for via in fields(board,'via'):
        assert fields(via,'net') not in ([['LX1']],[['LX2']])
        a,b = pair(via,'at')
        # Keep the ground paddle free of via copper, even for ground vias.
        gap = max(0,abs(a-cx)-1), max(0,abs(b-cy)-.6)
        assert dist(gap,(0,0)) > float(fields(via,'size')[0][0])/2
    for net,sign in [('LX1',1),('LX2',-1)]:
        routes = [s for s in fields(board,'segment') if fields(s,'net')==[[net]]]
        assert routes and all(fields(s,'layer')==[['B.Cu']] and
                              float(fields(s,'width')[0][0])>=.30 for s in routes)
        assert sum(dist(pair(s,'start'),pair(s,'end')) for s in routes) <= 1.60
        ends = Counter(pair(s,k) for s in routes for k in ('start','end'))
        assert {p for p,n in ends.items() if n==1} == {
            (round(cx+sign*.5,6),round(cy-1.15,6)), (round(x+sign*.8,6),y)}


def verify_harvester(board):
    """Check the mirrored QFN, solar coil, paste and mask against the emitted copper."""
    u4, = [f for f in footprints(board) if f[1]=='W1D:AEM13920_QFN40']
    assert fields(u4,'layer') == [['B.Cu']]
    # e-peas fig. 2 and fig. 24. KiCad Y increases toward six.
    holes = {(x,y) for x in (-1.1,0,1.1) for y in (-1.1,0,1.1)}
    cx,cy = pair(u4,'at')
    pending = holes.copy()
    for via in fields(board,'via'):
        x,y = pair(via,'at')
        point = round(x-cx,6),round(y-cy,6)
        if max(map(abs,point)) <= 1.80:
            assert fields(via,'net') == [['GND']] and fields(via,'layers') == [['F.Cu','B.Cu']]
            assert float(fields(via,'drill')[0][0]) == .25 and float(fields(via,'size')[0][0]) == .50
            pending.remove(point)
    assert not pending, pending
    pins = {str(i) for i in range(1,41)} | {'EP'}
    # Independent centre/width pairs on each axis. No opening over a drill.
    windows = {}
    for layer,outer,inner in [('B.Mask',.52,.74),('B.Paste',.50,.70)]:
        strips = [(s*(1.80-outer/2),outer) for s in (-1,1)] + [(s*.55,inner) for s in (-1,1)]
        windows[layer] = {(x,y,w,h) for x,w in strips for y,h in strips}
    for pad in fields(u4,'pad'):
        x,y = pair(pad,'at')
        w,h = pair(pad,'size')
        layers, = fields(pad,'layers')
        if not pad[0]:
            layer, = layers
            assert pad[1:3] == ['smd','rect']
            windows[layer].remove((x,y,w,h))
            for a,b in holes:
                assert max(abs(a-x)-w/2,abs(b-y)-h/2) > .125
            continue
        pins.remove(pad[0])
        if pad[0]=='EP':
            assert (x,y,w,h) == (0,0,3.6,3.6) and layers==['B.Cu']
            assert fields(pad,'net') == [['GND']]
            continue
        side,index = divmod(int(pad[0])-1,10)
        v = round(-1.8+.4*index,2)
        assert (x,y) == [(2.425,v),(-v,2.425),(-2.425,-v),(v,-2.425)][side]
        assert (w,h) == ((.25,.85) if side%2 else (.85,.25))
        assert layers == ['B.Cu','B.Mask','B.Paste']
    assert not pins and not any(windows.values())
    coil, = [f for f in footprints(board) if f[1]=='W1D:LSQPB2016']
    assert fields(coil,'layer') == [['B.Cu']]
    assert {(p[0],pair(p,'at'),pair(p,'size')) for p in fields(coil,'pad')} == {
        ('1',(0,-.80),(1.80,.60)), ('2',(0,.80),(1.80,.60))}
    # C15 has a single ground via centred in its 0.80 mm gap. Read
    # actual pad offsets and sizes, independently of the placement code.
    c15, = [f for f in footprints(board) if ['Reference','C15'] in [p[:2] for p in fields(f,'property')]]
    ((x,y,angle),) = fields(c15, 'at')
    point = float(x), float(y)
    assert angle == '-90' and isclose(point[0]-cx, -3.47) and isclose(point[1]-cy, -.265)
    via, = [v for v in fields(board,'via') if pair(v,'at') == point]
    assert fields(via,'net') == [['GND']] and fields(via,'layers') == [['F.Cu','B.Cu']]
    assert float(fields(via,'drill')[0][0]) == .25
    diameter = float(fields(via,'size')[0][0])
    assert diameter == .50
    for pad in fields(c15, 'pad'):
        dx,dy,*_ = fields(pad,'at')[0]
        assert float(dy) == 0
        assert isclose(abs(float(dx)) - (pair(pad,'size')[0] + diameter)/2, .15)
    # Murata, GRM reflow table 2. Check both the land dimensions and gap.
    for ref,angle in [('C14',0),('C16',90)]:
        cap, = [f for f in footprints(board) if ['Reference',ref] in [p[:2] for p in fields(f,'property')]]
        assert cap[1]=='W1D:C_GRM18' and fields(cap,'layer')==[['B.Cu']]
        for pad in fields(cap,'pad'):
            x,y,*rotation = fields(pad,'at')[0]
            assert float(y)==0 and int((rotation or [0])[0])==angle
            assert round(float(x)*{'1':-2,'2':2}[pad[0]]-.70,5)==.70
            assert pair(pad,'size')==(.70,.90)


# KiCad local coordinates, mm. Check the first pad at -offset for every orientation.
# Panasonic 1005 (0402) examples. Half pitch, land length and width in mm.
ERJ_LANDS = {'W1D:R_0402': (.51,.50,.55), 'W1D:R_0402_CC': (.475,.45,.46)}
ERJ2RK = {
    '100R':'1000', '169R':'1690', '680R':'6800', '1k':'1001', '2k2':'2201',
    '5k1':'5101', '10k':'1002', '100k':'1003', '1M':'1004',
}

TWO_PAD = {
    **dict.fromkeys(('C1','C15','C25','C28'), ('C_GRM18_X7R',.775,.75,.90)),
    **dict.fromkeys('C2 C5 C6 C7 C8 C9 C10 C23 C24 C26 C27 C31 C32 C33 C34 C35 C36 C38 C39 C40 C41 C42'.split(),
                    ('C1005',.45,.45,.55)),
    **dict.fromkeys(('R21','R22','R23','R24','R25'), ('TNPW0402',.475,.55,.60)),
    **dict.fromkeys(('R12','R13','R15','R16'), ('ERA2A',.475,.45,.46)),
    **dict.fromkeys(('R18','R19','R20'), ('ERA2A_PMIC',.51,.50,.52)),
    'R14': ('CPF0402',.50,.50,.55),
    **dict.fromkeys(('C11','C43','C45'), ('C_0603_Input',.65,.60,.70)),
    **dict.fromkeys(('C22','C44'), ('C1005_X7R',.4,.4,.55)),
    'C12': ('C_GRM15_C0G',.4,.4,.55),
}

# Candidates are keyed by reference, schematic value and exact draft package.
# Each entry names an ordering code to investigate. Stock and qualification remain open.
CANDIDATES = {
    # refs : (design value, package, manufacturer, MPN)
    'U1': ('MDBT50Q-1MV2', 'MDBT50Q_1MV2', 'Raytac', 'MD-240A3-007'),
    'L1': ('AANI-CH-0029', 'AANI_CH_0029', 'Abracon', 'AANI-CH-0029-T'),
    'SW1 SW2 SW3 SW4': ('EVQP7J01P', 'EVQP7J01P', 'Panasonic', 'EVQP7J01P'),
    'PV1': ('KXOB25-05X3F', 'KXOB25_05X3F', 'ANYSOLAR', 'KXOB25-05X3F-TB'),
    'U12': ('VEML3328', 'VEML3328', 'Vishay', 'VEML3328'),
    'U16': ('VSOP38338', 'VSOP38338', 'Vishay', 'VSOP38338'),
    'D1': ('VEMD2023SLX01', 'VEMD2023SLX01', 'Vishay', 'VEMD2023SLX01'),
    'D2': ('VSMY14940', 'VSMY14940', 'Vishay', 'VSMY14940'),
    'D4': ('APHF1608LSEEQBDZGKC', 'APHF1608LSEEQBDZGKC', 'Kingbright', 'APHF1608LSEEQBDZGKC'),
    'Q1': ('PMZB220VPE', 'SOT883B', 'Nexperia', 'PMZB220VPEYL'),
    'Q2 Q3 Q4 Q5 Q6': ('PMZB290UNE2', 'SOT883B', 'Nexperia', 'PMZB290UNE2YL'),
    'U7': ('LIS3DHTR', 'LGA16_3x3', 'STMicroelectronics', 'LIS3DHTR'),
    'U10': ('LIS2MDLTR', 'LGA12_2x2', 'STMicroelectronics', 'LIS2MDLTR'),
    'C1 C15 C25': ('10u', 'C_GRM18_X7R', 'Murata', 'GRM188Z71A106KA73D'),
    'C28': ('4u7', 'C_GRM18_X7R', 'Murata', 'GRM188Z71C475KE21D'),
    'C2 C10 C23 C24 C31 C32 C34 C35 C36 C38 C39': ('100n', 'C1005', 'TDK', 'C1005X7R1C104K050BC'),
    'C7': ('560p', 'C1005', 'Murata', 'GRM1555C1H561JA01D'),
    'C8': ('1u VDDA', 'C1005', 'TDK', 'C1005X5R1V105K050BC'),
    'C9': ('1u VDD', 'C1005', 'TDK', 'C1005X5R1V105K050BC'),
    'C27 C41': ('1u', 'C1005', 'TDK', 'C1005X5R1V105K050BC'),
    'C26 C40': ('2n2', 'C1005', 'Murata', 'GRM1555C1H222JA01D'),
    'C33 C42': ('220n', 'C1005', 'TDK', 'C1005X7R1A224K050BB'),
    'R12': ('6k81 0.1%', 'ERA2A', 'Panasonic', 'ERA2AEB6811X'),
    'R13': ('680R 0.1%', 'ERA2A', 'Panasonic', 'ERA2AEB681X'),
    'R14': ('133k', 'CPF0402', 'TE Connectivity', 'CPF0402B133KE1'),
    'R15': ('2k21 0.1%', 'ERA2A', 'Panasonic', 'ERA2AEB2211X'),
    'R16': ('6k49', 'ERA2A', 'Panasonic', 'ERA2AEB6491X'),
    'R17': ('4R3', 'R_0603_HP', 'Vishay', 'CRCW06034R30FKEAHP'),
    'R18': ('1k5', 'ERA2A_PMIC', 'Panasonic', 'ERA2AEB152X'),
    'R19': ('22k6', 'ERA2A_PMIC', 'Panasonic', 'ERA2AEB2262X'),
    'R20': ('13k3', 'ERA2A_PMIC', 'Panasonic', 'ERA2AEB1332X'),
    'R21 R22': ('100k', 'TNPW0402', 'Vishay', 'TNPW0402100KBEED'),
    'R23': ('30k 0.1%', 'TNPW0402', 'Vishay', 'TNPW040230K0BEED'),
    'R24': ('2k 0.1%', 'TNPW0402', 'Vishay', 'TNPW04022K00BEED'),
    'R25': ('10k', 'TNPW0402', 'Vishay', 'TNPW040210K0BEED'),
    'C3 C4': ('13p trial', 'C_0402_Xtal', 'Murata', 'GRM1555C1H130JA01D'),
    'C43 C45': ('2u2 X7R 10V', 'C_0603_Input', 'TDK', 'C1608X7R1A225K080AC'),
    'C11': ('4u7 X5R 16V', 'C_0603_Input', 'TDK', 'C1608X5R1C475K080AC'),
    'C12': ('3n9', 'C_GRM15_C0G', 'Murata', 'GRM1555C1H392JE01D'),
    'C13': ('T520A476M010ATE045', 'T520_A', 'KEMET', 'T520A476M010ATE045'),
    'C14': ('4u7', 'C_GRM18', 'Murata', 'GRM188Z71C475KE21D'),
    'C16': ('47u', 'C_GRM18', 'Murata', 'GRM188R60J476ME15D'),
    'C17 C44': ('220n', 'C1005_X7R', 'TDK', 'C1005X7R1A224K050BB'),
    'C18': ('100n', 'C1005_X7R', 'TDK', 'C1005X7R1C104K050BC'),
    'C19': ('10u', 'C_0805', 'TDK', 'C2012X7R1A106K125AC'),
    'C20': ('47u', 'C_0805', 'TDK', 'C2012X5R1A476M125AC'),
    'C21': ('100u', 'C3216X5R1A107M160AC', 'TDK', 'C3216X5R1A107M160AC'),
    'C22': ('1n', 'C1005_X7R', 'TDK', 'C1005X7R1H102K050BA'),
    'C37': ('100n class I', 'C_1206', 'TDK', 'C3216C0G1H104J160AA'),
    'L2': ('33uH', 'LSQPB2016', 'Taiyo Yuden', 'LSQPB201616T330K'),
    'L3': ('2u2H', 'DFE201612E', 'Murata', 'DFE201612E-2R2M=P2'),
    'TVS1 TVS2 TVS3': ('ESD441DPLR', 'DPL0002', 'Texas Instruments', 'ESD441DPLR'),
    'U2 U13': ('SN74LVC1G17 DCK', 'DCK0005A', 'Texas Instruments', 'SN74LVC1G17DCKR'),
    'U3': ('TPS259474LRPWR', 'RPW0010A', 'Texas Instruments', 'TPS259474LRPWR'),
    'U4': ('10AEM13920J0001', 'AEM13920_QFN40', 'e-peas', '10AEM13920J0001'),
    'U5': ('TPS3840PL33DBVR', 'DBV0005A', 'Texas Instruments', 'TPS3840PL33DBVR'),
    'U6': ('TPS63900DSKR', 'DSK0010A', 'Texas Instruments', 'TPS63900DSKR'),
    'U8 U15': ('TPS22918DBV', 'DBV0006A', 'Texas Instruments', 'TPS22918DBVR'),
    'U11': ('LPS22HBTR', 'HLGA10_2x2', 'STMicroelectronics', 'LPS22HBTR'),
    'U14': ('SN74AUP2G17', 'DCK0006A', 'Texas Instruments', 'SN74AUP2G17DCKR'),
    'U17': ('TPS2553DRVR-1', 'DRV0006', 'Texas Instruments', 'TPS2553DRVR-1'),
    'J1': ('FH34SRJ-10S-0.5SH', 'FH34SRJ_10', 'Hirose', 'FH34SRJ-10S-0.5SH(50)'),
    'J2': ('USB4135-GF-A', 'USB4135_GF_A', 'GCT', 'USB4135-GF-A'),
    'J3': ('BM04B-SURS-TF(LF)(SN)', 'BM04B_SURS_TF', 'JST', 'BM04B-SURS-TF(LF)(SN)'),
    'D3': ('CUW Y3SH.B2', 'CUW_Y3SH_B2', 'ams OSRAM', 'CUW Y3SH.B2-GFJD-5J6T-Z242-Z'),
    'Y1': ('32768Hz 9pF', 'NX1610SA', 'NDK', 'NX1610SA 32.768kHz STD-MUD-3'),
    'BZ1': ('SMTB-0940-T-3V-R', 'SMTB_0940_T_3V_R', 'PUI Audio', 'SMTB-0940-T-3V-R'),
    'M1': ('SPH0641LU4H-1', 'SPH0641LU4H_1', 'Syntiant', 'SPH0641LU4H-1'),
}
BY_REF = {ref: data for keys, data in CANDIDATES.items() for ref in keys.split()}
assert len(BY_REF) == sum(len(keys.split()) for keys in CANDIDATES)


def candidate(ref, value, package):
    """Fail closed on stale assignments. Never infer an order code from a design ID."""
    if ref in BY_REF:
        expected, pattern, manufacturer, mpn = BY_REF[ref]
        assert (value,package) == (expected,'W1D:'+pattern), (ref,value,package)
        return manufacturer, mpn, 'unverified candidate'
    if package in ERJ_LANDS:
        assert ref.startswith('R') and (ref=='R10') == (package=='W1D:R_0402_CC')
        code = ERJ2RK[value.removesuffix(' 1%')]
        return 'Panasonic', f'ERJ2RKF{code}X', 'unverified candidate'
    assert ref in ('C5','C6') and value=='C0G tune' and package=='W1D:C1005', ref
    return '', '', 'unresolved'


def verify_mems(ref, footprint):
    """Reconstruct ST bottom views with +Y towards six o'clock in KiCad."""
    if ref == 'U7':
        # LIS3DH fig. 12. Rows of five terminals at left and right.
        row, length = 1.225, .45
        right = [(row,y) for y in (-1,-.5,0,.5,1)]
        bottom = [(x,row) for x in (.5,0,-.5)]
    elif ref == 'U10':
        # LIS2MDL fig. 10.
        row, length = .7625, .375
        right = [(row,y) for y in (-.75,-.25,.25,.75)]
        bottom = [(x,row) for x in (.25,-.25)]
    else:
        # LPS22HB fig. 23, rotated clockwise through the display.
        row, length = .7625, .375
        right = [(x,row) for x in (.25,-.25)]
        bottom = [(-row,y) for y in (.5,0,-.5)]
    half = right + bottom
    centers = half + [(-x,-y) for x,y in half]
    pads = fields(footprint,'pad')
    copper = {p[0]:p for p in pads if p[0]}
    paste = {pair(p,'at'):p for p in pads if not p[0]}
    assert len(copper)==len(paste)==len(centers) and len(pads)==2*len(centers)
    for pin, center in enumerate(centers,1):
        pad = copper[str(pin)]
        assert pair(pad,'at')==center and fields(pad,'layers')==[['B.Cu','B.Mask']]
        w,h = (length,.35) if abs(center[0])==row else (.35,length)
        assert pair(pad,'size')==(w,h)
        radius = 0 if ref=='U10' else .35*.25
        if radius:
            assert pad[2]=='roundrect' and fields(pad,'roundrect_rratio')==[['0.25']]
        else:
            assert pad[2]=='rect'
        opening = paste[center]
        assert opening[2]=='rect' and fields(opening,'layers')==[['B.Paste']]
        x,y = pair(opening,'size')
        assert isclose(w-x,.052) and isclose(h-y,.052)
        assert .70 <= x*y/(w*h-(4-pi)*radius**2) <= .90


def validate(parts, layout, footprints):
    assert parts == {k: asdict(v) for k, v in design()[1].items()}, 'Stale design.json'
    placed = set(layout['placed'])
    assert Counter(layout['placed']) == Counter(parts.keys()), 'Footprint coverage'
    assert CONTACTS <= placed
    assert layout['land_nets'] == {ref: parts[ref]['nets'] for ref in placed}, 'Stale layout.json'
    actual = {}
    for footprint in footprints:
        name = footprint[1]
        (ref,) = [p[1] for p in fields(footprint, 'property') if p[0] == 'Reference']
        assert ref not in actual, ref
        ((layer,),) = fields(footprint, 'layer')
        side = {'F.Cu':'front', 'B.Cu':'rear'}[layer]
        actual[ref] = (name, side)
        attrs, = fields(footprint, 'attr')
        excluded = ref in CONTACTS | BOARD_ONLY
        assert ('exclude_from_bom' in attrs) == excluded, ref
        assert ('exclude_from_pos_files' in attrs) == excluded, ref
        if ref in BOARD_ONLY:
            assert 'board_only' in attrs
            assert name == ('W1D:MicBore' if ref == 'H1' else 'W1D:Fiducial')
            continue
        assert ref in placed and name.startswith('W1D:'), ref
        assert (name == 'W1D:Contact') == (ref in CONTACTS)
        value, = [p[1] for p in fields(footprint, 'property') if p[0] == 'Value']
        assert value == parts[ref]['value'] and fields(footprint, 'path') == [['/'+uid(ref)]], ref
        verify_usb(ref, name, side, footprint)
        if ref in ('Q1','Q2','Q3','Q4','Q5','Q6'):
            verify_fet(ref, footprint)
        if ref in ('U8','U15'):
            verify_load_switch(ref, footprint)
        if ref == 'BZ1':
            # PUI drawing p. 3. KiCad Y toward six. Two lands with a 5.80 gap.
            assert side=='rear' and name=='W1D:SMTB_0940_T_3V_R'
            assert pair(footprint,'at')==(118.87,88.85)
            for pad in fields(footprint,'pad'):
                assert pad[1:3]==['smd','rect']
                assert pair(pad,'at')==(0,{'1':3.95,'2':-3.95}[pad[0]])
                assert pair(pad,'size')==(4.4,2.1) and fields(pad,'layers')==[['B.Cu','B.Mask','B.Paste']]
        if ref == 'J3':
            verify_pack(name, side, footprint)
        if ref == 'Y1':
            # NDKX01-00010-002 p. 4. Check the emitted pattern independently.
            assert side=='rear' and name=='W1D:NX1610SA'
            assert pair(footprint,'at')==(87.73,97.99)
            body, = fields(footprint,'fp_rect')
            assert pair(body,'start')==(-.85,-.55) and pair(body,'end')==(.85,.55)
            lands = fields(footprint,'pad')
            assert sorted(p[0] for p in lands)==['1','2']
            for pad in lands:
                assert pad[1:3]==['smd','rect']
                assert pair(pad,'at')==({'1':-.55,'2':.55}[pad[0]],0)
                assert pair(pad,'size')==(.50,1.00)
                assert fields(pad,'layers')==[['B.Cu','B.Mask','B.Paste']]
        if ref in ('C3','C4'):
            assert side=='rear' and name=='W1D:C_0402_Xtal'
            for pad in fields(footprint,'pad'):
                assert pair(pad,'at')==(0,{'1':.45,'2':-.45}[pad[0]])
                assert pair(pad,'size')==(.48,.44)
        if ref in ('U7','U10','U11'):
            assert side=='rear'
            verify_mems(ref, footprint)
        erj = ref.startswith('R') and ref not in TWO_PAD and ref != 'R17'
        assert (name in ERJ_LANDS) == erj, ref
        if erj:
            assert (name=='W1D:R_0402_CC') == (ref=='R10'), ref
        if ref.startswith('R') and ref!='R17':
            # Maximum body in local coordinates, including the rotated patterns.
            a,b = (.55,.30) if name in ('W1D:ERA2A','W1D:ERA2A_PMIC') else (.525,.275)
            rect, = fields(footprint, 'fp_rect')
            assert pair(rect,'start')==(-a,-b) and pair(rect,'end')==(a,b), ref
            assert len(fields(footprint,'pad'))==2
            for pad in fields(footprint,'pad'):
                if name=='W1D:TNPW0402':
                    assert pad[1:3]==['smd','rect']
                else:
                    radius = '0.125' if name=='W1D:ERA2A' else '0.25'
                    assert pad[1:3]==['smd','roundrect'] and fields(pad,'roundrect_rratio')==[[radius]]
        if erj or ref in TWO_PAD:
            if erj:
                offset,w,h = ERJ_LANDS[name]
            else:
                kind,offset,w,h = TWO_PAD[ref]
                assert name == 'W1D:'+kind
            front = {'C36','C38','C39','R31','R32','R33','R34','R37'}
            assert side == ('front' if ref in front else 'rear')
            if name in ('W1D:C1005','W1D:C_GRM18_X7R'):
                a,b = (.525,.275) if name == 'W1D:C1005' else (.90,.50)
                rect, = fields(footprint, 'fp_rect')
                assert pair(rect,'start')==(-a,-b) and pair(rect,'end')==(a,b), ref
                assert len(fields(footprint,'pad'))==2
            angle = fields(footprint,'at')[0][2:]
            for pad in fields(footprint,'pad'):
                x,y,*rotation = fields(pad,'at')[0]
                assert rotation == angle and float(y)==0
                assert float(x) == {'1':-offset, '2':offset}[pad[0]]
                layers = [layer[0]+suffix for suffix in ('.Cu','.Mask','.Paste')]
                assert pair(pad,'size')==(w,h) and fields(pad,'layers')==[layers], ref
        nets = {}
        if ref == 'PV1':
            assert side == 'front' and name == 'W1D:KXOB25_05X3F'
            assert len(fields(footprint, 'pad')) == 2
        for pad in fields(footprint, 'pad'):
            pin = pad[0]
            if ref == 'PV1':
                # KiCad Y increases toward six. Leave both ends off the normal stencil.
                assert fields(pad, 'layers') == [['F.Cu', 'F.Mask']]
                assert fields(pad, 'at') == [['0', {'POS':'-10.8', 'NEG':'10.8'}[pin]]]
                assert fields(pad, 'size') == [['7.4','2.6']]
            links = fields(pad, 'net')
            if not pin:
                assert not links, ref
                continue
            assert pin not in nets, (ref, pin)
            ((net,),) = links or [['-']]
            nets[pin] = net
        assert nets == parts[ref]['nets'], (ref, nets)
    assert actual.keys() == placed | BOARD_ONLY, 'Footprint coverage'
    return actual


def requirements(ref, value, package):
    """Return grouping key. Defaults are design targets, never supplier claims."""
    if ref.startswith('R'):
        precision = '1%' if package in ERJ_LANDS or ref=='R17' else '0.1%'
        assert '%' not in value or value.endswith(' '+precision), ref
        if package in ERJ_LANDS:
            precision += ' / 100 ppm/K / 100 mW at 70 C'
        elif ref=='R17':
            precision += ' / 100 ppm/K / 330 mW at 70 C / verify aged RC and fault heating'
        else:
            ratings = {'W1D:ERA2A':'63 mW at 85 C', 'W1D:ERA2A_PMIC':'63 mW at 85 C',
                       'W1D:CPF0402':'63 mW at 70 C', 'W1D:TNPW0402':'70 mW at 70 C'}
            precision += ' / 25 ppm/K maximum / '+ratings[package]
        if ref in ('R14','R16','R25'):
            precision += ' / 2% total error including drift'
        if ref in ('R38','R39'):
            precision += ' / at least 100 mW before derating'
        return 'resistor', value.split()[0], precision+' / check working voltage, dissipation and pulse limits'
    if ref.startswith('C'):
        if ref in ('C5', 'C6'):
            return 'tuning TBD', value, 'C0G matched pair / select after measuring mounted NFC coil'
        if ref == 'C12':
            spec = 'C0G / 50 V / 5%'
        elif ref in ('C26', 'C40'):
            spec = 'C0G / 50 V / 5% / confirm timing'
        elif ref in ('C8','C9','C27','C41'):
            spec = 'X5R / 35 V / 10% / verify effective capacitance and temperature range'
        elif ref == 'C22':
            spec = 'X7R / 50 V / 10%'
        elif ref in ('C17','C33','C42','C43','C44','C45'):
            spec = 'X7R / 10 V / 10%'
        elif value == '100n':
            spec = 'X7R / 16 V / 10%'
        elif ref in ('C3','C4'):
            spec = 'C0G / 50 V / 5%'
        elif ref=='C7':
            spec = 'C0G / 50 V / 5% / measure DISP ramp'
        elif ref in ('C1','C14','C15','C25','C28'):
            spec = 'X7R (Murata) / '+('16 V' if ref in ('C14','C28') else '10 V')+' / 10% / verify effective capacitance'
        elif ref=='C37':
            spec = 'C0G / 50 V / 5% / check height and vibration'
        elif ref == 'C16':
            spec = 'X5R / 6.3 V / 20%'
        elif ref in ('C20','C21'):
            spec = 'X5R / 10 V / 20% / verify combined bias and temperature curves'
        elif ref == 'C11':
            spec = 'X5R / 16 V / 10%'
        elif ref == 'C13':
            spec = 'polymer / 47 µF ±20% / 10 V / positive pin 1'
        else:
            assert ref == 'C19'
            spec = 'X7R / 10 V / 10% / check DC bias, age and temperature'
        return 'capacitor', value.split()[0], spec
    if ref in ('L2', 'L3'):
        return 'inductor', value, 'check saturation, RMS current, DCR and height'
    if ref == 'Y1':
        return 'crystal', value, 'confirm 9 pF STD-MUD-3, shunt, ESR, drive, startup and installed accuracy'
    if 'TBD' in value:
        return 'selection TBD', value, value+' / select device and verify pin mapping'
    return 'design ID', value, 'confirm exact ordering code, package, polarity and lifecycle'


NOTES = {
    'C3 C4': '13 pF trial only. Check crystal load and parasitics.',
    'C7': 'DISP edges within 50 ns at J1.',
    'C8 C9': 'Separate LCD supply bypasses. Check derating at 3 V.',
    'C33': 'U10 C1 to ground. Verify effective 220 nF, ESR at most 200 mΩ and short return.',
    'C11': 'Total exposed VBUS capacitance 1–10 µF.',
    'C12': 'Verify eFuse slew with downstream load.',
    'C13': 'Positive pad 1 to VIN5 toward twelve. At least 22 µF effective at 5V_IN. Check RC with R17 tolerance.',
    'C17': 'Require more than 100 nF effective over the STO operating range.',
    'U5': 'PL33 active-low push-pull. Check release delay, pack sag and repeated starts.',
    'C18': 'Confirm reset delay across temperature and leakage.',
    'C19': 'Verify at least 5 µF effective at maximum STO.',
    'C20': 'Verify 33 µF effective with C21. Check rail.txt.',
    'C21': 'Check clearance to TP1, leakage and startup with C20.',
    'C26 C40': 'Check ramp and sensor inrush on both gates.',
    'C37': 'Verify height, solder and vibration.',
    'C43': 'Low ESR, above 1 µF effective on VSAFE before R17.',
    'C14': 'Require 3.3–10 µF effective with C45 on BUFSRC1. Check ripple below 10%. Same reel as C28.',
    'C45': 'Parallel to C14. Verify 2.2 µF C43 reel and short return to C14.2.',
    'C15': 'Require ≥5 µF effective on VINT including cold start. Same reel as C1. Check tenting in land gap.',
    'C16': 'Verify ≥5 µF effective on STO including highest charging voltage.',
    'L2': 'Verify ≥9.9 µH effective, 135 mA peak and 10 MHz operation.',
    'L3': 'Require ≥2 A saturation. Verify hot inductance and fault peak.',
    'U6': 'Look for 639. Verify EP grounding, paste, startup and thermal margin.',
    'R20': '13.3 kΩ selects 3.0 V. Keep the R16 reel separate. CFG3 to ground. Use ≤200 ppm per K. Verify total RMS error below 3% and ≤10 pF at CFG3.',
    'R6 R7': 'Check idle consumption and reset logic levels.',
    'R12 R13 R15': 'Review OVLO thresholds and startup transient.',
    'U17': 'Look for CJZ. Hold CHT for review. Latch-off TPS2553DRVR-1 only. Verify 3–11 ms fault response, reverse current and replug.',
    'R16': 'Keep ILIM resistance within both the 2% budget and the TI setting range.',
    'R14': 'Set U17 current limit with 133 kΩ. Check total error after ageing.',
    'C44': 'Require at least 100 nF effective at the U17 input across VSAFE.',
    'R17': 'Confirm 0603 HP pulse and thermal margins under sustained faults and capacitor discharge.',
    'R18': '1.5 kOhm for 33.3 mA nominal. Require pack approval for both charge sources.',
    'R19': 'Pair with isolated 10k B25/50 3950 K sensor curve. Verify both charge cutoffs.',
    'SW1 SW2 SW3 SW4': 'Verify both paired contacts, button travel, solder strength and debounce.',
    'Q1 Q2': 'Verify body diode orientation, leakage and gate turn-off over temperature.',
    'R21 R22': 'Hold both gates off at reset and through collapse of V3.',
    'R23 R24': '30 kΩ over 2 kΩ. Check STO/16 ratio, ADC loading and acquisition timing.',
    'C22 R25': 'Check AIN4 discharge, gate feedthrough and backfeeding with V3 absent.',
    'Q3 Q4': 'Check gate drive, standby leakage and stencil registration.',
    'Q5 Q6': 'Validate sensor bus isolation, logic levels and rise time.',
    'U12': 'Verify 0x10, optical centre, crosstalk and local supply droop.',
    'U16': 'D1 is below the recommended detector area. Check sensitivity, shielding, paddle and bypass.',
    'D1 D2 D3': 'Verify cathode, optical axis, stencil and clearance to case window.',
    'R38 R39': 'Check LED current and optical output across rail limits.',
    'J1': 'Verify latch access, contact order and reduced paste.',
    'J2': 'Six contacts and four SMT shell joints. Check coplanarity, wetting and mechanical load.',
    'TVS1 TVS2 TVS3': 'DPL package, marking E. Pin 1 IO. Verify 0201 placement, 100 µm stencil release and transient clamping.',
    'J3': 'Factory lead SUHR-04V-S and 4 SSUH-003T-P0.15 crimps. Verify isolated NTC 1–3, protected +2/−4.',
    'L1': 'Check mounted impedance beside strap and pouch.',
    'PV1': 'Positive at twelve. No stencil. Confirm separate local attachment and joint inspection.',
    'M1': 'Confirm inlet, annular pad, H1 alignment and stencil.',
    'BZ1': 'Check upper sound hole toward caseback, vent, reflow and MSL 4 handling.',
    'R45': 'Verify 4 kHz SPL, pin current, high drive mode and stuck DC on BZ1.',
    'U1': 'Verify land pattern, RF clearance and oscillator.',
    'U3': 'Look for 2ACH. Hold 2ADH for review. Check latch-off, PG and PGTH, corner stencil, VBUS transient, ILIM and turn-off time.',
    'U4': 'Inspect grounded straps 9–11, 23, 27 and 30. Verify charge profile and NTC inhibition on both inputs with a simulator.',
}


def natural(ref):
    match = re.fullmatch(r'([A-Z]+)(\d+)', ref)
    return match[1], int(match[2])


def verify_power_codes(parts, codes):
    """Check the exported order codes without consulting the candidate table."""
    for ref in ('U3', 'U4', 'U5', 'U6', 'U17'):
        maker = 'e-peas' if ref == 'U4' else 'Texas Instruments'
        assert codes[ref] == (maker, parts[ref]['value']), (ref, codes[ref])
    for ref in ('U8','U15'):
        assert parts[ref]['value'] == 'TPS22918DBV'
        assert codes[ref] == ('Texas Instruments', 'TPS22918DBVR'), (ref, codes[ref])
    for ref in ('Q1','Q2','Q3','Q4','Q5','Q6'):
        device = 'PMZB220VPE' if ref == 'Q1' else 'PMZB290UNE2'
        assert parts[ref]['value'] == device
        assert codes[ref] == ('Nexperia', device+'YL'), (ref, codes[ref])
    # These suffixes select the latch-off variants. A package match is insufficient.
    assert codes['U3'][1] == 'TPS259474LRPWR' and codes['U17'][1] == 'TPS2553DRVR-1'
    assert codes['R14'] == ('TE Connectivity', 'CPF0402B133KE1') and parts['R14']['value'] == '133k'


def check_power_swaps(parts, seen):
    codes = {ref: row[:2] for ref, row in seen.items()}
    verify_power_codes(parts, codes)
    # Inject order-code faults alone. Preserve all schematic and footprint fields.
    faults = [
        {'U8': codes['U5']},
        {'U15': ('Texas Instruments', 'TPS22918DBVT')},
        {'Q1': codes['Q2'], 'Q2': codes['Q1']},
        {'Q5': codes['Q1']},
        {'U17': ('Texas Instruments', 'TPS2553DRVR')},
        {'U3': ('Texas Instruments', 'TPS259474ARPWR')},
        {'U5': ('Texas Instruments', 'TPS3840PL30DBVR')},
        {'R14': ('TE Connectivity', 'CPF0402B113KE1')},
    ]
    for fault in faults:
        try:
            verify_power_codes(parts, codes | fault)
        except AssertionError:
            continue
        raise AssertionError(('Accepted mismatched power part', fault))
    print('Rejected', len(faults), 'power order-code faults')


def verify_candidates(filename, parts, actual):
    """Read the generated file as a downstream reviewer would."""
    pending = parts.keys() - CONTACTS
    assert BY_REF.keys() <= pending
    seen, groups, group_ids = {}, {}, set()
    rc = {}
    with filename.open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            group = row['Group']
            assert re.fullmatch(r'G[0-9]{3}', group) and group not in group_ids, group
            group_ids.add(group)
            members = row['References'].split()
            assert len(members) == int(row['Qty']) > 0
            result = row['Manufacturer'], row['Manufacturer part number'], row['Qualification status']
            for ref in members:
                pending.remove(ref)
                package = actual[ref][0]
                assert row['Draft footprint'] == package
                value = parts[ref]['value']
                fields = row['Type'], row['Value or design ID'], row['Proposed criteria only']
                assert fields == requirements(ref, value, package), ref
                assert result == candidate(ref, value, package), ref
                groups[ref] = group
                seen[ref] = result
                if ref.startswith(('R', 'C')) and result[1]:
                    rc[ref] = (value, package, fields[2], *result[:2])
    assert not pending
    assert seen['C5'] == seen['C6'] == ('', '', 'unresolved')
    assert {ref for ref, row in seen.items() if not row[1]} == {'C5','C6'}
    assert seen['C11'][1] == 'C1608X5R1C475K080AC'
    assert seen['C43'][1] == 'C1608X7R1A225K080AC'
    assert seen['C2'] == seen['C18'] == seen['C36']
    assert seen['C8'] == seen['C9'] == seen['C27'] == seen['C41']
    assert seen['U1'][1] == 'MD-240A3-007'
    assert seen['Y1'] == ('NDK', 'NX1610SA 32.768kHz STD-MUD-3', 'unverified candidate')
    assert seen['C14'] == seen['C28']
    assert seen['C15'] == seen['C1'] and groups['C15'] == groups['C1']
    assert seen['C45'] == seen['C43'] and groups['C45'] == groups['C43']
    assert len(rc) == 94
    passives.audit(rc)
    check_power_swaps(parts, seen)
    assert seen['R17'] == ('Vishay', 'CRCW06034R30FKEAHP', 'unverified candidate')
    assert seen['R10'] == seen['R11'] == ('Panasonic', 'ERJ2RKF5101X', 'unverified candidate')
    assert seen['C17'] == seen['C44'] and seen['C17'] != seen['C18']
    # A package-compatible part can have a different electrical function.
    # Also reject swapped divider arms, drift in a design key and wrong copper.
    for ref, value, package in [('U17','TPS2553DRVR','DRV0006'), ('R23','2k 0.1%','TNPW0402'),
                                ('R16','6k49 1%','ERA2A'), ('R14','133k','R_0402'),
                                ('R13','681R 0.1%','ERA2A'), ('R18','1k2','ERA2A_PMIC'),
                                ('R17','3R6','R_0603_HP'), ('R19','22k','ERA2A_PMIC'),
                                ('C43','4u7 X5R 16V','C_0603_Input'),
                                ('C11','4u7 X5R 16V','C_0603'), ('C28','4u7','C1005'),
                                ('C5','33p','C1005'), ('U1','MDBT50Q-P1MV2','MDBT50Q_1MV2')]:
        try:
            candidate(ref, value, 'W1D:'+package)
        except AssertionError:
            continue
        raise AssertionError(('Accepted stale BOM entry',ref,value,package))
    return groups


def verify_placements(filename, parts, actual, groups, notes):
    """Join the two serialized tables by reference and verify each placement."""
    with filename.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    assert Counter(row['Reference'] for row in rows) == Counter(groups.keys())

    def check(row):
        ref = row['Reference']
        part = parts[ref]
        assert row['Group'] == groups[ref] and row['Design entry'] == part['value'], ref
        assert (row['Draft footprint'], row['Side']) == actual[ref], ref
        assert row['CAD reservation'] == part['cad'] and row['Status'] == 'draft footprint', ref
        assert row['Nets'].split() == sorted(set(part['nets'].values()) - {'-'}), ref
        assert row['Specific checks'] == notes.get(ref, ''), ref

    for row in rows:
        check(row)
    # Identical C11/C43 copper cannot detect a join to the wrong reel.
    sample, = [row for row in rows if row['Reference'] == 'C11']
    for change in ({'Group': groups['C43']}, {'Side': ''}, {'Nets': 'GND VSAFE'}):
        try:
            check(sample | change)
        except AssertionError:
            continue
        raise AssertionError(('Accepted stale placement', change))
    print('Verified BOM group, side, nets and identity for', len(rows), 'placement rows')


def report(folder):
    circuit = json.loads((folder/'design.json').read_text())
    parts = circuit['parts']
    layout = json.loads((folder/'layout.json').read_text())
    board = read_board((folder/'W1D.kicad_pcb').read_text())
    actual = validate(parts, layout, footprints(board))
    verify_input(board)
    verify_supervisor(board)
    verify_converter(board)
    verify_harvester(board)
    for ref, spot in circuit['cad_reservations'].items():
        assert actual[ref][1] == spot['side'], ref
    refs = parts.keys() - CONTACTS
    notes = {ref: note for keys, note in NOTES.items() for ref in keys.split()}
    assert notes.keys() <= refs
    groups = defaultdict(list)
    for ref in sorted(refs, key=natural):
        package, _ = actual[ref]
        value = parts[ref]['value']
        spec = requirements(ref, value, package)
        groups[(*spec, package, candidate(ref, value, package))].append(ref)

    bom, audit = [], []
    for i, ((kind, label, target, package, identity), members) in enumerate(groups.items(), 1):
        group = f'G{i:03d}'
        bom.append([group, len(members), ' '.join(members), kind, label, package, target, *identity])
        for ref in members:
            _, side = actual[ref]
            part = parts[ref]
            note = notes.get(ref, '')
            audit.append([ref, part['value'], group, 'draft footprint', side, package, part['cad'],
                          ' '.join(sorted(set(part['nets'].values())-{'-'})), note])
    assert Counter(r for row in bom for r in row[2].split()) == Counter(refs)
    assert Counter(row[0] for row in audit) == Counter(refs)
    assert sum(row[1] for row in bom) == len(refs)

    def write(filename, header, rows):
        with (folder/filename).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(header)
            writer.writerows(rows)

    write('BOM-review.csv', ['Group', 'Qty', 'References', 'Type', 'Value or design ID',
                             'Draft footprint', 'Proposed criteria only', 'Manufacturer',
                             'Manufacturer part number', 'Qualification status'], bom)
    membership = verify_candidates(folder/'BOM-review.csv', parts, actual)
    write('placement-audit.csv', ['Reference', 'Design entry', 'Group', 'Status', 'Side',
                                  'Draft footprint', 'CAD reservation', 'Nets', 'Specific checks'],
          sorted(audit, key=lambda row: natural(row[0])))
    verify_placements(folder/'placement-audit.csv', parts, actual, membership, notes)
    named = sum(row[1] for row in bom if row[-2])
    print(f'{len(bom)} review groups / {len(refs)} component positions / '
          f'{named} with unverified codes / '
          f'{len(refs & actual.keys())} draft footprints. '
          'No procurement or placement approval.')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    report(OUT)
