"""TPS259474L. TI RPW0010A land and stencil drawings 4225183/A."""
from math import cos, sin, pi

from schematic import uid


def front_end(put, passive):
    # Through the LCD, pin 1 faces the lower-left board corner.
    # Bound L lands with rectangles for collision and routing checks.
    left = [(-.90,y,w,h) for y,w,h in [(-.875,.60,.65),(-.225,.60,.25),
                                       (.225,.60,.25),(.875,.60,.65)]]
    put('U3','RPW0010A',(2.1,2.1),left+[(x,0,.30,2.40) for x in (-.25,.25)]
        +[(-x,-y,w,h) for x,y,w,h in left])
    # Panasonic ERA2A. Maximum body and a/b/c = .50/1.40/.46 lands.
    put('R12','ERA2A',(1.1,.6),[(s*.475,0,.45,.46) for s in (1,-1)],
        (-17.95,-10.585),radius=.125,rotation=180)
    for ref,x,y,sign in [('R13',-19.39,-10.04,1), ('R15',-19.39,-8.445,1),
                         ('R16',-15.8,-10.04,-1)]:
        put(ref,'ERA2A',(.6,1.1),[(0,s*sign*.475,.46,.45) for s in (-1,1)],
            (x,y),radius=.125,rotation=90*sign)
    put('C12','C_GRM15_C0G',(.6,1.1),[(0,s*.4,.55,.4) for s in (1,-1)],
        (-16.04,-8.335),radius=.25,rotation=-90)
    # TDK C1608 standard maximum bodies. PA/PB/PC all in the 0.60–0.80 mm range.
    for ref,x,sign in [('C11',-19.36,-1),('C43',-16.77,1)]:
        put(ref,'C_0603_Input',(1.7,.9),[(s*sign*.65,0,.60,.7) for s in (-1,1)],
            (x,-7.128),radius=.25,rotation=0 if sign>0 else 180)
    # TPS2553-1. DRV0006A/D underside, OUT at lower right through the LCD.
    put('U17','DRV0006',(2.1,2.1),
        [(t*s*.65,-s*.975,.30,.45) for s in (1,-1) for t in (1,0,-1)]
        + [(0,0,1.6,1)],radius=1/6,mask=.035,rotation=-90,
        names=('1','2','3','4','5','6','EP'))
    put('C44','C1005_X7R',(1.05,.55),[(x,0,.4,.55) for x in (-.4,.4)],
        (-15.92,10.13),radius=.125)
    passive('R14',-17.41,6.80,'L')
    put('R17','R_0603_HP',(.95,1.7),[(0,s*.75,1,.75) for s in (1,-1)],(-15.54,6.175),radius=.10,rotation=-90)
    # T520 case A, KEMET table 2, density C. Positive end toward R17.
    put('C13','T520_A',(1.8,3.4),[(0,1.20,1.13,1.42),(0,-1.20,1.13,1.42)])


def switch_paddle(label):
    # No open via in pad. TI 4222173/D stencil windows, 0.125 mm example.
    yield (f'(pad "EP" smd roundrect (at 0 0 -90)(size 1 1.6)(layers "B.Cu" "B.Mask")'
           f'(solder_mask_margin .035)(roundrect_rratio .05){label}(uuid "{uid("pad/U17/EP")}"))')
    for y in (-.45,.45):
        yield (f'(pad "" smd roundrect (at 0 {y} -90)(size 1 .7)(layers "B.Paste")'
               f'(roundrect_rratio .071428571)(uuid "{uid(f"paste/U17/{y}")}"))')


def corner(sx,sy,ox,oy,paste):
    # Round the outer and re-entrant corners with R.05 quarter arcs.
    a = .825 if paste else .85
    arcs = [(.65,.60,2,1),(1.15,.60,3,1),(1.15,a-.05,0,1),
            (a+.05,a+.05,3,-1),(a-.05,1.15,0,1),(.65,1.15,1,1)]
    points = []
    for x,y,start,direction in arcs:
        for step in range(5):
            theta = (start+direction*step/4)*pi/2
            u,v = sx*(x+.05*cos(theta))-ox, sy*(y+.05*sin(theta))-oy
            points.append(f'(xy {u:.6f} {v:.6f})')
    return ''.join(points)


def terminal(pin,dx,dy,w,h,label):
    key = uid('pad/U3/'+pin)
    if pin in ('1','4','7','10'):
        sx,sy = (1 if dx>0 else -1), (1 if dy<0 else -1)
        y = sy*.70
        return (f'(pad "{pin}" smd custom (at {dx} {y})(size .08 .08)'
                f'(layers "B.Cu" "B.Mask")(solder_mask_margin .035){label}(uuid "{key}")'
                '(options (clearance outline)(anchor rect))'
                f'(primitives (gr_poly (pts {corner(sx,sy,dx,y,False)})(width 0)(fill yes))))'
                f'(fp_poly (pts {corner(sx,sy,0,0,True)})(stroke (width 0)(type default))'
                f'(fill yes)(layer "B.Paste")(uuid "{uid("paste/U3/"+pin)}"))')
    split = pin in ('5','6')
    paste = '' if split else '"B.Paste"'
    pad = (f'(pad "{pin}" smd roundrect (at {dx} {-dy})(size {w} {h})'
           f'(layers "B.Cu" "B.Mask" {paste})(roundrect_rratio {.05/min(w,h):.9f})'
           f'(solder_mask_margin .035){label}(uuid "{key}"))')
    if split:
        for y in (-.63,.63):
            pad += (f'(pad "" smd roundrect (at {dx} {y})(size .28 1.06)'
                    f'(layers "B.Paste")(roundrect_rratio .178571429)'
                    f'(uuid "{uid(f"paste/U3/{pin}/{y}")}"))')
    return pad


# Fixed launches on the two local islands. One front trace carries
# VSAFE between the two stages, avoiding the USB shell solder pads.
HOLES = [('VSAFE',-18.12,-6.37), ('VSAFE',-18.24,9.16), ('GND',-15.73,8.48)]
TRACKS = [
    ('VBUS','B',.18,(-16.815,-2.02),(-17.25,-2.02),(-17.78,-2.55),(-17.78,-5.69),
        (-17.98,-5.89),(-18.45,-5.89),(-18.71,-6.15),(-18.71,-7.128)),
    ('VBUS','B',.18,(-18.71,-7.128),(-18.23,-7.128),(-17.97,-7.388),(-17.97,-8.93)),
    ('VBUS','B',.16,(-17.97,-8.93),(-17.97,-10.24),(-17.65,-10.56),(-17.49,-10.56)),
    ('UV','B',.16,(-18.62,-9.805),(-18.62,-10.35),(-18.41,-10.56)),
    ('UV','B',.16,(-18.41,-10.56),(-19.33,-10.56),(-19.39,-10.50)),
    ('OV','B',.16,(-18.62,-9.155),(-19.14,-9.155),(-19.39,-8.905),(-19.39,-9.58)),
    ('ILIM','B',.16,(-16.82,-9.155),(-16.38,-9.155),(-15.955,-9.58),(-15.8,-9.58)),
    ('DVDT','B',.16,(-16.82,-8.055),(-16.16,-8.055),(-16.04,-7.935)),
    ('VSAFE','B',.22,(-17.47,-8.93),(-17.47,-7.178),(-17.42,-7.128)),
    ('VSAFE','B',.22,(-17.42,-7.128),(-18.12,-6.428),(-18.12,-6.37)),
    ('VSAFE','F',.30,(-18.12,-6.37),(-18.12,4.80),(-18.87,5.55),(-18.87,8.53),(-18.24,9.16)),
    ('VSAFE','B',.18,(-18.24,9.16),(-17.965,9.16),(-17.67,9.455),
        (-17.67,9.87),(-17.41,10.13),(-16.32,10.13),(-16.32,9.505),(-16.37,9.455)),
    ('GND','B',.25,(-17.02,9.455),(-17.02,8.48),(-15.73,8.48)),
    ('GND','B',.22,(-15.52,10.13),(-15.52,8.69),(-15.73,8.48)),
    ('ISET','B',.16,(-17.02,7.505),(-17.02,6.92),(-16.90,6.80)),
    ('VLIM','B',.22,(-16.37,7.505),(-16.120,7.505),(-15.54,6.925)),
]


def internal(pad):
    return (pad.net in ('ISET','VLIM','VSAFE','ILIM','DVDT','UV','OV')
            or pad.ref in ('U17','C44')
            or (pad.net=='VBUS' and pad.ref in ('U3','C11','R12')))


def obstacles():
    for _,x,y in HOLES:
        for layer in range(3):
            yield '-',layer,x,y,.01,.01,.455,.63
    for net,face,width,*points in TRACKS:
        if net == 'VLIM':
            # Coarse corridor to R17. The fixed breakout lands farther west.
            points[1:] = [(-15.765,7.505),(-15.28,7.02)]
        # Include the full approach to the R16 toe as a routing obstacle.
        if net=='ILIM':
            assert points[-1] == (-15.80,-9.58)
            points[-1] = (-15.72,-9.58)
        for (x,y),(a,b) in zip(points,points[1:]):
            if net=='VBUS' and y==-2.02:
                continue
            yield '-',int(face=='F'),(x+a)/2,(y+b)/2,abs(a-x)+width,abs(b-y)+width,.205,.38


def copper(xy):
    for i,(net,x,y) in enumerate(HOLES):
        yield (f'(via (at {xy(x,y)})(size .5)(drill .25)(layers "F.Cu" "B.Cu")'
               f'(net "{net}")(uuid "{uid("via/charge/"+str(i))}"))')
    for i,(net,face,width,*points) in enumerate(TRACKS):
        for j,(a,b) in enumerate(zip(points,points[1:])):
            key = uid(f'charge/{i}/{j}')
            yield (f'(segment (start {xy(*a)})(end {xy(*b)})(width {width})(layer "{face}.Cu")'
                   f'(net "{net}")(uuid "{key}"))')
