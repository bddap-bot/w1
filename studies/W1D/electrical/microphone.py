"""SPH0641LU4H-1 Rev B pp. 9–10. Coordinates in mm viewed through the LCD."""
from math import asin, cos, pi, sin

from schematic import uid


def microphone(put):
    # Rotate the PCB land drawing 90° CCW on the rear, then reflect X.
    # Pin 1 is now lower right when viewed from the LCD. H1 sits .71 left
    # of the body centre. The vertical dimensions refer to the pad tops.
    a,b = 1.513+.822-.522/2-.71, 1.513-.522/2-.71
    put('M1','SPH0641LU4H_1',(3.5,2.65),
        [(a,-.8375,.522,.725),(b,-.8375,.522,.725),(-.71,0,1.625,1.625),
         (b,.8375,.522,.725),(a,.8375,.522,.725)])
    # C3216C0G1H104J160AA. TDK reflow PA/PB/PC = 2.1/1.0/1.3.
    put('C37','C_1206',(3.2,1.6),
        [(1.55,0,1,1.3),(-1.55,0,1,1.3)],(12.04,9.46))


def annulus(dx,dy,label):
    """One continuous SMD ground land around the separate, unplated H1."""
    assert (dx,dy) == (-.71,0)
    # The custom-pad anchor must lie on copper, not at the acoustic opening.
    yield (f'(pad "3" smd custom (at {dx-.6625} 0)(size .1 .1)'
           f'(layers "B.Cu" "B.Mask"){label}(uuid "{uid("pad/M1/3")}")'
           '(options (clearance outline)(anchor circle))'
           '(primitives (gr_circle (center .6625 0)(end 0 0)(width .30)(fill no))))')
    # Four arcs. A radial line at 45° plus the .10 mm half web offsets
    # each arc end, preserving .20 mm bridges across the full strip.
    # Inset radially relative to Knowles §10. The mask and paste
    # plotters polygonize their two sets of curves independently.
    inset = .010
    for i in range(4):
        points = []
        for r,sign in [(.8125-inset,1),(.5125+inset,-1)]:
            half = pi/4-asin(.10/r)
            for j in range(-12,13):
                theta = i*pi/2+sign*half*j/12
                points.append(f'(xy {dx+r*cos(theta):.6f} {r*sin(theta):.6f})')
        yield (f'(fp_poly (pts {"".join(points)})(stroke (width 0)(type default))'
               f'(fill yes)(layer "B.Paste")(uuid "{uid("paste/M1/"+str(i))}"))')
