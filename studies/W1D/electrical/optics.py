"""Optical land envelopes used for mechanical checks, seen through the LCD."""
from math import hypot

# X, Y, width and depth in mm. These include the full area swept in fit.py.
LANDS = {
    'D3': (-5.30, 15.40, 4.30, 1.50),
    'D1': (-11.15, 14.90, 4.20, 2.55),
    'D2': (12.60, 14.88, 3.60, 1.40),
}


def clearances(pads, paths):
    """Check rear polarity, actual land bounds and the receive signal path."""
    report = {}
    ends = {p.ref+'.'+p.pin:p for p in pads}
    for ref,(x,y,w,h) in LANDS.items():
        cathode, anode = [ends[ref+'.'+pin] for pin in ('K','A')]
        assert cathode.x < x < anode.x
        for pad in (cathode, anode):
            assert pad.side == 'B'
            assert abs(pad.x-x)+pad.w/2 <= w/2+1e-6, ref
            assert abs(pad.y-y)+pad.h/2 <= h/2+1e-6, ref
        gap = 16.7-max(p.y+p.h/2 for p in (cathode,anode))
        assert gap >= .4
        report[ref] = dict(edge_gap_mm=round(gap, 4), cathode_x_mm=cathode.x, anode_x_mm=anode.x)

    # Kingbright V.7B top view rotated 90 degrees CCW. The anode is
    # lower left. Clockwise from there are green, blue and red.
    for pin, (x,y) in enumerate([(10.8,10.15),(11.5,10.15),(11.5,11.45),(10.8,11.45)],1):
        pad = ends[f'D4.{pin}']
        assert (pad.side,pad.x,pad.y,pad.w,pad.h) == ('F',x,y,.4,.5)

    # The input from the photodiode is particularly sensitive to coupled noise.
    # Limit the total trace length and prohibit all layer changes for this net.
    segments = [p.split()[1:] for p in paths if p.startswith('PHOTO ')]
    assert segments and all(s[0]=='B' for s in segments), segments
    length = sum(hypot(int(x)-int(a),int(y)-int(b))/10 for _,x,y,a,b in segments)
    assert length <= 3.5, length
    report['D1']['photo_trace_mm'] = round(length,4)
    return report
