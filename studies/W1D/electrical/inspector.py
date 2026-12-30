"""Embed the partial KiCad layout and its schematic in the offline board explorer."""
import json
import sys

from bom import fields, footprints, read_board, validate
from design import HERE, OUT


def one(node, name):
    value, = fields(node, name)
    return value


def point(node, name, origin=(-100, -100), angle=0):
    # KiCad axes are already SVG axes. Convert mm about the PCB centre.
    x, y = map(float, one(node, name)[:2])
    x,y = {0:(x,y), 90:(y,-x), -90:(-y,x), 180:(-x,-y)}[angle]
    return [round(x+origin[0], 6), round(y+origin[1], 6)]


def rotation(node):
    coords = one(node, 'at')
    return int(coords[2]) if len(coords) == 3 else 0


def polygon(node):
    return [[float(x), float(y)] for x,y in fields(one(node,'pts'), 'xy')]


def geometry(folder):
    board = read_board((folder/'W1D.kicad_pcb').read_text())
    layout = json.loads((folder/'layout.json').read_text())
    circuit = json.loads((folder/'design.json').read_text())
    parts = circuit['parts']
    validate(parts, layout, footprints(board))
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
    keepouts = [dict(name=one(z,'name')[0], layers=one(z,'layers'), path=polygon(one(z,'polygon')))
                for z in fields(board,'zone') if fields(z,'keepout')]
    return dict(parts=parts, nets=circuit['nets'], reservations=circuit['cad_reservations'],
                outline=layout['outline'], features=features, tracks=tracks, vias=vias,
                keepouts=keepouts, missing=layout['missing'])


if __name__ == '__main__':
    page = (HERE.parents[2]/'site/board.html').read_text()
    data = json.dumps(geometry(OUT), separators=(',',':')).replace('<', r'\u003c')
    assert page.count('__BOARD__') == 1
    sys.stdout.buffer.write(page.replace('__BOARD__', data).encode('utf-8'))
