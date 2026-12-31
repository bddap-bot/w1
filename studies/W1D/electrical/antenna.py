"""Measure the full-width Raytac exclusion in KiCad's refilled IPC-2581 export."""
from collections import Counter
from math import isclose
from xml.etree import ElementTree


def pad_reach(shape, transform, horizontal=False):
    """Conservative half-span along Y or X for the orthogonal pads on D2."""
    angle = 0
    if transform is not None:
        assert set(transform.attrib) == {'rotation'}
        angle = float(transform.attrib['rotation'])
    assert angle % 90 == 0
    if horizontal:
        angle += 90
    if shape.tag == 'Circle':
        return float(shape.attrib['diameter']) / 2
    if shape.tag in ('RectCenter', 'RectRound'):
        return float(shape.attrib['width' if angle % 180 else 'height']) / 2
    assert shape.tag == 'Contour'
    polygon, = shape
    assert polygon.tag == 'Polygon' and all(p.tag in ('PolyBegin','PolyStepSegment') for p in polygon)
    return max(abs(float(p.attrib['x' if angle % 180 else 'y'])) for p in polygon)


def location(node):
    return tuple(float(node.find('Location').attrib[k]) for k in ('x','y'))


def module_lands(component, layer, shapes):
    """Read the module in Raytac K p.12 coordinates, in mm from the lower left."""
    assert component.get('layerRef') == 'B.Cu'
    transform = component.find('Xform')
    assert transform.get('mirror') == 'true' and float(transform.get('rotation')) == 180
    cx,cy = location(component)
    assert (cx,cy) == (90.05,-106.95)
    # Independent of the centred package generator. The side contacts
    # near the antenna do not all follow a regular pitch.
    table = {
        .60: {1:11.5, 2:10.4, 3:9.6, 4:8, 6:7.2, 8:6.4, 10:5.6, 12:4.8, 14:4},
        1.5: {5:7.6, 7:6.8, 9:6, 11:5.2, 13:4.4},
        9.0: {36:2.8, 38:3.6, 40:4.4, 42:5.2, 43:6, 45:6.8, 47:7.6,
              49:8.4, 50:9.2, 52:10, 54:10.8},
        9.9: {34:1.6, 35:2.4, 37:3.2, 39:4, 41:4.8, 44:6.4, 46:7.2,
              48:8, 51:9.6, 53:10.4, 55:11.5},
    }
    expected = {pin:(x,y,.6,.4) for x,row in table.items() for pin,y in row.items()}
    for offset,y,pins in [
        (.45,.6,[15,16,17,18,20,22,24,26,28,30,31,32,33]),
        (3.25,1.5,[19,21,23,25,27,29]),
        (3.25,7.2,range(56,62)),
    ]:
        for i,pin in enumerate(pins):
            expected[pin] = round(offset+.8*i,2),y,.4,.6
    assert set(expected) == set(range(1,62))
    for pad in layer.findall('.//PinRef[@componentRef="U1"]/..'):
        pin = int(pad.find('PinRef').get('pin'))
        x,y = location(pad)
        shape = shapes[pad.find('StandardPrimitiveRef').get('id')]
        assert shape.tag == 'RectCenter' and pad.find('Xform') is None
        actual = (round(x-cx+5.25,6), round(cy+7.75-y,6),
                  float(shape.get('width')),float(shape.get('height')))
        assert actual == expected.pop(pin), ('Raytac land',pin,actual)
    assert not expected, expected


def rear_clearance(layer, shapes, baseline):
    """Raytac Rev L pp. 9–12 in board coordinates, after module_lands."""
    from shapely.geometry import LineString, Point, box

    # Match box at X = 2.95..4.55 from the module left, Y = 3.80..5.00
    # from the antenna edge. Expand by 0.10 mm in both axes on B.Cu.
    left = 90.05 - 10.5/2
    match = box(left+2.85, baseline+3.70, left+4.65, baseline+5.10)
    # Only the exact land areas of U1.1 and U1.55 may occupy the extra
    # 80 um. Do not waive the ground net or even a whole return segment.
    a, b = left+.60, left+9.90
    blocked = [box(lo, baseline, hi, baseline+3.88)
               for lo, hi in [(0, a-.30), (a+.30, b-.30), (b+.30, 200)]]

    def screen(geometry, radius, label):
        assert geometry.distance(match) > radius, ('matching clearance', label)
        if geometry.bounds[1] - radius <= baseline+3.88:
            assert all(geometry.distance(area) > radius for area in blocked), (
                'rear antenna guard', label)

    # This layer has no pours. Require review if any are introduced.
    assert layer.find('.//Polygon') is None
    for pad in layer.iter('Pad'):
        x, y = location(pad)
        shape = shapes[pad.find('StandardPrimitiveRef').get('id')]
        transform = pad.find('Xform')
        h = pad_reach(shape, transform)
        pin = pad.find('PinRef')
        if pin is not None and pin.get('componentRef') == 'U1' and pin.get('pin') in ('1', '55'):
            continue  # exact position, rotation and size checked separately
        assert y-h > baseline+3.88, ('rear antenna guard', (x, y, h))
        if shape.tag == 'Circle':
            screen(Point(x, y), h, (x, y))
        else:
            w = pad_reach(shape, transform, horizontal=True)
            screen(box(x-w, y-h, x+w, y+h), 0, (x, y))
    for line in layer.iter('Line'):
        ends = [tuple(float(line.get(p+d)) for d in 'XY') for p in ('start', 'end')]
        radius = float(line.find('LineDesc').get('lineWidth'))/2
        screen(LineString(ends), radius, ends)


def local_returns(layer):
    """Trace the five radio grounds to nearby ground barrels on B.Cu."""
    from math import dist
    ground = layer.findall('.//Set[@net="GND"]')
    holes = {location(p) for group in ground for p in group.iter('Pad')
             if p.find('PinRef') is None}
    links = []
    for group in ground:
        for line in group.iter('Line'):
            if float(line.find('LineDesc').get('lineWidth')) >= .32:
                links.append([tuple(float(line.get(k+d)) for d in 'XY') for k in ('start','end')])
    for pin,minimum in [(1,2),(2,1),(15,1),(33,1),(55,1)]:
        pad, = layer.findall(f'.//PinRef[@componentRef="U1"][@pin="{pin}"]/..')
        centre = location(pad)
        # Include the short distance from the centre to the first segment.
        stack = [(pt,dist(centre,pt)) for pair in links for pt in pair if dist(centre,pt) <= .1]
        best = {}
        while stack:
            pt,length = stack.pop()
            if length > 1.2 or length >= best.get(pt,2):
                continue
            best[pt] = length
            for pair in links:
                if pt in pair:
                    stack.append((pair[1-pair.index(pt)],length+dist(*pair)))
        assert len(holes & best.keys()) >= minimum, ('radio return',pin)


def edge_margin(layer, clearance):
    limit = 3.80 if layer == 'B.Cu' else 4.00
    assert clearance >= limit, ('antenna margin',layer,clearance)


def verify(path, copper, layout):
    # Only support the subset produced by the project. Require explicit
    # review of new primitives, layer transforms, or a different convention.
    root = ElementTree.parse(path).getroot()
    for element in root.iter():
        element.tag = element.tag.split('}')[-1]
    clear = inspect(root,copper,layout)
    # Make realistic changes to the parsed export, never to the board.
    front = root.find('.//LayerFeature[@layerRef="F.Cu"]')
    rear = root.find('.//LayerFeature[@layerRef="B.Cu"]')
    via = next(p for p in front.iter('Pad') if p.find('PinRef') is None)
    contact = rear.find('.//PinRef[@componentRef="U1"][@pin="15"]/../Location')
    # The 0.50 mm via would still clear 3.80 by 0.10 mm. Shrinking
    # U1.55's escape preserves DC continuity but loses the local bridge.
    line, = [line for line in rear.iter('Line') if line.get('endX') is not None
             and (float(line.get('endX')),float(line.get('endY'))) == (94.7,-110.7)]
    back_via = next(p.find('Location') for p in rear.iter('Pad') if p.find('PinRef') is None)
    for node,changes,reason in [
        (via.find('Location'), {'y':'-110.55'}, 'antenna margin'),
        (contact, {'x':'85.30'}, 'Raytac land'),
        (line.find('LineDesc'), {'lineWidth':'.15'}, 'radio return'),
        # Keep the end inside U1.55 but spill sideways outside its land.
        (line, {'endX':'94.41'}, 'rear antenna guard'),
        # Via edge clears the nominal matching box by just 50 um.
        (back_via, {'x':'88.55', 'y':'-109.40'}, 'matching clearance'),
        (back_via, {'x':'90.00', 'y':'-110.60'}, 'rear antenna guard'),
    ]:
        original = {key:node.attrib[key] for key in changes}
        node.attrib.update(changes)
        try:
            inspect(root,copper,layout)
        except AssertionError as exc:
            assert exc.args[0][0] == reason, exc
        else:
            raise AssertionError('missed '+reason)
        finally:
            node.attrib.update(original)
    print('Verified 61 radio lands, five ground pins, rear and matching guards and six injected faults')
    print('Antenna edge to nearest copper in mm, IPC-2581',clear)
    return clear


def inspect(root, copper, layout):
    assert root.tag == 'IPC-2581' and root.get('revision') == 'C'
    for tag in ('CadHeader','DictionaryStandard','DictionaryLineDesc'):
        assert root.find('.//'+tag).get('units') == 'MILLIMETER'
    conductors = [n.get('name') for n in root.iter('Layer') if n.get('layerFunction') == 'CONDUCTOR']
    assert tuple(conductors) == copper
    shapes = {n.attrib['id']:n[0] for n in root.iter('EntryStandard')}
    layers = list(root.iter('LayerFeature'))
    edge, = [n for n in layers if n.get('layerRef') == 'Edge.Cuts']
    # Check the full straight lower edge between the two R0.80 corners.
    baseline, = [float(l.get('startY')) for l in edge.iter('Line')
                 if l.get('startY') == l.get('endY')
                 and isclose(abs(float(l.get('endX'))-float(l.get('startX'))),45.9-2*.80)
                 and float(l.get('startY')) < -100]
    assert isclose(baseline,-114.7)
    counts = Counter()
    clear = {}
    for name in copper:
        layer, = [n for n in layers if n.get('layerRef') == name]
        assert all(n.tag in ('LayerFeature','Set','Pad','Location','Xform','StandardPrimitiveRef',
                             'PinRef','Features','UserSpecial','Line','LineDesc','Contour','Polygon',
                             'PolyBegin','PolyStepSegment') for n in layer.iter())
        pads = list(layer.iter('Pad'))
        assert len(list(layer.iter('Xform'))) == len(layer.findall('.//Pad/Xform'))
        assert len(list(layer.iter('Location'))) == len(pads)
        assert sum(p.find('PinRef') is None for p in pads) == layout['vias']
        counts['lands'] += len(pads) - layout['vias']
        y = []
        for pad in pads:
            shape = shapes[pad.find('StandardPrimitiveRef').attrib['id']]
            y.append(float(pad.find('Location').attrib['y']) - pad_reach(shape,pad.find('Xform')))
        for line in layer.iter('Line'):
            width = float(line.find('LineDesc').attrib['lineWidth'])
            assert width > 0
            y.append(min(float(line.get(k)) for k in ('startY','endY')) - width/2)
            counts['lines'] += 1
        for polygon in layer.iter('Polygon'):
            y.extend(float(point.attrib['y']) for point in polygon)
            counts[name] += 1
        clear[name] = round(min(y)-baseline, 6)
        edge_margin(name,clear[name])
        if name == 'B.Cu':
            module, = root.findall('.//Component[@refDes="U1"]')
            module_lands(module,layer,shapes)
            rear_clearance(layer,shapes,baseline)
            local_returns(layer)
    # Include intentional opens. J1 and J3 each add two mechanical
    # lands. The three optical targets per face are also exposed copper.
    numbered = sum(len(pins) for pins in layout['land_nets'].values())
    assert numbered == 510, ('D2 numbered lands', numbered)
    assert counts == {'lands':numbered+4+6, 'lines':layout['segments'],
                      'In1.Cu':1, 'In3.Cu':1, 'In4.Cu':1}, counts
    return clear
