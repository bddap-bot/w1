"""TPS259470A. TI RPW0010A land and stencil drawings 4225183/A."""
from math import cos, sin, pi

from schematic import uid


def front_end(put, passive):
    # Through the LCD, pin 1 faces the reset switch and USB port.
    # Bound L lands with rectangles for collision and routing checks.
    left = [(-.90,y,w,h) for y,w,h in [(-.875,.60,.65),(-.225,.60,.25),
                                       (.225,.60,.25),(.875,.60,.65)]]
    put('U3','RPW0010A',(2.1,2.1),left+[(x,0,.30,2.40) for x in (-.25,.25)]
        +[(-x,-y,w,h) for x,y,w,h in left])
    for ref,y in [('R12',6.48),('R13',8.12),('R15',9.94)]:
        passive(ref,-17.96,y,'U')
    put('R16','R_0402_Narrow',(.5,1),[(0,s*.51,.52,.54) for s in (-1,1)],
        (-14.59,7.90),radius=.25,rotation=90)
    passive('C12',-14.49,9.65,'U')
    # TDK 0603 reflow. PA/PB/PC all in the 0.60–0.80 mm range.
    for ref,x,y,sign in [('C11',-16.58,6.12,1),('C43',-16.20,10.10,-1)]:
        put(ref,'C_0603_Input',(1.6,.8),[(s*sign*.65,0,.60,.8) for s in (-1,1)],
            (x,y),radius=.25,rotation=0 if sign>0 else 180)
    passive('R17',-15.15,6.125,'D')
    # KEMET T527, case I. G/Z/X/Y = 1.30/3.70/1.20/1.20 mm.
    # Use the maximum body for clearance. Positive terminal toward R17.
    put('C13','T527_I',(1.8,3.4),[(0,1.25,1.2,1.2),(0,-1.25,1.2,1.2)],
        (-15.12,3.14))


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
