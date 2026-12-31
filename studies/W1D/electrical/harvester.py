"""AEM13920 and solar boost. Rear assembly viewed through the display."""
from itertools import product

from schematic import uid


# e-peas DS-AEM13920 v2.5, §14.6. Mirrored so U4.1 is at upper right.
VIA_GRID = tuple(product((-1.1,0,1.1), repeat=2))
# Remove internal planes under SWBOOST1 including the inductor terminal.
PVSW_BOUNDS = (-8.96, 4.90, -5.97, 6.85)
# §13.1. Limit capacitance at TH_REF from U4.40 through R19.1.
TH_REF_BOUNDS = (-9.62, 7.98, -8.88, 9.68)


def harvester(put):
    row = [1.80-.40*i for i in range(10)]
    lands = [(2.425,v,.85,.25) for v in row] + [(v,-2.425,.25,.85) for v in row]
    lands += [(-2.425,-v,.85,.25) for v in row] + [(-v,2.425,.25,.85) for v in row]
    put('U4','AEM13920_QFN40',(5,5),lands+[(0,0,3.60,3.60)],radius=.40,
        names=tuple(str(i) for i in range(1,41))+('EP',))
    # Taiyo Yuden LSQPB2016: two .60 lands, 1.00 gap and 1.80 width.
    put('L2','LSQPB2016',(1.6,2.0),[(0,.80,1.8,.60),(0,-.80,1.8,.60)])
    # Murata GRM reflow table 2, ±.20 envelopes. Check the largest bodies.
    put('C14','C_GRM18',(1.8,1.0),[(s*.70,0,.70,.90) for s in (-1,1)],
        (-6.54,7.90),radius=.25)
    put('C16','C_GRM18',(1.0,1.8),[(0,s*.70,.90,.70) for s in (-1,1)],
        (-7.34,3.72),radius=.25,rotation=90)
    # GRM18 X7R as at C1. VINT lands directly on pin 28's approach.
    put('C15','C_GRM18_X7R',(1.,1.8),[(0,s*.775,.90,.75) for s in (1,-1)],
        (-14.37,6.325),radius=.25,rotation=-90)
    # Same 0603 reel and reflow pattern as C43. C14 sits closer to U4.
    put('C45','C_0603_Input',(1.7,.9),[(s*.65,0,.60,.7) for s in (-1,1)],
        (-6.95,9.05),radius=.25)
    # Panasonic ERA2A. Maximum body, 0.52 gap, 1.52 outer span.
    put('R18','ERA2A_PMIC',(.6,1.1),[(0,s*.51,.52,.50) for s in (-1,1)],
        (-13.76,9.58),radius=.25,rotation=90)
    put('R19','ERA2A_PMIC',(1.1,.6),[(s*.51,0,.50,.52) for s in (1,-1)],
        (-9.80,9.34),radius=.25,rotation=180)


def paddle(label):
    # Mask over the via rows. Use separate aperture pads to keep the stencil
    # within the mask openings. Require a fabricator tenting review.
    yield (f'(pad "EP" smd rect (at 0 0)(size 3.6 3.6)(layers "B.Cu"){label}'
           f'(uuid "{uid("pad/U4/EP")}"))')
    for layer,margin in [('B.Mask',.18),('B.Paste',.20)]:
        strips = [(-1.80,-1.1-margin),(-1.1+margin,-margin),
                  (margin,1.1-margin),(1.1+margin,1.80)]
        for i,((a,b),(c,d)) in enumerate(product(strips,repeat=2)):
            yield (f'(pad "" smd rect (at {(a+b)/2:.4f} {(c+d)/2:.4f})'
                   f'(size {b-a:.4f} {d-c:.4f})(layers "{layer}")'
                   f'(uuid "{uid(f"U4/{layer}/{i}")}"))')


def vias(parts,xy):
    side,x,y,*_ = parts['U4']
    assert (side,x,y) == ('B',-10.90,6.06)
    for i,(u,v) in enumerate(VIA_GRID):
        yield (f'(via (at {xy(x+u,y+v)})(size .5)(drill .25)(layers "F.Cu" "B.Cu")'
               f'(net "GND")(uuid "{uid("via/U4/"+str(i))}"))')


# Fixed short copper for the dense QFN escape. STO continues at C16 and
# the panel connects from the opposite face of the PV via.
HOLES = [('GND',-10.10,2.03), ('GND',-9.00,2.10),
         ('PV',-8.4,8.5), ('VIN5',-10.09,2.67), ('VIN5',-14.14,4.37),
         ('IMAX',-13.46,3.32), ('IMAX',-13.24,8.58),
         ('GND',-14.37,6.325)]
TRACKS = [
    ('GND','B',.15,(-10.75,2.43),(-10.60,2.43),(-10.20,2.03),(-10.10,2.03)),
    ('GND','B',.15,(-8.26,2.43),(-8.67,2.43),(-9.00,2.10)),
    ('PV','B',.16,(-8.475,7.46),(-7.91,7.46),(-7.82,7.55),(-7.82,8.10),(-8.22,8.50),(-8.40,8.50)),
    ('PVBUF','B',.22,(-8.475,7.06),(-7.75,7.06),(-7.54,6.85),(-6.85,6.85)),
    ('PVBUF','B',.34,(-7.24,6.85),(-7.24,7.90)),
    ('PVSW','B',.15,(-8.475,6.66),(-8.097,6.66),(-7.35,5.913)),
    ('PVSW','B',.40,(-7.35,5.913),(-6.89,5.453),(-6.89,5.34)),
    ('GND','B',.22,(-8.475,4.26),(-7.50,4.26),(-7.34,4.42)),
    ('STO','B',.18,(-9.90,3.635),(-9.90,3.20),(-9.63,2.95)),
    ('STO','B',.22,(-9.63,2.95),(-7.41,2.95),(-7.34,3.02)),
    ('TH_REF','B',.15,(-9.10,8.485),(-9.10,9.15),(-9.29,9.34)),
    ('NTC','B',.15,(-9.90,8.485),(-9.90,8.93),(-10.31,9.34)),
    ('VINT','B',.22,(-13.325,7.06),(-14.37,7.06)),
    ('VIN5','B',.20,(-10.70,3.635),(-10.70,3.21),(-10.16,2.67),(-10.09,2.67)),
    ('VIN5','F',.36,(-10.09,2.67),(-13.69,2.67),(-14.14,3.12),(-14.14,4.37)),
    ('VIN5','B',.36,(-14.14,4.37),(-14.46,4.69),(-15.36,4.69),(-15.36,5.43)),
    ('IMAX','B',.15,(-11.10,3.635),(-11.10,3.08),(-11.22,2.96),
        (-13.10,2.96),(-13.46,3.32)),
    ('IMAX','F',.15,(-13.46,3.32),(-13.46,7.80),(-13.24,8.02),(-13.24,8.58)),
    ('IMAX','B',.15,(-13.24,8.58),(-13.24,8.80),(-13.51,9.07),(-13.76,9.07)),
    # Parallel PVBUF return. Offset C45 west to clear the IR control via.
    ('PVBUF','B',.30,(-7.24,7.90),(-7.24,8.20),(-7.60,8.56),(-7.60,9.05)),
    ('GND','B',.30,(-5.84,7.90),(-6.30,8.36),(-6.30,9.05)),
    # Tented return via at the midpoint of the 0.80 mm land gap.
    ('GND','B',.22,(-14.37,5.55),(-14.37,6.325)),
]


def internal(pad):
    return (pad.ref in ('U4','L2','C15','C45') or (pad.ref,pad.pin)==('R19','1') or pad.net in ('VIN5','IMAX','VINT','PVBUF')
            or (pad.ref in ('C2','C4','C16') and pad.pin=='2'))


def obstacles():
    # Fixed tracks and via annuli. Use conservative rectangular bounds.
    for net,x,y in HOLES:
        if (x,y) == (-14.37,6.325):
            continue  # C15 return belongs to the detailed fanout
        for layer in range(3):
            launch = net=='PV' and layer==1
            yield net if launch else '-',layer,x,y,.01,.01,.455,.63
    for net,face,width,*points in TRACKS:
        # Keep the global routing masks aligned with the coarse launches.
        # The C45 bridge and C15 local return are added in the detail pass.
        if points[0] in ((-7.24,7.90),(-5.84,7.90),(-14.37,5.55)):
            continue
        if net == 'VINT':
            points = [points[0],(-13.96,7.06),(-14.27,6.75),(-14.27,6.60)]
        if net == 'VIN5' and points[0] == (-14.14,4.37):
            points[-2:] = [(-15.15,4.69),(-15.15,5.615)]
        for (x,y),(a,b) in zip(points,points[1:]):
            # Stop at C16's pad edge. Its STO terminal remains routable.
            if net=='STO':
                if x >= -7.79:
                    continue
                a = min(a,-7.79)
            # Stop at R19.2, where the lead to the pack thermistor starts.
            if net=='NTC' and a < -10.04:
                assert (x,y,a,b)==(-9.90,8.93,-10.31,9.34)
                a,b=-10.04,9.07
            yield '-',int(face=='F'),(x+a)/2,(y+b)/2,abs(a-x)+width,abs(b-y)+width,.205,.38


def copper(pads,xy):
    for i,(net,x,y) in enumerate(HOLES):
        yield (f'(via (at {xy(x,y)})(size .5)(drill .25)(layers "F.Cu" "B.Cu")'
               f'(net "{net}")(uuid "{uid("via/U4/ext/"+str(i))}"))')
    traces = TRACKS.copy()
    # Ground straps and pin 36 connect directly to the grounded paddle.
    for p in pads:
        if p.ref=='U4' and p.net=='GND' and p.pin!='EP':
            x,y=p.x,p.y
            if p.w>p.h:
                x += .75 if x < -10.90 else -.75
            else:
                y += .75 if y < 6.06 else -.75
            if p.pin=='20':
                bends = [(-12.70,4.03),(-12.50,y)]
            elif p.pin=='30':
                bends = [(-12.90,7.86),(x,7.66)]
            else:
                bends = [(x,y)]
            traces.append(('GND','B',.20,(p.x,p.y),*bends))
    for i,(net,face,width,*points) in enumerate(traces):
        for j,(a,b) in enumerate(zip(points,points[1:])):
            key = uid(f'harvester/{i}/{j}')
            yield (f'(segment (start {xy(*a)})(end {xy(*b)})(width {width})(layer "{face}.Cu")'
                   f'(net "{net}")(uuid "{key}"))')
