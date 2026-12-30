"""Embed the partial KiCad layout and its schematic in the offline board explorer."""
import json
import sys

from bom import fields, footprints, read_board, validate
from design import HERE, OUT


def one(node, name):
    value, = fields(node, name)
    return value


def point(node, name, origin=(-100, -100)):
    # KiCad axes are already SVG axes. Convert mm about the PCB centre.
    x, y = one(node, name)
    return [round(float(x)+origin[0], 6), round(float(y)+origin[1], 6)]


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
        feature = dict(center=center, layer=one(fp,'layer')[0], pads=[])
        for rect in fields(fp, 'fp_rect'):
            feature['body'] = [*point(rect, 'start', center), *point(rect, 'end', center)]
        for pad in fields(fp, 'pad'):
            pin, kind, shape = pad[:3]
            if not any(layer.endswith('.Cu') for layer in one(pad, 'layers')):
                continue  # Standalone paste apertures
            x,y = point(pad, 'at', center)
            w,h = map(float, one(pad, 'size'))
            radius = 0
            if shape == 'custom':
                outline = polygon(one(one(pad, 'primitives'), 'gr_poly'))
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
    keepouts = [polygon(one(z,'polygon')) for z in fields(board,'zone') if fields(z,'keepout')]
    return dict(parts=parts, nets=circuit['nets'], reservations=circuit['cad_reservations'],
                outline=layout['outline'], features=features, tracks=tracks, vias=vias,
                keepouts=keepouts, missing=layout['missing'])


if __name__ == '__main__':
    page = (HERE.parents[2]/'site/board.html').read_text()
    data = json.dumps(geometry(OUT), separators=(',',':')).replace('<', r'\u003c')
    assert page.count('__BOARD__') == 1
    sys.stdout.buffer.write(page.replace('__BOARD__', data).encode('utf-8'))
