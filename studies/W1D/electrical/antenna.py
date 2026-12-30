"""Measure the full-width Raytac exclusion in KiCad's refilled IPC-2581 export."""
from collections import Counter
from math import isclose
from xml.etree import ElementTree


def pad_reach(shape, transform):
    """Conservative half-span along Y for the orthogonal pads on D2."""
    angle = 0
    if transform is not None:
        assert set(transform.attrib) == {'rotation'}
        angle = float(transform.attrib['rotation'])
    assert angle % 90 == 0
    if shape.tag == 'Circle':
        return float(shape.attrib['diameter']) / 2
    if shape.tag in ('RectCenter', 'RectRound'):
        return float(shape.attrib['width' if angle % 180 else 'height']) / 2
    assert shape.tag == 'Contour'
    polygon, = shape
    assert polygon.tag == 'Polygon' and all(p.tag in ('PolyBegin','PolyStepSegment') for p in polygon)
    return max(abs(float(p.attrib['x' if angle % 180 else 'y'])) for p in polygon)


def verify(path, copper, layout):
    # Only support the subset produced by the project. Require explicit
    # review of new primitives, layer transforms, or a different convention.
    root = ElementTree.parse(path).getroot()
    for element in root.iter():
        element.tag = element.tag.split('}')[-1]
    assert root.tag == 'IPC-2581' and root.get('revision') == 'C'
    for tag in ('CadHeader','DictionaryStandard','DictionaryLineDesc'):
        assert root.find('.//'+tag).get('units') == 'MILLIMETER'
    conductors = [n.get('name') for n in root.iter('Layer') if n.get('layerFunction') == 'CONDUCTOR']
    assert tuple(conductors) == copper
    shapes = {n.attrib['id']:n[0] for n in root.iter('EntryStandard')}
    layers = list(root.iter('LayerFeature'))
    edge, = [n for n in layers if n.get('layerRef') == 'Edge.Cuts']
    # Left and right corner radii eat 1.2 mm each at the straight edge.
    baseline, = [float(l.get('startY')) for l in edge.iter('Line')
                 if l.get('startY') == l.get('endY')
                 and isclose(abs(float(l.get('endX'))-float(l.get('startX'))),43.5)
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
        assert clear[name] >= 3.80, (name,clear[name])
    # 507 numbered pads plus exposed fiducials and unnumbered contacts.
    assert counts == {'lands':517,'lines':layout['segments'],'In1.Cu':1,'In3.Cu':1,'In4.Cu':1}
    print('Antenna edge to nearest copper in mm, IPC-2581',clear)
    return clear
