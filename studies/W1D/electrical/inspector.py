"""Embed the D2 KiCad layout and its schematic in the offline board explorer."""
import csv
import json
import sys

from bom import CONTACTS, fields, footprints, read_board, validate
from design import HERE, OUT


def one(node, name):
    value, = fields(node, name)
    return value


def point(node, name, origin=(-100, -100), angle=0):
    # KiCad axes are already SVG axes. The design datum stays at (100,100) mm as the outline changes.
    x, y = map(float, one(node, name)[:2])
    x,y = {0:(x,y), 90:(y,-x), -90:(-y,x), 180:(-x,-y)}[angle]
    return [round(x+origin[0], 6), round(y+origin[1], 6)]


def rotation(node):
    coords = one(node, 'at')
    return int(coords[2]) if len(coords) == 3 else 0


def polygon(node, datum=0):
    # Footprint primitives use local coordinates. Zones are board-absolute.
    return [[round(float(x)-datum,6),round(float(y)-datum,6)]
            for x,y in fields(one(node,'pts'), 'xy')]


def assembly(folder, parts, actual):
    """Use the same review tables included alongside the offline explorer."""
    with (folder/'BOM-review.csv').open(encoding='utf-8', newline='') as stream:
        groups = {row['Group']: row for row in csv.DictReader(stream)}
    details = {}
    with (folder/'placement-audit.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            ref, group = row['Reference'], row['Group']
            item = groups[group]
            assert ref not in details and ref in item['References'].split()
            assert row['Design entry'] == parts[ref]['value']
            assert (item['Draft footprint'], row['Side']) == actual[ref]
            details[ref] = dict(group=group, maker=item['Manufacturer'],
                                code=item['Manufacturer part number'],
                                status=item['Qualification status'],
                                note=row['Specific checks'])
    assert details.keys() == parts.keys() - CONTACTS
    return details


def geometry(folder):
    board = read_board((folder/'W1D.kicad_pcb').read_text())
    layout = json.loads((folder/'layout.json').read_text())
    circuit = json.loads((folder/'design.json').read_text())
    parts = circuit['parts']
    actual = validate(parts, layout, footprints(board))
    features = {}
    for fp in footprints(board):
        ref, = [v[1] for v in fields(fp,'property') if v[0] == 'Reference']
        center = point(fp, 'at')
        angle = rotation(fp)
        feature = dict(center=center, layer=one(fp,'layer')[0], pads=[])
        for rect in fields(fp, 'fp_rect'):
            a,b = point(rect, 'start', center, angle), point(rect, 'end', center, angle)
            feature['body'] = [min(a[0],b[0]), min(a[1],b[1]), max(a[0],b[0]), max(a[1],b[1])]
        for pad in fields(fp, 'pad'):
            pin, kind, shape = pad[:3]
            if not any(layer.endswith('.Cu') for layer in one(pad, 'layers')):
                continue  # Standalone paste apertures
            x,y = point(pad, 'at', center, angle)
            assert rotation(pad) == angle
            w,h = map(float, one(pad, 'size'))
            if abs(angle) == 90:
                w,h = h,w
            radius = 0
            if shape == 'custom':
                assert not angle
                primitives = one(pad, 'primitives')
                if fields(primitives, 'gr_circle'):
                    circle = one(primitives, 'gr_circle')
                    assert one(circle,'fill') == ['no']
                    cx,cy = point(circle,'center',(x,y))
                    ex,ey = point(circle,'end',(x,y))
                    r = ((cx-ex)**2+(cy-ey)**2)**.5
                    width = float(one(circle,'width')[0])
                    x,y = cx,cy
                    outline = dict(ring=[round(r+width/2,6),round(r-width/2,6)])
                else:
                    outline = polygon(one(primitives, 'gr_poly'))
            else:
                if shape == 'roundrect':
                    radius = min(w,h)*float(one(pad, 'roundrect_rratio')[0])
                elif shape == 'circle':
                    assert w == h
                    radius = w/2
                else:
                    assert shape == 'rect', shape
                outline = [w,h,radius]
            feature['pads'].append([pin,x,y,outline])
            if kind == 'np_thru_hole':
                feature['hole'] = True
        features[ref] = feature

    tracks = [[one(s,'net')[0], one(s,'layer')[0], float(one(s,'width')[0]),
               *point(s,'start'), *point(s,'end')] for s in fields(board, 'segment')]
    vias = [[one(v,'net')[0], *point(v,'at'), float(one(v,'size')[0]), float(one(v,'drill')[0])]
            for v in fields(board, 'via')]
    assert len(tracks) == layout['segments'] and len(vias) == layout['vias']
    assert parts.keys() <= features.keys(), 'Every circuit reference needs a footprint'
    copper = [layer[1] for layer in one(board,'layers') if layer[1].endswith('.Cu')]
    signals = {'F.Cu','In2.Cu','In3.Cu','B.Cu'}
    planes, keepouts = {}, []
    for zone in fields(board,'zone'):
        if fields(zone,'keepout'):
            layers = one(zone,'layers') if fields(zone,'layers') else one(zone,'layer')
            assert set(layers) <= set(copper)
            keepouts.append(dict(name=one(zone,'name')[0], layers=layers,
                                 path=polygon(one(zone,'polygon'),100)))
        else:
            planes[one(zone,'layer')[0]] = one(zone,'net')[0]
    assert planes == {'In1.Cu':'GND', 'In3.Cu':'V3', 'In4.Cu':'GND'}
    assert set(copper) == signals | planes.keys()
    assert all(t[1] in signals for t in tracks), 'A routed layer is hidden'
    thickness = float(one(one(board,'general'),'thickness')[0])
    spacing = layout['assembly_spacing']
    assert spacing['family'].keys() | set(spacing['unclassified']) == parts.keys() - CONTACTS
    placement = spacing['placement']
    assert placement['nearest'].keys()==parts.keys()-CONTACTS
    for a,row in placement['nearest'].items():
        assert features[a]['layer']==features[row['other']]['layer'] and row['gap_mm'] > 0
    for row in spacing['below_guide']:
        a,b = row['refs']
        assert features[a]['layer'] == features[b]['layer'] and row['gap_mm'] < row['guide_mm']
    return dict(parts=parts, assembly=assembly(folder, parts, actual), spacing=spacing,
                nets=circuit['nets'], outline=layout['outline'], thickness=thickness,
                features=features, tracks=tracks, vias=vias, keepouts=keepouts, planes=planes)


if __name__ == '__main__':
    page = (HERE.parents[2]/'site/board.html').read_text()
    data = json.dumps(geometry(OUT), separators=(',',':')).replace('<', r'\u003c')
    assert page.count('__BOARD__') == 1
    sys.stdout.buffer.write(page.replace('__BOARD__', data).encode('utf-8'))
