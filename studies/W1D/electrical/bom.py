"""Report candidate parts and actual footprint coverage. No ordering or centroid files."""
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import json
from math import dist, isclose
import re

from design import OUT, design
from markings import TARGETS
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
        assert fields(footprint, 'at') == [['80.200000','100.500000']]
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
        assert side == 'rear' and name == 'W1D:DPY0002A'
        for pad in fields(footprint, 'pad'):
            assert pad[1:3] == ['smd','roundrect']
            assert fields(pad, 'layers') == [['B.Cu','B.Mask','B.Paste']]
            assert fields(pad, 'size') == [['0.5','0.3']]
            assert fields(pad, 'at')[0][:2] == ['0', {'1':'0.35','2':'-0.35'}[pad[0]]]
            assert fields(pad, 'solder_mask_margin') == [['0.07']]


def pair(element, key):
    (values,) = fields(element,key)
    a,b = map(float,values)
    return a,b


def verify_pack(name, side, footprint):
    """Check JST SUH top-entry copper and circuit order in local KiCad axes."""
    assert side == 'rear' and name == 'W1D:BM03B_SURS_TF'
    assert pair(footprint,'at') == (115.35,103.45)
    expected = {
        ('1',-.85,.80,1.10,.50), ('2',-.85,0,1.10,.50), ('3',-.85,-.80,1.10,.50),
        ('',.55,2.10,1.70,1.20), ('',.55,-2.10,1.70,1.20),
    }
    for pad in fields(footprint,'pad'):
        assert pad[1:3] == ['smd','rect']
        assert fields(pad,'layers') == [['B.Cu','B.Mask','B.Paste']]
        expected.remove((pad[0],*pair(pad,'at'),*pair(pad,'size')))
    assert not expected


def verify_fet(footprint):
    """Nexperia SOT883B fig. 2. Local coordinates viewed through the LCD."""
    assert footprint[1]=='W1D:SOT883B' and fields(footprint,'layer')==[['B.Cu']]
    angle = fields(footprint,'at')[0][2:]
    assert angle in ([], ['180'])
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
    # T527 case I. The positive end must be on VIN5 toward twelve.
    cap, = [f for f in footprints(board) if f[1]=='W1D:T527_I']
    assert fields(cap,'layer')==[['B.Cu']] and len(fields(cap,'at')[0])==2
    assert {(p[0],pair(p,'at'),pair(p,'size'),fields(p,'net')[0][0]) for p in fields(cap,'pad')}=={
        ('1',(0,-1.25),(1.2,1.2),'VIN5'), ('2',(0,1.25),(1.2,1.2),'GND')}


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
    # Murata, GRM reflow table 2. Check both the land dimensions and gap.
    for ref,series,angle,gap,length,width in [('C14',18,0,.70,.70,.90),('C15',15,-90,.50,.45,.60),
                                               ('C16',18,90,.70,.70,.90)]:
        cap, = [f for f in footprints(board) if ['Reference',ref] in [p[:2] for p in fields(f,'property')]]
        assert cap[1]==f'W1D:C_GRM{series}' and fields(cap,'layer')==[['B.Cu']]
        for pad in fields(cap,'pad'):
            x,y,*rotation = fields(pad,'at')[0]
            assert float(y)==0 and int((rotation or [0])[0])==angle
            assert round(float(x)*{'1':-2,'2':2}[pad[0]]-length,5)==gap
            assert pair(pad,'size')==(length,width)


# KiCad local coordinates, mm. Check the first pad at -offset for every orientation.
# Panasonic 1005 (0402) examples. Half pitch, land length and width in mm.
ERJ_LANDS = {'W1D:R_0402': (.51,.50,.55), 'W1D:R_0402_CC': (.475,.45,.46)}
ERJ2RK = {
    '100R':'1000', '169R':'1690', '680R':'6800', '1k':'1001', '2k2':'2201',
    '5k1':'5101', '10k':'1002', '13k3':'1332', '100k':'1003', '133k':'1333', '1M':'1004',
}

TWO_PAD = {
    **dict.fromkeys(('R21','R22','R23','R24','R25'), ('TNPW0402',.475,.55,.60)),
    **dict.fromkeys(('R12','R13','R15','R16'), ('ERA2A',.475,.45,.46)),
    **dict.fromkeys(('C11','C43'), ('C_0603_Input',.65,.60,.70)),
    **dict.fromkeys(('C22','C44'), ('C1005_X7R',.4,.4,.55)),
    'C12': ('C_GRM15_C0G',.4,.4,.55),
}
ERA2A = {'R12':'3162','R13':'2491','R15':'1002','R16':'6491'}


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
            verify_fet(footprint)
        if ref == 'BZ1':
            # PUI drawing p. 3. KiCad Y toward six. Two lands with a 5.80 gap.
            assert side=='rear' and name=='W1D:SMTB_0940_T_3V_R'
            assert pair(footprint,'at')==(119.20,88.80)
            for pad in fields(footprint,'pad'):
                assert pad[1:3]==['smd','rect']
                assert pair(pad,'at')==(0,{'1':3.95,'2':-3.95}[pad[0]])
                assert pair(pad,'size')==(4.4,2.1) and fields(pad,'layers')==[['B.Cu','B.Mask','B.Paste']]
        if ref == 'J3':
            verify_pack(name, side, footprint)
        if ref in ('C3','C4'):
            assert side=='rear' and name=='W1D:C_0402_Xtal'
            for pad in fields(footprint,'pad'):
                assert pair(pad,'at')==(0,{'1':.45,'2':-.45}[pad[0]])
                assert pair(pad,'size')==(.48,.44)
        if ref == 'U11':
            # LPS22HB package bottom view rotated clockwise through the display.
            # In the KiCad file +Y points to six o'clock.
            centers = [(.25,.7625),(-.25,.7625),(-.7625,.5),(-.7625,0),(-.7625,-.5),
                       (-.25,-.7625),(.25,-.7625),(.7625,-.5),(.7625,0),(.7625,.5)]
            assert side=='rear' and name=='W1D:HLGA10_2x2'
            for pad in fields(footprint,'pad'):
                x,y = pair(pad,'at')
                assert (x,y)==centers[int(pad[0])-1]
                assert pair(pad,'size')==((.35,.375) if abs(y)>.5 else (.375,.35))
        # U3 divider, switched divider, high-power and narrow patterns
        # retain their own package and qualification requirements.
        erj = ref.startswith('R') and ref not in TWO_PAD and ref not in ('R17','R18','R19')
        assert (name in ERJ_LANDS) == erj, ref
        if erj:
            assert (name=='W1D:R_0402_CC') == (ref=='R10'), ref
            rect, = fields(footprint, 'fp_rect')
            assert pair(rect,'start')==(-.525,-.275) and pair(rect,'end')==(.525,.275)
            assert len(fields(footprint,'pad'))==2
            for pad in fields(footprint,'pad'):
                assert pad[1:3]==['smd','roundrect'] and fields(pad,'roundrect_rratio')==[['0.25']]
        if erj or ref in TWO_PAD:
            if erj:
                offset,w,h = ERJ_LANDS[name]
            else:
                kind,offset,w,h = TWO_PAD[ref]
                assert name == 'W1D:'+kind
            assert side == 'rear'
            angle = fields(footprint,'at')[0][2:]
            for pad in fields(footprint,'pad'):
                x,y,*rotation = fields(pad,'at')[0]
                assert rotation == angle and float(y)==0
                assert float(x) == {'1':-offset, '2':offset}[pad[0]]
                assert pair(pad,'size')==(w,h) and fields(pad,'layers')==[['B.Cu','B.Mask','B.Paste']]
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
        precision = '0.1%' if ref in (*ERA2A, 'R23', 'R24') else '1%'
        assert '%' not in value or value.endswith(' '+precision), ref
        if package in ERJ_LANDS:
            assert precision=='1%'
            code = ERJ2RK[value.split()[0]]
            precision += f' / ERJ2RKF{code}X candidate / 100 ppm/K / 100 mW at 70 C'
        if ref in (*ERA2A,'R23','R24'):
            precision += ' / 25 ppm/K maximum'
        if ref in ERA2A:
            precision += f' / ERA2AEB{ERA2A[ref]}X candidate'
        if ref in ('R14','R16','R25'):
            precision += ' / 2% total error including drift'
        if ref=='R14':
            precision += ' / life drift remains unqualified'
        if ref=='R17':
            precision += ' / CRCW06032R49FKEAHP candidate / 330 mW at 70 C'
        if ref in ('R38','R39'):
            precision += ' / at least 100 mW before derating'
        return 'resistor', value.split()[0], precision+' / check working voltage, dissipation and pulse limits'
    if ref.startswith('C'):
        if ref in ('C5', 'C6'):
            return 'tuning TBD', value, 'C0G matched pair / select after measuring mounted NFC coil'
        if ref == 'C12':
            spec = 'C0G / 50 V / 5% / GRM1555C1H392JE01D candidate'
        elif ref in ('C26', 'C40'):
            spec = 'C0G / 16 V or higher / 5% target / confirm timing'
        elif ref == 'C22':
            spec = 'X7R / 50 V / 10% / C1005X7R1H102K050BA candidate'
        elif ref in ('C17','C44'):
            spec = 'X7R / 10 V / 10% / C1005X7R1A224K050BB candidate'
        elif ref == 'C18':
            spec = 'X7R / 16 V / 10% / C1005X7R1C104K050BC candidate'
        elif ref in ('C3','C4'):
            spec = 'C0G / 50 V / 5% / GRM1555C1H130JA01D candidate'
        elif ref in ('C7', 'C37'):
            spec = 'C0G / 10 V or higher / 5% target / check available package'
        elif ref in ('C14','C15','C16'):
            mpn = {'C14':'GRM188R61A226ME15D','C15':'GRM155R60J106ME44D','C16':'GRM188R60J476ME15D'}
            rating = '10 V' if ref=='C14' else '6.3 V'
            spec = f'X5R / {rating} / 20% / {mpn[ref]} candidate'
        elif ref in ('C20','C21'):
            spec = 'X5R or X7R / 10 V target / verify combined bias and temperature curves'
        elif ref in ('C11', 'C43'):
            spec = 'X5R / 16 V / 10% / C1608X5R1C475K080AC candidate'
        elif ref == 'C13':
            spec = 'polymer / 47 µF ±20% / 10 V / positive pin 1 / T527I476M010ATE200'
        else:
            spec = 'X7R / 10 V or higher / 10% target / check DC bias, age and temperature'
        return 'capacitor', value.split()[0], spec
    if ref in ('L2', 'L3'):
        return 'inductor', value, 'check saturation, RMS current, DCR and height'
    if ref == 'Y1':
        return 'crystal TBD', value, 'verify load, ESR, tolerance and startup'
    if 'TBD' in value:
        return 'selection TBD', value, value+' / select device and verify pin mapping'
    return 'design ID', value, 'confirm exact ordering code, package, polarity and lifecycle'


NOTES = {
    'C3 C4': '13 pF trial only. Check crystal load and parasitics.',
    'C7': 'DISP edges within 50 ns at J1.',
    'C8 C9': 'Separate LCD supply bypasses. Check derating at 3 V.',
    'C11': 'Total exposed VBUS capacitance 1–10 µF.',
    'C12': 'Verify eFuse slew with downstream load.',
    'C13': 'At least 22 µF effective at 5V_IN. Check RC with R17 tolerance.',
    'C17': 'Require more than 100 nF effective over the STO operating range.',
    'U5': 'PL33 active-low push-pull. Check release delay, pack sag and repeated starts.',
    'C18': 'Confirm reset delay across temperature and leakage.',
    'C19': 'C2012X7R1A106K125AC candidate. Verify at least 5 µF effective at maximum STO.',
    'C20': 'C2012X5R1A476M125AC candidate. Verify 33 µF effective with C21. Check rail.txt.',
    'C21': 'C3216X5R1A107M160AC candidate. Check clearance to TP1, leakage and startup with C20.',
    'C26 C40': 'Check ramp and sensor inrush on both gates.',
    'C37': 'C3216C0G1H104J160AA candidate. Verify height, solder and vibration.',
    'C43': 'Low ESR, above 1 µF effective on VSAFE before R17.',
    'C14': 'Verify ≥3.3 µF effective on BUFSRC1 and ripple <10% of target voltage.',
    'C15': 'Verify ≥5 µF effective on VINT including cold start.',
    'C16': 'Verify ≥5 µF effective on STO including highest charging voltage.',
    'L2': 'LSQPB201616T330K candidate. Verify ≥9.9 µH effective, 135 mA peak and 10 MHz operation.',
    'L3': 'DFE201612E-2R2M=P2 candidate. Require ≥2 A saturation. Verify hot inductance and fault peak.',
    'U6': 'TPS63900DSKR candidate. Verify EP grounding, paste, startup and thermal margin.',
    'R20': 'CFG3 to ground. Use ≤200 ppm per K. Verify total RMS error below 3% and ≤10 pF at CFG3.',
    'R6 R7': 'Check idle consumption and reset logic levels.',
    'R12 R13 R15': 'Review OVLO thresholds and startup transient.',
    'U17': 'Latch-off TPS2553DRVR-1 only. Verify 3–11 ms fault response, reverse current and replug.',
    'R14': 'Set U17 current limit with 133 kΩ. Check total error after ageing.',
    'C44': 'Require at least 100 nF effective at the U17 input across VSAFE.',
    'R17': 'Confirm 0603 HP pulse and thermal margins under sustained faults and capacitor discharge.',
    'R18': 'Set charging current only after pack qualification.',
    'R19': 'Match actual thermistor and check temperature cutoffs.',
    'SW1 SW2 SW3 SW4': 'Verify both paired contacts, button travel, solder strength and debounce.',
    'Q1 Q2': 'Verify body diode orientation, leakage and gate turn-off over temperature.',
    'R21 R22': 'Hold both gates off at reset and through collapse of V3.',
    'R23 R24': '30 kΩ over 2 kΩ. Check STO/16 ratio, ADC loading and acquisition timing.',
    'C22 R25': 'Check AIN4 discharge, gate feedthrough and backfeeding with V3 absent.',
    'Q3 Q4': 'Check gate drive, standby leakage and stencil registration.',
    'Q5 Q6': 'Validate sensor bus isolation, logic levels and rise time.',
    'U12': 'Verify 0x10, optical centre, crosstalk and local supply droop.',
    'U16': 'Check shielding, exposed paddle and bypass against receiver drawing.',
    'D1 D2 D3': 'Verify cathode, optical axis, stencil and clearance to case window.',
    'R38 R39': 'Check LED current and optical output across rail limits.',
    'J1': 'Verify latch access, contact order and reduced paste.',
    'J2': 'Six contacts and four SMT shell joints. Check coplanarity, wetting and mechanical load.',
    'TVS1 TVS2 TVS3': 'Pin 1 IO. 5.5 V standoff. Verify orientation and transient clamp performance.',
    'J3': 'Factory lead SUHR-03V-S and 3 SSUH-003T-P0.15 crimps. Verify pin 1 positive, 2 NTC, 3 negative.',
    'L1': 'Check mounted impedance beside strap and pouch.',
    'PV1': 'Positive at twelve. No stencil. Confirm separate local attachment and joint inspection.',
    'M1': 'Confirm inlet, annular pad, H1 alignment and stencil.',
    'BZ1': 'Check upper sound hole toward caseback, vent, reflow and MSL 4 handling.',
    'R45': 'Verify 4 kHz SPL, pin current, high drive mode and stuck DC on BZ1.',
    'U1': 'Verify land pattern, RF clearance and oscillator.',
    'U3': 'TPS259470ARPWR reel. Check corner stencil, VBUS transient, ILIM and turn-off time.',
    'U4': 'Qualify both input profiles with protected cell.',
}


def natural(ref):
    match = re.fullmatch(r'([A-Z]+)(\d+)', ref)
    return match[1], int(match[2])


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
        spec = requirements(ref, parts[ref]['value'], package)
        groups[(*spec, package)].append(ref)

    bom, audit = [], []
    for i, ((kind, label, target, package), members) in enumerate(groups.items(), 1):
        group = f'G{i:03d}'
        bom.append([group, len(members), ' '.join(members), kind, label, package, target])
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
                             'Draft footprint', 'Proposed criteria only'], bom)
    write('placement-audit.csv', ['Reference', 'Design entry', 'Group', 'Status', 'Side',
                                  'Draft footprint', 'CAD reservation', 'Nets', 'Specific checks'],
          sorted(audit, key=lambda row: natural(row[0])))
    print(f'{len(bom)} review groups / {len(refs)} component positions / '
          f'{len(refs & actual.keys())} draft footprints. '
          'No procurement or placement approval.')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    report(OUT)
