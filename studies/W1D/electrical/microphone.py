"""SPH0641LU4H-1 Rev B pp. 9–10. Coordinates in mm viewed through the LCD."""
from math import asin, cos, pi, radians, sin

from schematic import uid


def microphone(put):
    # Rotate the PCB land drawing 90° CCW on the rear, then reflect X.
    # Pin 1 is now lower right when viewed from the LCD. H1 sits .71 left
    # of the body centre. The vertical dimensions refer to the pad tops.
    a,b = 1.513+.822-.522/2-.71, 1.513-.522/2-.71
    put('M1','SPH0641LU4H_1',(3.5,2.65),
        [(a,-.8375,.522,.725),(b,-.8375,.522,.725),(-.71,0,1.625,1.625),
         (b,.8375,.522,.725),(a,.8375,.522,.725)])
    # C3216C0G1H104J160AA maximum body. Select the narrow end of
    # the TDK reflow PC range to leave room for KEY1 above both lands.
    put('C37','C_1206',(3.4,1.8),
        [(1.55,0,1,1.10),(-1.55,0,1,1.10)],(11.96,9.64))


def check_pair(components, pads):
    """Conservative Y separation at independent inward translation and yaw."""
    side, mx, my, mw, mh = components['M1']
    face, cx, cy, cw, ch = components['C37']
    assert side == face == 'B' and abs(mx-cx) < .20 and cy > my
    assert (mw,mh,cw,ch) == (3.50,2.65,3.40,1.80)
    cap = sorted((p for p in pads if p.ref == 'C37'), key=lambda p: p.x)
    assert len(cap) == 2 and all(p.side == face and p.y == cy for p in cap)
    left,right = cap
    gap = right.x-left.x-(left.w+right.w)/2
    assert 2.00 <= gap <= 2.40 and abs(left.x+right.x-2*cx) < 1e-6
    assert all(1.00 <= p.w <= 1.20 and 1.10 <= p.h <= 1.60 for p in cap)

    # Knowles Rev B p. 9 maximum microphone and TDK maximum capacitor.
    # Over ±1 degree the projection increases monotonically with |angle|.
    travel, yaw = .05, radians(1)
    width, height = mw+.10+cw, mh+.10+ch
    nominal_centres = cy-my-height/2
    separation = cy-my-2*travel-(height*cos(yaw)+width*sin(yaw))/2
    assert nominal_centres >= .20 and separation >= .05, (nominal_centres, separation)
    print(f'M1/C37 maximum bodies: {nominal_centres:.4f} mm, '
          f'{separation:.4f} mm at assumed placement and yaw limits')
    return dict(max_body_gap_mm=round(nominal_centres,5), position_each_mm=travel,
                yaw_each_deg=1, remaining_mm=round(separation,5))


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
