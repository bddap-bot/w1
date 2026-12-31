"""Reconstruct D2 connectivity from temporary, unlabelled copper and drill plots.

Only the KiCad 10 plot subset exercised here is supported. Reject new constructs.
No source trace, zone, footprint net or IPC-D-356 net name joins any copper.
"""
from collections import Counter, defaultdict

from distribution import Distribution
from math import atan2, cos, hypot, pi, sin
import re
from xml.etree import ElementTree

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, find_objects, label, minimum_filter


# 10 µm grid. Both plot and drill outputs use mm with negative Y.
SCALE = 100
VIA_RADIUS = .125  # T1 drill, checked against the Excellon header below


def pixel(x, y):
    x, y = round((x-76)*SCALE), round((-y-82)*SCALE)
    assert 0 < x < 48*SCALE and 0 < y < 34*SCALE, (x, y)
    return x, y


def plot(path, function, polarity="Positive"):
    image = Image.new('L', (48*SCALE, 34*SCALE))
    draw = ImageDraw.Draw(image)
    apertures = {}
    point = region = aperture = None
    arc = False
    lines = path.read_text().splitlines()
    assert lines[-1] == 'M02*'
    for header in ('%FSLAX46Y46*%', '%MOMM*%', '%LPD*%', f'G04 #@! TF.FilePolarity,{polarity}*'):
        assert lines.count(header) == 1, (path, header)
    assert f'G04 #@! TF.FileFunction,{function}*' in lines
    for line in lines[:-1]:
        if line.startswith('G04 ') or line in ('%FSLAX46Y46*%', '%MOMM*%', '%LPD*%', 'G75*'):
            continue
        if line in ('G01*', 'G02*'):
            arc = line == 'G02*'
        elif m := re.fullmatch(r'%ADD(\d+)([CR]),([.\d]+)(?:X([.\d]+))?\*%', line):
            code, shape, w, h = m.groups()
            assert code not in apertures and (shape == 'R') == bool(h)
            apertures[code] = shape, float(w), float(h or w)
        elif m := re.fullmatch(r'D(\d+)\*', line):
            aperture = apertures[m[1]]
        elif line == 'G36*':
            assert region is None
            region = []
        elif line == 'G37*':
            assert len(region) >= 3 and region[0] == region[-1]
            draw.polygon(region, fill=1)
            region = None
        else:
            m = re.fullmatch(r'X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*', line)
            assert m, (path, line)
            x, y, i, j = (int(n or 0)/1e6 for n in m.groups()[:4])
            end = pixel(x, y)
            op = m[5]
            if op == '2':
                assert not arc and not region
                if region is not None:
                    region.append(end)
            elif op == '3':
                assert not arc and region is None
                kind, w, h = aperture
                bounds = [pixel(x-w/2, y+h/2), pixel(x+w/2, y-h/2)]
                (draw.ellipse if kind == 'C' else draw.rectangle)(bounds, fill=1)
            elif region is not None:
                assert region and arc == bool(i or j)
                if arc:
                    # Rounded lands use clockwise quarter circles.
                    cx, cy = point[0]+i, point[1]+j
                    assert hypot(x-(cx-j), y-(cy+i)) < .000003
                    a, radius = atan2(-j, -i), hypot(i, j)
                    for n in range(1, 12):
                        t = a - n*pi/24
                        region.append(pixel(cx + radius*cos(t), cy + radius*sin(t)))
                region.append(end)
            else:
                kind, width, _ = aperture
                assert not arc and not i and not j and kind == 'C'
                draw.line([pixel(*point), end], fill=1, width=round(width*SCALE))
                for a, b in (point, (x, y)):
                    draw.ellipse([pixel(a-width/2, b+width/2), pixel(a+width/2, b-width/2)], fill=1)
            point = x, y
    assert region is None
    return image


def holes(path):
    # D2 uses one size for through vias and one non-plated acoustic port.
    lines = [s for s in path.read_text().splitlines() if not s.startswith(';')]
    assert lines[:9] == ['M48', 'FMAT,2', 'METRIC', f'T1C{2*VIA_RADIUS:.3f}', 'T2C0.600', '%', 'G90', 'G05', 'T1']
    assert lines[-3:] == ['T2', 'X111.15Y-92.85', 'M30']
    text = path.read_text()
    assert 'Plated,PTH,ViaDrill\nT1C' in text and 'NonPlated,NPTH,ComponentDrill\nT2C' in text
    vias = []
    for s in lines[9:-3]:
        match = re.fullmatch(r'X([.\d]+)Y(-[.\d]+)', s)
        assert match, s
        vias.append(tuple(map(float, match.groups())))
    assert len(set(vias)) == len(vias)
    return vias


def contacts(path, schematic, vias):
    # Use IPC-D-356A as probe locations in 0.0001 inch units. Get the
    # electrical intent independently from the exported schematic XML.
    expected = {}
    for net in ElementTree.parse(schematic).findall('./nets/net'):
        name = net.attrib['name']
        for node in net.findall('node'):
            pin = node.attrib['ref']+'.'+node.attrib['pin']
            assert pin not in expected
            expected[pin] = pin if name.startswith('unconnected-') else name
    seen = set()
    pads = defaultdict(list)
    barrels = {}
    records = path.read_text().splitlines()
    assert records[2].strip() == 'P  UNITS CUST 0' and records[-1].strip() == '999'
    for n, s in enumerate(records[6:-1]):
        assert s[41] == 'X' and s[49] == 'Y'
        x, y = (int(s[k:k+7])*.00254 for k in (42, 50))
        net = s[3:20].strip()
        if s.startswith('317'):
            assert s[20:23] == 'VIA' and s[32:41] == 'D0098PA00'
            hole, = [v for v in vias if max(abs(x-v[0]), abs(y-v[1])) <= .0013]
            assert hole not in barrels and net != 'N/C'
            barrels[hole] = net
        elif s.startswith('327'):
            side = {'A01':1, 'A06':6}[s[38:41]]
            ref = s[20:26].strip()
            if s[26] == '-':
                pin = ref+'.'+s[27:31].strip()
                assert pin not in seen
                seen.add(pin)
                assert expected[pin] == (pin if net == 'N/C' else net), (pin, net)
            else:
                assert net == 'N/C' and s[31] == 'M'
                pin = f'{ref}#{n}'
            pads[side].append((pin, pixel(x, y)))
        else:
            assert s.startswith('367N/C') and s[20:22] == 'H1'
    assert seen == expected.keys() and set(vias) == barrels.keys()
    return pads, expected, barrels


def lcd_order(rear, roots):
    """Trace the folded Sharp fingers to components using only copper islands."""
    # Pixel Y increases toward six. Sharp LD-28410A Fig. 8-1, rear view
    # with tail down, shows SCLK on the left. In the front view, rotate
    # the glass CCW and fold around Y. SCLK is now at twelve.
    row = sorted((y, x, key) for key, (x,y) in rear if key.startswith('J1.'))
    for i, (y, x, _) in enumerate(row):
        assert abs(x-(24-1.295)*SCALE) <= 1, ('socket X', i+1, x)
        assert abs(y-(18-2.25+.5*i)*SCALE) <= 1, ('flex registration', i+1, y)

    # Independent end points in Sharp order. Do not use J1 numbers,
    # schematic net names, or the IPC net labels to decide continuity.
    targets = ['U1.20', 'U1.22', 'U1.24', 'U1.26', 'U2.4',
               'U1.28', 'U1.28', 'U1.28', 'U1.1', 'U1.1']
    wanted = [roots[p] for p in targets]
    assert len(set(wanted)) == 7 and roots['U1.49'] == roots['U2.2']

    def matches(fingers):
        return [roots[key] for key in fingers] == wanted

    fingers = [key for y, x, key in row]
    assert matches(fingers), ('Sharp contact order', fingers, targets)
    assert not matches(fingers[::-1])
    tested = 0
    for i, a in enumerate(targets):
        for j in range(i):
            if a == targets[j]:
                continue
            moved = fingers.copy()
            moved[i], moved[j] = moved[j], moved[i]
            assert not matches(moved), ('missed flex swap', i+1, j+1)
            tested += 1
    assert tested == 41
    print('Verified all ten folded Sharp connections from copper, rejected reversal and 41 swaps')


def orientation(pads):
    """Read from six toward twelve in the display view, on the specified side."""
    # D2 assembly drawing and connector conventions in board.md. A footprint
    # mirror can preserve the whole netlist while reversing physical order.
    for side, ref, pins, pitch in [(6, 'J1', '1 2 3 4 5 6 7 8 9 10', .50),
                                    (6, 'J3', '1 2 3 4', .80),
                                    (6, 'C13', '2 1', 2.40),
                                    (1, 'PV1', 'NEG POS', 21.60)]:
        points = dict(pads[side])
        row = [points[ref+'.'+pin] for pin in pins.split()]

        def ordered(coords):
            x, y = coords[0]
            return all(a == x and abs(y-b-i*pitch*SCALE) <= 1
                       for i, (a, b) in enumerate(coords))

        assert ordered(row), (ref, 'check side, pin order and spacing', row)
        assert not ordered(row[::-1])
        # Reversing X can leave a vertical row unchanged. The unnumbered
        # mounting tabs must land to its right when viewed through the LCD.
        if ref in ('J1', 'J3'):
            dx, dy = {'J1': (2.50, 3.25), 'J3': (1.40, 2.50)}[ref]
            tabs = sorted((y, x) for pin, (x, y) in points.items() if pin.startswith(ref+'#'))
            assert len(tabs) == 2, (ref, tabs)
            mid = (row[0][1]+row[-1][1])/2
            for (y, x), sign in zip(tabs, (-1, 1)):
                assert abs(x-row[0][0]-dx*SCALE) <= 1, (ref, 'anchor side', x)
                assert abs(y-mid-sign*dy*SCALE) <= 1, (ref, 'anchor pitch', y)
    # ST LIS3DH figs. 2, 12. Looking directly at the rear, pin 1 is at
    # upper left, numbering down that side. Plot X runs the opposite way.
    rear = dict(pads[6])
    ring = [rear[f'U7.{i}'] for i in range(1, 17)]
    expected = ([(-1.225, y) for y in (1, .5, 0, -.5, -1)] +
                [(x, -1.225) for x in (-.5, 0, .5)] +
                [(1.225, y) for y in (-1, -.5, 0, .5, 1)] +
                [(x, 1.225) for x in (.5, 0, -.5)])

    def aligned(points):
        cx, cy = (sum(col)/16 for col in zip(*points))
        return all(abs(cx-x-dx*SCALE) <= 1 and abs(cy-y-dy*SCALE) <= 1
                   for (x,y), (dx,dy) in zip(points, expected, strict=True))

    assert aligned(ring), ('U7 pin 1, numbering or pitch', ring)
    for direction in (ring, ring[::-1]):
        for start in range(16):
            assert aligned(direction[start:]+direction[:start]) == (direction is ring and start == 0)
    print('Verified J1, J3, C13, PV1 and both connector anchor pairs')
    print('Verified U7 rear orientation and rejected 31 alternate pad orders')


def components(image, pads, vias, distribution=None, plane_net=None):
    """Drill the image, then identify islands by four-neighbour flood fill."""
    draw = ImageDraw.Draw(image)
    for x, y in vias:
        r = VIA_RADIUS
        draw.ellipse([pixel(x-r, y+r), pixel(x+r, y-r)], fill=0)
    assert not image.crop((*pixel(110.85, -92.55), *pixel(111.45, -93.15))).getbbox()
    ids, count = label(np.asarray(image))
    groups = defaultdict(list)
    for pin, (x, y) in pads:
        if pin == 'U4.EP':
            # A thermal drill coincides with the exact centre of the
            # 3.6 mm exposed pad. Probe solid copper in all four quadrants.
            assert (x, y) == pixel(89.10, -93.94) and not ids[y, x]
            offset = round(.4*SCALE)
            samples = {ids[y+a, x+b] for a in (-offset, offset) for b in (-offset, offset)}
            assert len(samples) == 1
            island, = samples
        else:
            island = ids[y, x]
        assert island, ('missing land', pin)
        groups[island].append(pin)
    for hole in vias:
        x, y = hole
        probes = [pixel(x+.18*cos(i*pi/8), y+.18*sin(i*pi/8)) for i in range(16)]
        ring = {ids[b, a] for a, b in probes}
        assert len(ring) == 1 and 0 not in ring, ('broken annulus', hole)
        groups[ring.pop()].append(hole)
    assert len(groups) == count, ('unprobed copper islands', count-len(groups))
    if distribution is not None:
        distribution.add(ids, groups, pads, plane_net)
    return list(groups.values())


def compare(groups, expected, rear=None):
    # Shared keys are plated holes in the Excellon file. All other joins
    # come solely from connected pixels on a single physical layer.
    roots = {}
    def find(k):
        roots.setdefault(k, k)
        while roots[k] != k:
            roots[k] = roots[roots[k]]
            k = roots[k]
        return k

    for group in groups:
        for pin in group[1:]:
            roots[find(pin)] = find(group[0])
        find(group[0])
    nets, islands = defaultdict(set), defaultdict(set)
    for pin in roots:
        net = expected.get(pin, pin)
        nets[net].add(find(pin))
        islands[find(pin)].add(net)
    opens = {k: len(v) for k, v in nets.items() if len(v) != 1}
    shorts = [v for v in islands.values() if len(v) != 1]
    assert not shorts and not opens, ('copper mismatch', shorts, opens)
    assert not expected.keys()-roots.keys(), 'missing probes'
    if rear is not None:
        lcd_order(rear, {pin:find(pin) for pin in roots if isinstance(pin, str)})
    return len(islands)


def via_clearance(openings, vias, layer):
    """Check the full projected drill disk against the rasterized openings."""
    # The search extends well beyond a bore. Report the minimum only if
    # it lies inside that radius, including when a plot is mostly empty.
    reach = round(.6*SCALE)
    nearest, worst = reach, None
    for hole in vias:
        x, y = pixel(*hole)
        left, top = max(0, x-reach), max(0, y-reach)
        rows, cols = np.nonzero(openings[top:y+reach+1, left:x+reach+1])
        if not rows.size:
            continue
        distance = float(np.hypot(rows + top-y, cols + left-x).min())
        if distance < nearest:
            nearest, worst = distance, hole
    gap = nearest/SCALE - VIA_RADIUS
    # Allow half a pixel per axis for rounding each of the two coordinates.
    # This grid guard is separate from physical mask and drill tolerances.
    assert gap > hypot(1, 1)/SCALE, ('via opening', layer, worst, gap)
    return gap, worst


def check_via_openings(image, vias, layer):
    openings = np.asarray(image)
    gap, hole = via_clearance(openings, vias, layer)
    assert hole is not None, ('no nearby openings', layer)
    print(f'{layer} minimum sampled drill-edge gap {gap:.3f} mm at {hole}')
    # Inject a radial or diagonal intrusion, leaving the centre clear.
    # Both would pass a test that only sampled the centre of each drill.
    x, y = pixel(*hole)
    damaged = openings.copy()
    dx, dy = (9, 0) if layer.endswith('mask') else (8, 8)
    damaged[y+dy:y+dy+3, x+dx:x+dx+8] = 1
    assert not damaged[y, x]
    try:
        via_clearance(damaged, [hole], layer)
    except AssertionError as error:
        assert error.args[0][:3] == ('via opening', layer, hole)
        assert error.args[0][3] < 0
    else:
        raise AssertionError(('accepted opening over drill edge', layer, hole))


def web_check(ids, names, layer):
    """Measure opening separations even on the same net or split land."""
    # All pixels outside an expanded bounding box are farther from
    # that opening than the search radius.
    halo = round(.40*SCALE)
    nearest = halo
    pair = None
    for i,box in enumerate(find_objects(ids), 1):
        crop = tuple(slice(max(0,b.start-halo), b.stop+halo) for b in box)
        region = ids[crop]
        rows, cols = np.nonzero(region > i)  # count each pair only once
        if not len(rows):
            continue
        distances = distance_transform_edt(region != i)[rows, cols]
        k = distances.argmin()
        if distances[k] < nearest:
            nearest = float(distances[k])
            pair = names[i], names[region[rows[k],cols[k]]]
    assert pair is not None, ('no nearby windows', layer)
    gap = nearest/SCALE
    assert gap >= .09, ('narrow web', layer, pair, gap)
    print(layer, 'minimum sampled web', round(gap,4), 'mm at', *pair)


def check_charge_web(ids, names, layer):
    # Rows increase toward six o'clock. Locate the facing edges in the
    # actual plot along the VIN5 trace, independently of the CAD offsets.
    x,_ = pixel(84.64, -95.00)
    edges = {}
    for pin in ('R17.2','C13.1'):
        key, = [i for i,name in names.items() if name == pin]
        edges[pin] = np.flatnonzero(ids[:,x] == key)
    north = int(edges['R17.2'].max())
    south = int(edges['C13.1'].min())
    assert .12 <= (south-north)/SCALE <= .14, (layer, north, south)
    cut = ids[north-5:south+6,x-8:x+9]
    assert names[cut[0,8]] == 'R17.2' and names[cut[-1,8]] == 'C13.1'
    # Extend C13.1 by 60 µm. The openings must remain separate so that
    # counting windows alone would miss the defect.
    damaged = cut != 0
    damaged[-12:-6,6:11] = True
    trial, count = label(damaged)
    assert count == 2, (layer, 'expected two separate windows')
    try:
        web_check(trial, {1:'R17.2',2:'C13.1'}, layer)
    except AssertionError as error:
        assert error.args[0][:3] == ('narrow web', layer, ('R17.2','C13.1'))
        print(layer, 'VIN5 web', (south-north)/SCALE, 'mm, rejected 60 µm intrusion')
    else:
        raise AssertionError(('accepted narrow VIN5 web', layer))


def stencil(directory, side, pads, vias):
    """Assign every printed paste window to exactly one exposed land."""
    face = 'F' if side == 'Top' else 'B'
    mask = plot(directory/f'W1D-{face}_Mask.gbr', f'Soldermask,{side}', 'Negative')
    paste = plot(directory/f'W1D-{face}_Paste.gbr', f'Paste,{side}')
    # Negative mask plots draw the openings, as do positive paste plots.
    check_via_openings(mask, vias, side+' mask')
    check_via_openings(paste, vias, side+' paste')
    ids, count = label(np.asarray(mask))
    port = pixel(111.15, -92.85)
    exposed = {ids[port[1], port[0]]: 'H1'}
    targets = {'H1':0}
    splits = {'U3.5':2, 'U3.6':2, 'M1.3':4, 'U6.EP':2, 'U17.EP':2}
    for pin, (x, y) in pads:
        if pin == 'U4.EP':
            offsets = [round(a*SCALE) for a in (-1.35, -.55, .55, 1.35)]
            for a in offsets:
                for b in offsets:
                    key = f'{pin}/{a}/{b}'
                    exposed[ids[y+a, x+b]] = key
                    targets[key] = 1
        else:
            exposed[ids[y, x]] = pin
            no_paste = pin.startswith(('FID','TP','PV1.'))
            targets[pin] = 0 if no_paste else splits.get(pin, 1)
    assert 0 not in exposed and count == len(exposed) == len(targets), ('mask', side)
    printed, _ = label(np.asarray(paste))
    printed_names = {}
    tally = dict.fromkeys(targets, 0)
    for i, box in enumerate(find_objects(printed), 1):
        coverage = ids[box]
        window = printed[box] == i
        lands = set(np.unique(coverage[window]))
        assert len(lands) == 1 and 0 not in lands, ('paste outside mask', side, box)
        land, = lands
        tally[exposed[land]] += 1
        printed_names[i] = exposed[land]
    assert tally == targets, ('paste', side, tally.items() ^ targets.items())
    for image,names,kind in [(ids,exposed,'mask'), (printed,printed_names,'paste')]:
        layer = side+' '+kind
        web_check(image, names, layer)
        if side == 'Bot':
            check_charge_web(image, names, layer)
    print(side, count, 'mask openings and', sum(tally.values()), 'paste windows')


def power_bridges(image, positions, expected, barrels):
    """Probe 0.36 mm of copper across eleven connections to power vias."""
    # IPC land centre, plotted drill and long axis of the connection.
    for pin,land,hole,x,y,horizontal in [
        ('J3.2', (114.50,-104.25), (113.50,-104.30), 13.85,-4.30, True),
        ('J3.2', (114.50,-104.25), (113.50,-103.60), 13.50,-3.95, False),
        ('J3.4', (114.50,-102.65), (114.50,-102.00), 14.50,-2.32, False),
        ('J3.4', (114.50,-102.65), (115.30,-102.70), 15.10,-2.70, True),
        ('C19.1', (99.38,-93.30), (98.90,-92.50), -1.10,7.18, False),
        ('C19.1', (99.38,-93.30), (99.60,-92.50), -.40,7.18, False),
        ('C19.2', (99.38,-95.10), (99.30,-94.30), -.70,5.38, False),
        ('C20.1', (94.92,-93.30), (94.90,-94.20), -5.10,6.18, False),
        ('C20.2', (94.92,-95.10), (94.90,-95.90), -5.10,4.42, False),
        ('C21.1', (95.10,-89.75), (95.10,-91.50), -4.90,9.15, False),
        ('C21.2', (98.20,-89.75), (99.10,-89.70), -1.22,10.30, True),
    ]:
        assert barrels[hole] == expected[pin]
        assert max(abs(a-b) for a,b in zip(positions[pin],pixel(*land))) <= 1, pin
        # Probe inside the gap, avoiding both pad and annulus. Sample
        # 60 µm along the trace. Coordinates are independent of traces.py.
        u,v = pixel(100+x, y-100)
        a,b = (.03,.18) if horizontal else (.18,.03)
        w,h = round(a*SCALE), round(b*SCALE)
        patch = image.crop((u-w, v-h, u+w+1, v+h+1))
        assert patch.getextrema()[0] > 0, ('power bridge', pin)


def check_faults(image, pads, vias, inner, expected, barrels, side_groups):
    # Introduce physical defects only in the in-memory plots. The schematic,
    # pad locations and all net labels remain unchanged.
    positions = dict(pads)
    power_bridges(image, positions, expected, barrels)
    # Neck C20's output to about 0.15 mm between the pad and its via.
    # A simple open/short test cannot distinguish this from the design.
    narrow = image.copy()
    u,v = pixel(94.90, -93.82)
    draw = ImageDraw.Draw(narrow)
    half, edge, length = round(.075*SCALE), round(.21*SCALE), round(.04*SCALE)
    for sign in (-1, 1):
        x0,x1 = sorted((u+sign*half, u+sign*edge))
        draw.rectangle((x0,v-length,x1,v+length), fill=0)
    compare(inner + components(narrow, pads, vias), expected | barrels)
    try:
        power_bridges(narrow, positions, expected, barrels)
    except AssertionError as error:
        assert error.args[0] == ('power bridge', 'C20.1')
    else:
        raise AssertionError('undetected output neck')
    print('Verified eleven power bridges and rejected a narrowed C20 connection')
    del draw, narrow
    x, y = positions['TP1.1']
    for fault in ('short', 'open'):
        bad = image.copy()
        draw = ImageDraw.Draw(bad)
        if fault == 'short':
            draw.line([(x, y), positions['TP2.1']], fill=1, width=10)
        else:
            # Isolate the centre of the SWDCLK contact, leaving copper
            # under the probe so only the continuity check can detect it.
            draw.ellipse((x-24, y-24, x+24, y+24), outline=0, width=6)
        failed = inner + components(bad, pads, vias)
        try:
            compare(failed, expected | barrels)
        except AssertionError as error:
            assert error.args[0][0] == 'copper mismatch'
            _, shorts, opens = error.args[0]
            if fault == 'short':
                assert {'SWDCLK','SWDIO'} in shorts and not opens
            else:
                assert not shorts and opens == {'SWDCLK':2}
        else:
            raise AssertionError('undetected '+fault)
    # Leave a drilled AUX1 hole unplated. Remove only the inter-layer
    # joins at that location. Keep the same annular copper on each layer.
    groups = inner + side_groups

    def unplated(missing, opens):
        remaining = [[k for k in group if k not in missing] for group in groups]
        try:
            compare([group for group in remaining if group],
                    expected | {k:v for k,v in barrels.items() if k not in missing})
        except AssertionError as error:
            assert opens and error.args[0] == ('copper mismatch', [], opens), error
        else:
            assert not opens, ('undetected missing via plating', missing)

    unplated({next(h for h in vias if barrels[h] == 'AUX1')}, {'AUX1':2})
    # Exercise every transition of the main pack circuit. Losing either
    # barrel must preserve the net. Losing both must break the indicated net.
    for net, pair in [
        ('STO', {(113.50,-104.30), (113.50,-103.60)}),  # J3 positive
        ('GND', {(114.50,-102.00), (115.30,-102.70)}),  # J3 negative
        ('STO', {(98.90,-92.50), (99.60,-92.50)}),      # converter input
        ('V3', {(94.90,-94.20), (95.10,-91.50)}),       # converter output
    ]:
        for via in pair:
            assert barrels[via] == net
            unplated({via}, {})
        unplated(pair, {net:2})
    print('Survived eight individual feed via faults and detected all four double failures')
    print('Rejected a copper bridge, an isolated SWD contact and a missing via barrel')


def plane(image, name, net, barrels):
    """Require each plane to reach every one of its via rings on its own."""
    # Erode the drilled copper with a square of 30 µm radius. Probe four
    # points on each annulus without using the other layers as shortcuts.
    radius = round(.03*SCALE)
    offset = round(.18*SCALE)
    assert 0 < radius < offset
    ids, _ = label(minimum_filter(np.asarray(image), 2*radius+1))
    probes = {}
    for hole, signal in barrels.items():
        if signal == net:
            x,y = pixel(*hole)
            rings = {ids[y,x-offset], ids[y,x+offset], ids[y-offset,x], ids[y+offset,x]}
            assert len(rings) == 1 and 0 not in rings, (name, 'lost annulus', hole)
            probes[hole] = rings.pop()
    assert len(probes) > 1
    island, _ = Counter(probes.values()).most_common(1)[0]
    isolated = [hole for hole, group in probes.items() if group != island]
    assert not isolated, (name, 'split plane', isolated)
    return len(probes)


def plane_faults(image, vias, barrels, original):
    # Isolate the centre via of U4's paddle on In1 only. Other ground
    # connections still satisfy the full netlist, as checked in verify().
    hole = (89.10, -93.94)
    assert barrels[hole] == 'GND'
    x,y = pixel(*hole)
    r = round(.36*SCALE)
    draw = ImageDraw.Draw(image)
    draw.ellipse((x-r,y-r,x+r,y+r), outline=0, width=round(.08*SCALE))
    damaged = components(image, [], vias)
    assert [hole] in damaged

    # Restore a 40 µm neck. Even single-layer connectivity now passes,
    # but the narrow connection must disappear under the erosion test.
    for fault in ('isolated return', 'narrow neck'):
        if fault == 'narrow neck':
            draw.line((x+r//2,y,x+r+2,y), fill=1, width=round(.04*SCALE))
            repaired = components(image, [], vias)
            assert set(map(frozenset, repaired)) == set(map(frozenset, original))
        try:
            plane(image, 'In1.Cu', 'GND', barrels)
        except AssertionError as error:
            assert error.args[0] == ('In1.Cu', 'split plane', [hole])
        else:
            raise AssertionError('undetected '+fault)
    return damaged


def check_boost_projection(image, layer):
    """Inspect unlabelled artwork below the U4 to L2 switch node."""
    # Board coordinates [-8.96, -5.97] x [4.90, 6.85]. Allow for pixel
    # rounding inside the plane cutouts. Require extra space on both
    # signal layers, including any annuli or tracks near this boundary.
    margin = .18 if layer in ('F.Cu','In2.Cu') else -.03
    start = pixel(91.04-margin, -93.15+margin)
    end = pixel(94.03+margin, -95.10-margin)
    projection = image.crop((*start,*end))
    assert not projection.getbbox(), (layer, 'copper below solar boost node')


def unused_signal_vias(groups, barrels):
    """A via used on only one layer can pass an ordinary open/short test."""
    # Each group is a connected copper island on one layer. A via ring
    # alone on that island does not go anywhere. Leave plane stitching
    # and thermal reliefs to the separate power checks.
    layers = Counter(hole for group in groups if len(group)>1
                     for hole in group if hole in barrels)
    return {hole:net for hole,net in barrels.items()
            if net not in ('GND','V3') and layers[hole]<2}


def check_front_buffers(pads, expected):
    """Probe exported positions independently of footprint rotations.

    TI DCK0005A and DCK0006A, top views. Pin 1 is at opposite corners.
    Include the unconnected land, both bypasses and all input/output pairs.
    """
    references = {
        'U13': [(21.6,-2.1,'U13.1'), (22.25,-2.1,'MIC_CLK'), (22.9,-2.1,'GND'),
                (22.9,.1,'CLK_SW'), (21.6,.1,'SENS')],
        'U14': [(22.9,8.3,'SD_SW'), (22.25,8.3,'GND'), (21.6,8.3,'IR_RAW'),
                (21.6,6.1,'IR_OUT'), (22.25,6.1,'V3'), (22.9,6.1,'SD_BUF')],
        'C38': [(21.8,1.4,'SENS'), (22.7,1.4,'GND')],
        'C39': [(21.6,4.7,'V3'), (22.5,4.7,'GND')],
    }
    front = dict(pads[1])

    def matches(ref, points, nets):
        row = references[ref]
        return (sum(k.startswith(ref+'.') for k in points)==len(row) and
                all(points.get(k)==pixel(100+x,y-100) and nets.get(k)==net
                    for i,(x,y,net) in enumerate(row,1) for k in [f'{ref}.{i}']))

    for ref in references:
        assert matches(ref,front,expected), ('front circuit orientation',ref)
        # Mirroring a row or omitting a pin must fail even if all remaining
        # copper groups still agree with the schematic.
        first,last = ref+'.1', ref+('.3' if ref.startswith('U') else '.2')
        assert not matches(ref,front | {first:front[last], last:front[first]}, expected)
        assert not matches(ref,{k:v for k,v in front.items() if k!=first}, expected)
    assert not matches('U13',front,expected | {'U13.5':'V3'})
    assert not matches('U14',front,expected | {'U14.5':'SENS'})
    print('Verified front buffer pin positions, nets and local bypass connections')


def verify(directory, schematic, copper_layers):
    vias = holes(directory/'W1D.drl')
    pads, expected, barrels = contacts(directory/'pads.d356', schematic, vias)
    check_front_buffers(pads, expected)
    assert SCALE == 100 and len(copper_layers) == 6
    distribution = Distribution(expected, barrels, pixel)
    orientation(pads)
    groups, fault_groups = [], []
    planes = {'In1.Cu':'GND', 'In3.Cu':'V3', 'In4.Cu':'GND'}
    coverage = {}
    for layer, name in enumerate(copper_layers, 1):
        path = directory/('W1D-'+name.replace('.', '_')+'.gbr')
        side = {1:"Top", 6:"Bot"}.get(layer, "Inr")
        image = plot(path, f"Copper,L{layer},{side}")
        # Independent plot coordinates. Cover U4.40 and R19.1 plus
        # their complete short connection, inset from the keepout edges.
        ref = image.crop((*pixel(90.42, -90.36), *pixel(91.08, -91.98)))
        if name == 'B.Cu':
            assert all(image.getpixel(pixel(*p)) for p in
                       [(90.90,-91.515), (90.90,-90.98), (90.71,-90.66)])
        else:
            assert not ref.getbbox(), (name, 'copper under TH_REF')
            check_boost_projection(image, name)
            if name=='In2.Cu':
                # An encroaching line can leave all connections intact.
                fault = image.copy()
                ImageDraw.Draw(fault).line([pixel(94.12,-94.8),pixel(94.12,-94.1)],
                                           fill=1, width=round(.15*SCALE))
                try:
                    check_boost_projection(fault, name)
                except AssertionError as error:
                    assert error.args[0] == (name, 'copper below solar boost node')
                else:
                    raise AssertionError('missed solar boost clearance regression')
                print('Verified solar boost clearance and rejected a nearby In2 trace')
        if layer in (1, 6):
            stencil(directory, side, pads[layer], vias)
        side_groups = components(image, pads[layer], vias, distribution, planes.get(name))
        if name in planes:
            coverage[name] = plane(image, name, planes[name], barrels)
        if name == 'In1.Cu':
            fault_groups.extend(plane_faults(image, vias, barrels, side_groups))
        else:
            fault_groups.extend(side_groups)
        if layer == 6:
            check_faults(image, pads[layer], vias, groups, expected, barrels, side_groups)
        groups.extend(side_groups)
    islands = compare(groups, expected | barrels, pads[6])
    unused = unused_signal_vias(groups, barrels)
    assert not unused, ('unused signal vias', unused)
    # Add a stub to a live AUX1 trace, isolated on the other five layers.
    # The net still connects correctly, so only the layer check should fail.
    stub = (0., 0.)
    assert stub not in barrels
    augmented = barrels | {stub:'AUX1'}
    live = next(h for h,net in barrels.items() if net=='AUX1')
    joined = next(group for group in groups if live in group and len(group)>1)
    trial = [group+[stub] if group is joined else group for group in groups]
    trial.extend([[stub] for _ in range(5)])
    assert compare(trial, expected | augmented) == islands
    assert unused_signal_vias(trial, augmented) == {stub:'AUX1'}
    print('Verified signal via layer use and rejected a one-layer stub')
    assert coverage.keys() == planes.keys()
    assert compare(fault_groups, expected | barrels) == islands
    print('Verified individual plane returns', coverage, 'and rejected a hidden ground break and narrow neck')
    print('Reconstructed', islands, 'copper groups from six plots,',
          len(vias), 'plated drills and', len(expected), 'schematic pads')
    return distribution.report()
