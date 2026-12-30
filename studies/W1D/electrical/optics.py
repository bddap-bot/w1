"""Rear land reservations, in PCB coordinates viewed through the display.

Centres X, Y and total spans W, H in millimetres. These are keep-clear
rectangles pending verification of pad, polarity and stencil drawings.
"""
LANDS = {
    'D3': (-5.30, 13.40, 4.30, 1.50),
    'D1': (-11.15, 12.90, 4.20, 2.55),
    'D2': (12.60, 12.88, 3.60, 1.40),
}


def clearances(pads, paths):
    """Screen existing rear copper before the optical parts have real lands.

    A KiCad keepout rejects intrusion but leaves no gap for future copper.
    Count the entire reserved area as copper and measure from feature edges.
    """
    from shapely.geometry import box, Point, LineString

    def bounds(x, y, w, h):
        return box(x-w/2, y-h/2, x+w/2, y+h/2)

    copper = [(p.ref+'.'+p.pin, bounds(p.x, p.y, p.w, p.h), 0)
              for p in pads if p.side == 'B']
    for path in paths:
        net, kind, *coords = path.split()
        if kind not in ('B', 'V'):
            continue
        points = [int(v)/10 for v in coords]
        if kind == 'V':
            copper.append((net+' via', Point(*points), .25))
        else:
            copper.append((net+' trace', LineString([points[:2], points[2:]]), .075))

    report = {}
    for ref, rect in LANDS.items():
        land = bounds(*rect)
        gap, near = min((land.distance(shape)-radius, name) for name, shape, radius in copper)
        assert gap >= .125-1e-8, (ref, near, gap)
        report[ref] = dict(nearest=near, clearance_mm=round(gap, 5))
    return report
