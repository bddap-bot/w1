"""W1D packaging screen. All lengths in mm. Z=0 at front copper, +Y at twelve."""
from dataclasses import dataclass
from itertools import combinations
import json
from math import cos, pi, radians, sin, tan
from pathlib import Path

import cadquery as cq
from shapely.geometry import LineString
import trimesh

OUT = Path(__file__).resolve().parents[2] / 'dist/W1D'
DARK, BLACK, IRON = '#164043', '#101e23', '#38575b'
GOLD, STEEL, GREEN = '#ffbb4e', '#b0bec3', '#057664'
BORDER = 2.8
SOLAR_W, SOLAR_H = 8, 23


def block(w, h, bottom, top, x=0, y=0, r=0, axis='Z'):
    solid = cq.Workplane('XY').box(w, h, top - bottom)
    if r:
        solid = solid.edges('|' + axis).fillet(r)
    return solid.translate((x, y, (top + bottom)/2)).val()


def bundle(shapes):
    return cq.Compound.makeCompound(list(shapes))


def overlap(a, b):
    return all(min(getattr(a, d+'max'), getattr(b, d+'max')) >
               max(getattr(a, d+'min'), getattr(b, d+'min')) + 1e-6 for d in 'xyz')


@dataclass(frozen=True)
class Screen:
    w: float = 30.30
    h: float = 26.60
    t: float = .725
    aw: float = 23.04
    ah: float = 23.04
    offset: float = 17.23
    tail: float = 13.63
    neck: float = 9.47
    tongue: float = 5.5


def artwork(cx, w, h, z):
    glyphs = {'1': [2,6,2,2,2,2,7], '0': [14,17,19,21,25,17,14],
              '8': [14,17,17,14,17,17,14], ':': [0,1,1,0,1,1,0]}
    unit = (w - 3)/25
    start = cx - 12.5*unit
    for ch in '10:08':
        n = 1 if ch == ':' else 5
        for row, bits in enumerate(glyphs[ch]):
            for x in range(n):
                if bits & (1 << (n-1-x)):
                    yield block(unit, unit, z, z+.01, start + (x+.5)*unit, (3-row)*unit)
        start += (n+1)*unit
    for i in range(31):
        yield block(.31, 1.4 if i % 5 == 0 else .75, z, z+.01,
                    cx + (i-15)*(w-4)/30, -h*.34)
    for i in range(4):
        yield block(.6, .45+i*.42, z, z+.01, cx-w/2+2.2+i*.95, h*.31+i*.21)
    for i in range(5):
        yield block(.7, 1.6, z, z+.01, cx+w/2-2.2-i, h*.333)


def export_gauge(solid, filename):
    assert solid.isValid()
    dest = OUT / (filename+'.stl')
    solid.exportStl(str(dest), .025, .12)
    mesh = trimesh.load_mesh(dest)
    assert mesh.is_volume and mesh.body_count == 1


def model(code, name, note, lcd, width, height, bridge, inset=False):
    parts, solids, tests = [], {}, {}
    assy = cq.Assembly(name=code)
    direct = not bridge
    left = 11.8-lcd.w-(BORDER if direct else 1.4)
    right = left+width
    mid, half = (left+right)/2, height/2
    edge = half-1.4
    bx, bw = mid, width-2.8
    sun_x, sun_y = right-5.6, max(-1., min(0, edge-3.8-12.25))
    if direct:
        sun_x, sun_y = right-BORDER-SOLAR_W/2, (SOLAR_H-lcd.h)/2
    pv_base = 2.1 if bridge else .10
    lens = 4.5 if bridge else 2.4
    top, bottom = lens+.6, -9.8 if inset else -12.45
    cx = 11.8-lcd.offset

    def add(label, group, color, shape, explode=0, ink=False):
        assert shape.isValid() and shape.Volume() > 0, label
        if not ink:
            assert label not in solids
            solids[label] = (shape, shape.BoundingBox(), group)
        obj = shape.translate((-mid, 0, 0))
        if not ink and group not in ('plug', 'strap'):
            rgb = [int(color[i:i+2], 16)/255 for i in (1, 3, 5)]
            assy.add(obj, name=label, color=cq.Color(*rgb, .18 if group == 'lens' else 1.))
        vs, fs = obj.tessellate(.04, .16)
        parts.append(dict(name=label, group=group, color=color, explode=explode,
                          vertices=[list(map(lambda c: round(c, 5), v.toTuple())) for v in vs],
                          faces=fs))

    def clearance(label, probe, skip=()):
        bounds = probe.BoundingBox()
        hits = [n for n, (s, b, g) in solids.items() if n not in skip
                and overlap(b, bounds) and s.intersect(probe).Volume() > 1e-6]
        assert not hits, (code, label, hits)
        tests[label] = 'clear'

    print('Building', code, flush=True)
    body = block(width, height, -8.7, lens, mid, 0, 2.6)
    cavity = block(width-2, height-2, -9, .35, mid, 0, 1.65)
    rebate = block(width-1.6, height-1.6, .30, lens+1, mid, 0, 1.16)
    shell = body.cut(cavity).cut(rebate)
    mouth = block(4, 10.1, -4.60, -.25, left, 0, 1.1, 'X')
    shell = shell.cut(mouth)
    travel = []
    key_positions = (6.4, 0, -6.4, -8.4)
    for k, y in enumerate(key_positions):
        sign = 1 if k < 3 else -1
        x = right if k < 3 else left
        key = 'Key '+str(k+1) if k < 3 else 'Reset'
        span = 4.35 if k < 3 else 2.35
        shell = shell.cut(block(4, span+.55, -3.2, -.6, x, y, .65, 'X'))
        cap = block(1.3 if k < 3 else 1, span, -2.95, -.85,
                    x-sign*(.68 if k < 3 else .83), y, .55, 'X')
        add(key, 'case', GOLD if k in (1, 3) else STEEL, cap)
        add(key+' body', 'controls', IRON, block(2.7, 3.5, -2.8, -.8, x-sign*3.1, y, .25))
        stem = block(.37, 1.3, -2.4, -1.4, x-sign*1.565, y, .2, 'X')
        add(key+' stem', 'controls', BLACK, stem)
        travel.append((key, cap.translate((-sign*.35, 0, 0)), stem.translate((-sign*.3, 0, 0))))

    holes = []
    ports = [('Barometer', 11, STEEL)] if direct else [
        ('Microphone', 13.25, BLACK), ('Barometer', 9.8, STEEL),
        ('Ambient light', 6.35, BLACK), ('Status', 3.15, GOLD)]
    for label, x, color in ports:
        shell = shell.cut(block(1.7, 4, -2.65, -.95, x, -half, .8, 'Y'))
        holes.append((label, block(1.15, 2, -2.375, -1.225, x, -half+.65, .56, 'Y')))
        add(label, 'io', color, block(2.65, 2.25, -2.65, -.8, x, -half+2.85, .2))
    windows = []
    if direct:
        shell = shell.cut(block(4, 2.2, -2.95, -1, right, -11.6, .55, 'X'))
        holes.append(('Sounder', block(3.3, 1.6, -2.55, -1.25, right-.75, -11.6, .4, 'X')))
        lamp, detector, emitter = (mid+x for x in (1.75, 8.25, 15))
        for x, z, w, h in [(lamp, -1.65, 6, 4.3), (detector, -1.95, 5, 4.25),
                           (emitter, -1.4, 3.8, 3.5)]:
            windows.append(block(w, 3, z-h/2, z+h/2, x, half, .65, 'Y'))
            shell = shell.cut(windows[-1])
    pocket_cuts = []
    if inset:
        for sign in (-1, 1):
            def tee(w, h, neck, offset, z, t):
                y = sign*(half-3.05)
                cross = block(w, h, z, z+t, mid, y, .4)
                tab = block(neck, offset, z, z+t, mid, y+sign*offset/2, .3)
                return cross.fuse(tab).clean()

            cut = tee(25.6, 2.6, 20.6, 5, -9.1, 2.4)
            pocket_cuts.append(cut)
            boss = block(27.8, 5.5, -8.7, -5.65, mid, sign*(half-2.75), .75)
            shell = shell.fuse(boss).cut(cut)
            band = tee(25, 2, 20, 16, -8.45, 1.5)
            add('Band end '+str(sign), 'strap', '#aa592b', band, -20)
        export_gauge(band.translate((-mid, -(half-3.05), 8.45)), code+'-tab')
    add('Frame', 'case', DARK, shell, 2)
    cover = block(width-.06, height-.06, lens, top, mid, 0, 2.6)
    pcb = block(bw, 2*edge, -.8, 0, bx, 0, 1.7)
    slot_w = 1.78 if direct else 2
    flex_slot = block(slot_w, lcd.neck+1.45, -2, 1, 11.9+slot_w/2, 0, .45)
    if direct:
        aisle = (11.8+sun_x-4)/2
        def mic_bore(radius, z, length):
            return cq.Solid.makeCylinder(radius, length, (aisle, -7.15, z))
        pcb = pcb.cut(mic_bore(.30, -1, 2))
        cover = cover.cut(mic_bore(.60, lens-.1, 1))
        add('Mic gasket', 'case', IRON, mic_bore(1.05, 0, lens).cut(mic_bore(.45, -.1, lens+.2)), 17)
        mic = block(3.5, 2.65, -1.9, -.8, aisle+.71, -7.15, .15)
        add('Microphone', 'io', STEEL, mic.cut(mic_bore(.1875, -1.0, .3)), -4)
        add('Mic inlet', 'io', GOLD, mic_bore(.65, 0, .03).cut(mic_bore(.30, -.1, 1)), 0, True)
        for label, y, w, h, t, color in [
                ('Ambient light', 8.25, 1.4, 1.8, .7, BLACK), ('ALS bypass', 6.43, 1, .5, .55, STEEL),
                ('RGB status', -10.8, 1.1, 1.8, .55, '#ecebd9')]:
            add(label, 'io', color, block(w, h, 0, t, aisle, y, .12), 5)
        add('Light aperture', 'io', '#64d0c8', block(.75, .76, .7, .71, aisle, 8.25, .18), 5, True)
        for i, color in enumerate(('#ff7266', '#73edb1', '#539cff')):
            add('RGB die '+str(i), 'io', color, block(.62, .29, .55, .56, aisle, -11.18+i*.38, .06), 5, True)
        # Nonconductive silkscreen above the shorter solar strip.
        mark = ('100010010', '100010110', '101010010', '101010010', '010100111')
        add('W1 mark', 'board', '#dae5cf', bundle(
            block(.40, .32, 0, .012, sun_x+(i-4)*.40, lcd.h/2-1.5+(2-j)*.32)
            for j,row in enumerate(mark) for i,pixel in enumerate(row) if pixel=='1'), ink=True)
        add('Flashlight', 'io', '#f5efe0', block(3.8, 1, -1.40, -.8, lamp, 9.90, .06), -4)
        add('Flashlight phosphor', 'io', '#ffe28b', block(2.1, .03, -1.32, -.88, lamp, 10.415), -4, True)
        add('IR receiver', 'io', '#30283d', block(3.8, 2.55, -3.1, -.8, detector, 9.4, .3), -4)
        add('IR demodulator', 'io', BLACK, block(2, 2, -1.56, -.8, detector, 6.65, .1), -4)
        add('IR transmitter', 'io', STEEL, block(3, 1.1, -2, -.8, emitter, 9.9, .1), -4)
        add('IR lens', 'io', '#886b8c', block(1.6, 1.41, -2, -.8, emitter, 11.155, .42, 'Y'), -4)
    add('Clear cover', 'lens', '#cde8f0', cover, 29)
    add('Board', 'board', GREEN, pcb.cut(flex_slot))

    panel_top = .50+lcd.t
    gx = 11.8-lcd.w/2
    add('Edge pads', 'display', IRON, bundle(block(lcd.w-3, .88, 0, .5, gx, s*(lcd.h/2-.8))
                                             for s in [-1, 1]), 6)
    add('LCD module', 'display', BLACK, block(lcd.w, lcd.h, .5, panel_top, gx), 6)
    add('Active area', 'display', '#c6d1b3', block(lcd.aw, lcd.ah, panel_top, panel_top+.01, cx), 6, True)
    add('Clock artwork', 'display', '#142724',
        bundle(artwork(cx, lcd.aw, lcd.ah, panel_top+.01)), 6, True)
    add('Edge foil', 'display', IRON, block(.65, lcd.h-2, panel_top, panel_top+.01,
                                          (11.8+cx+lcd.aw/2)/2), 6, True)
    if bridge:
        add('Solar carrier', 'solar', GREEN, block(8.55, 23.7, 1.85, 2.1, sun_x, sun_y, .4), 13)
        add('Carrier rails', 'solar', IRON,
            bundle(block(2.7, 3, 0, 1.85, 16.2, s*7.3, .22) for s in [-1, 1]), 10)
    else:
        lands = [block(7.4, 2.6, 0, pv_base, sun_x, sun_y+sign*10.8) for sign in (-1, 1)]
        add('Solar end lands', 'solar', GOLD, bundle(lands))
    pv = pv_base + 1.8
    add('SolarBIT', 'solar', BLACK, block(SOLAR_W, SOLAR_H, pv_base, pv, sun_x, sun_y, .18), 15)
    add('Cells', 'solar', '#172f50',
        bundle(block(7.3, 7.25, pv, pv+.01, sun_x, sun_y+i*7.52, .28) for i in [-1, 0, 1]), 15, True)
    add('Cell fingers', 'solar', '#acb098',
        bundle(block(7, .044, pv+.01, pv+.02, sun_x, sun_y+i*7.52+j*.55)
               for i in [-1, 0, 1] for j in range(-6, 7)), 15, True)
    add('Bus bars', 'solar', GOLD,
        bundle(block(.12, 7.23, pv+.02, pv+.03, sun_x+s*2.18, sun_y+i*7.52)
               for s in [-1, 1] for i in [-1, 0, 1]), 15, True)

    r, flat = (.60, .90) if direct else (.65, .95)
    start, end = .55, -1.2
    x0 = 11.8+flat
    bend_end = flat + pi*r + start-end-2*r
    tip = x0 - (lcd.tail-bend_end)
    path = [(11.8, start)]
    for z, first in [(start-r, 0), (end+r, pi/2)]:
        for i in range(33):
            a = first + i*pi/64
            path.append((x0+r*sin(a), z+r*cos(a)))
    path.append((tip+4.5, end))
    outline = list(LineString(path).buffer(.055, cap_style=2).exterior.coords)[:-1]
    fold = cq.Workplane('XZ').polyline(outline).close().extrude(lcd.neck/2, both=True).val()
    add('Folded tail', 'flex', '#eb9639', fold, 4)
    tongue = block(4.5, lcd.tongue, end-.15, end+.15, tip+2.25)
    add('Stiffener', 'flex', GOLD, tongue, 1)
    slot = block(3.65, 5.82, end-.20, end+.2, tip+1.48)
    add('LCD connector', 'flex', '#e8e5cf',
        block(3.8, 7, -1.8, -.8, tip+.8).cut(slot), -4)
    assert .8 <= flat < bend_end < 6 and r-.055 > .45 and lcd.tail-bend_end > 5
    tests['nominal bend mm'] = dict(start=flat, stop=round(bend_end, 3), inner=round(r-.055, 3))

    zc = -2.425
    def sleeve(length, w, h, x, radius):
        return block(length, w, zc-h/2, zc+h/2, x, 0, radius, 'X')

    sock = sleeve(6.9, 8.94, 3.25, left+3.55, 1.36)
    bore = sleeve(6.7, 8.48, 2.75, left+3.15, 1.25)
    add('USB-C shell', 'port', STEEL, sock.cut(bore), -2)
    add('USB-C contact carrier', 'port', BLACK, sleeve(5.65, 6.4, .65, left+3.675, .23), -2)
    add('USB-C retention', 'port', STEEL,
        bundle(block(3.6, 1.1, -1.12, -.8, left+3.9, s*5.02) for s in [-1, 1]), -2)
    add('Cable relief', 'plug', '#c1cbc6', sleeve(16, 14, 8, left-8.2, 2.6), -2)
    add('USB-C plug', 'plug', STEEL, sleeve(6.4, 8.25, 2.5, left+3, 1.18)
        .cut(sleeve(6.8, 7.8, 2.0, left+3, .95)), -2)
    rx = left+13.4
    add('Raytac module', 'radio', IRON, block(10.5, 15.5, -2.9, -.8, rx, edge-7.75, .25), -4)
    add('BLE antenna zone', 'radio', '#d7c8a0', block(10.5, 3.8, -2.91, -2.9, rx, edge-1.9), -4, True)
    add('Module shield', 'radio', STEEL, block(9.7, 10.5, -2.91, -2.9, rx, edge-9.5, .45), -4, True)
    for label, x, y, w, h in [('Harvester', -9.65, -5.48, 5, 5), ('Solar coil', -5, -4.9, 3.6, 3.6),
                               ('Buck boost', -1.38, -4.83, 2.5, 2.5), ('Power coil', -1.5, -8.17, 2.6, 2.6),
                               ('USB protection', -9.45, -10.3, 4.2, 3.6), ('Decoupling', -5.11, -9.8, 3.8, 5.3),
                               ('Supervisor', -1.5, -11.38, 3.3, 2.45), ('Passives', -13.5, -7.42, 2, 3.3)]:
        add(label, 'power', BLACK if 'coil' not in label else IRON,
            block(w, h, -3.05, -.8, x, y, .24), -4)
    sx, sy = (right-5.4, -11.6) if direct else (5.1, -7.68)
    add('Sounder allowance', 'io', BLACK, block(6, 5.45, -3.15, -.8, sx, sy, .85), -4)
    for label, x, y, w, h in [('Accelerometer', 2.6, 6.5, 3, 3), ('Magnetometer', 6.1, 6.5, 2.4, 2.4)]:
        add(label, 'io', IRON, block(w, h, -3.15, -.8, x, y, .25), -4)
    if direct:
        add('Pack plug', 'io', '#e8e5cf', block(3.2, 5, -3.15, -.8, 17.2, 3.25, .25), -4)
        add('NFC chip', 'radio', '#c8853b', block(3.5, 2.8, -3.1, -.8, -15.15, -12.3, .12), -4)
        add('NFC tuning', 'radio', STEEL, bundle(block(1, .5, -1.35, -.8, -12.09, y)
                                                 for y in (-12.78, -13.78)), -4)
        add('SWD and GPIO', 'io', GOLD, bundle(block(.95, .95, -.83, -.8, .95+i*1.27, -11.88-j*1.27, .22)
                                               for j in range(2) for i in range(7)))
    else:
        add('Pack plug', 'io', IRON, block(5, 3.2, -3.15, -.8, 10.1, 7.4, .25), -4)
        add('NFC contacts', 'io', IRON, block(3.9, 2.6, -3.15, -.8, 11.05, -7.7, .25), -4)
        add('SWD and GPIO', 'io', GOLD, bundle(block(1, 1, -.83, -.8, 6.95+i*1.45, -2.25+1.5*j, .2)
                                               for i in range(3) for j in range(4)), -1)

    if lcd.w > 35:
        add('Power passives allowance', 'power', IRON, block(7, 9, -3, -.8, -6.6, 5.5, .35), -4)
        add('5 V LCD supply allowance', 'power', IRON, block(7, 5, -3.05, -.8, -18.55, -8.5, .35), -4)
    px, py = mid+(.1 if direct else 1.6), -.4 if inset else -1.9
    if direct:
        supports = [(-9, -1.87), (-.05, 8.35), (13.5, 7.55), (10.2, -9.3), (1.4, -9)]
        add('Bonded supports', 'battery', '#809694',
            bundle(block(1.55, 1.55, -3.35, -.8, x, y, .15) for x,y in supports), -6)
        add('Pack adhesive', 'battery', '#dfd6ac',
            bundle(block(3.5, 14, -3.65, -3.5, px+i*7, py) for i in (-1,1)), -10)
    add('Insulation', 'battery', '#c69251', block(27.2, 20.8, -3.5, -3.35, px, py, .75), -8)
    add('150 mAh allowance', 'battery', '#a1acb7',
        block(26.02, 19.75, -7.45, -3.65, px, py, .9), -13)
    add('Pack tape', 'battery', GOLD, block(2.1, 19.35, -7.47, -7.45, px+11.7, py, .35), -13, True)
    if bridge:
        add('NFC loop allowance', 'radio', '#c8853b', block(15, 15, -8.7, -8.43, mid, -1.1, 1), -18)
    back = block(width, height, -9.8, -8.7, mid, 0, 2.6)
    if inset:
        add('Caseback', 'case', IRON, back, -24)
    else:
        arch = block(24, 12, bottom, -11.4, mid, 0, 1.4)
        for s in [-1, 1]:
            arch = arch.fuse(block(1.6, 11.7, -11.4, -9.8, mid+s*11.2, 0, .55))
        add('Caseback and strap bridge', 'case', IRON, back.fuse(arch), -24)
        add('20 mm band', 'strap', '#aa592b', block(20, height+27, -11.2, -10., mid, 0, .5), -24)

    pairs = 0
    hits = []
    for (a, (s, b, _)), (n, (t, c, _)) in combinations(solids.items(), 2):
        pairs += 1
        if overlap(b, c):
            volume = s.intersect(t).Volume()
            if volume > 1e-6:
                hits.append((a, n, round(volume, 6)))
    assert not hits, (code, hits)
    tests['body pairs screened'] = pairs
    for key, probe, stem in travel:
        skip = [key, key+' stem', key+' body']
        assert probe.distance(stem) < 1e-6 and probe.intersect(stem).Volume() < 1e-6
        clearance(key+' stroke 0.35', bundle([probe, stem]), skip)
    for label, probe in holes:
        clearance(label+' corridor', probe)
    if direct:
        clearance('Mic package entry', mic_bore(.1875, -.99, .20))
        clearance('Mic through board', mic_bore(.30, -.8, top+1))
        clearance('Mic through gasket', mic_bore(.45, 0, top+.2))
        clearance('Mic through cover', mic_bore(.60, lens, top-lens+.1))
        for face in ('Board', 'Clear cover'):
            assert solids['Mic gasket'][0].distance(solids[face][0]) < 1e-6
        tests['mic diameters from package to cover mm'] = [.375, .60, .90, 1.20]
        for label,x,y,w,h in [('Flashlight',lamp,9.85,4.3,1.5),
                              ('IR receiver',detector,9.4,4.2,2.55),
                              ('IR transmitter',emitter,9.9,3.6,1.4)]:
            clearance(label+' land envelope', block(w,h,-.85,-.8,x,y), [label,'IR lens'])
            assert y+h/2 < edge-3.8
        for label,x,y,z,angle in [('Flashlight',lamp,10.4,-1.1,3),
                                  ('IR receiver',detector,10.675,-1.95,15),
                                  ('IR lens',emitter,11.86,-1.4,9)]:
            length = half+.1-y
            clearance(f'{label} central cone {angle} deg', cq.Solid.makeCone(
                .01, .01+length*tan(radians(angle)), length, (x,y,z), (0,1,0)))
        clearance('Flashlight straight path', block(2.1,half-10.4,-1.32,-.88,lamp,(half+10.4)/2))
        glass = solids['LCD module'][1]
        panel = solids['SolarBIT'][1]
        margins = [glass.xmin-left, half-glass.ymax, half+glass.ymin,
                   panel.xmin-glass.xmax, right-panel.xmax, half+panel.ymin]
        assert all(abs(gap-BORDER)<1e-5 for gap in margins)
        tests['outer border and panel gap mm'] = BORDER
        tests['solar header mm'] = round(glass.ymax-panel.ymax, 3)
        clearance('NFC land and package envelope', block(4.5, 3.25, -3.3, -.8, -15.15, -12.30), ['NFC chip'])
        clearance('Rear test access', block(8.61, 2.25, -12, -.83, 4.76, -12.515),
                  [n for n, (_, _, group) in solids.items() if group in ('case', 'strap')])
        for optical in ('Ambient light', 'RGB status'):
            b = solids[optical][1]
            height_to_cover = lens-b.zmax
            cone = cq.Solid.makeCone(.20, .20+height_to_cover*tan(radians(20)), height_to_cover,
                                     (aisle, (b.ymax+b.ymin)/2, b.zmax))
            clearance(optical+' cone 20 deg', cone)
        for bond, a, b in [('Bonded supports', 'Board', 'Insulation'),
                           ('Pack adhesive', 'Insulation', '150 mAh allowance'),
                           ('Edge pads', 'Board', 'LCD module')]:
            for piece in solids[bond][0].Solids():
                assert all(piece.distance(solids[k][0]) < 1e-6 for k in (a,b)), bond
            tests[bond+' contact'] = 'both faces'
        for sign in (-1, 1):
            clearance('Solar access '+str(sign), block(7.4, .58, pv_base, lens, sun_x, sun_y+sign*11.8))
        clearance('Solar thickness +0.30', block(8, 23, pv, pv+.30, sun_x, sun_y))
        clearance('Front RF strip except LCD', block(bw, 3.8, 0, lens, mid, edge-1.9),
                  ['LCD module', 'Edge pads', 'Frame'])
        tests['solar gap to slot mm'] = round(sun_x-4-flex_slot.BoundingBox().xmax, 3)
        tests['solar gap to edge mm'] = round(bx+bw/2-sun_x-4, 3)
        assert min(tests['solar gap to slot mm'], tests['solar gap to edge mm']) > .1
        for k, y in enumerate(key_positions):
            key = 'Key '+str(k+1) if k < 3 else 'Reset'
            x = right+.38 if k < 3 else left-.38
            clearance(key+' uncased approach', block(3.5, 1, -2.35, -1.45, x, y),
                      ['Frame', key, 'Cable relief'])
        bare = [(k, s) for k,(s,_,g) in solids.items() if g not in ('case','lens','plug','strap')]
        bare_dims = bundle(s for _,s in bare).BoundingBox()
        tests['uncased mm'] = [round(v,3) for v in (bare_dims.xlen,bare_dims.ylen,bare_dims.zlen)]
        board_assy = cq.Assembly(name=code+' board assembly')
        for k,_ in bare:
            obj = assy.objects[k]
            board_assy.add(obj.obj, name=k, color=obj.color)
        board_assy.export(str(OUT / (code+'-board.step')))
    clearance('Pack growth 0.75', block(26.02, 19.75, -8.2, -7.45, px, py))
    clearance('Active rectangle', block(lcd.aw, lcd.ah, panel_top, lens, cx))
    clearance('Plug insertion', sleeve(7, 8.25, 2.5, left+2.7, 1.18),
              ['USB-C contact carrier', 'USB-C plug', 'Cable relief'])
    clearance('Rear RF band except antenna and plastic', block(bw, 3.8, -8.7, -.8, mid, edge-1.9),
              ['Raytac module', 'Frame', 'Band end 1', 'IR lens'])
    solar_edge = max(b.ymax for s, b, group in solids.values() if group == 'solar')
    tests['solar to RF band in plan mm'] = round(edge-3.8-solar_edge, 3)
    if inset:
        assert solar_edge < edge-3.8
    tests['nominal gaps mm'] = {a+' to '+b: round(solids[a][0].distance(solids[b][0]), 3)
                                for a,b in [('LCD module', 'Frame'), ('Folded tail', 'Board'),
                                            ('SolarBIT', 'Clear cover'), ('Insulation', 'Sounder allowance'),
                                            (('NFC chip', 'Reset body') if direct else ('150 mAh allowance', 'NFC loop allowance')),
                                            ('Key 2', 'Key 2 stem')]}
    actual = bundle(s for s, _, g in solids.values() if g not in ('plug', 'strap')).BoundingBox()
    dims = [actual.xlen, actual.ylen, actual.zlen]
    assert all(abs(a-b) < 1e-5 for a,b in zip(dims, [width, height, top-bottom])), dims
    tests.update(outside_mm=[round(d, 3) for d in dims],
                 board_mm=[round(bw, 2), round(2*edge, 2)], active_mm2=round(lcd.aw*lcd.ah, 2),
                 face_percent=round(100*lcd.aw*lcd.ah/(width*height), 1))
    print(json.dumps(tests), flush=True)
    # A solid wrist gauge avoids unsupported assumptions about fasteners and print tolerances.
    base = -8.7 if inset else -9.8
    blank = block(width, height, base, top, mid, 0, 2.6).cut(mouth)
    if inset:
        for cut in pocket_cuts:
            blank = blank.cut(cut)
        export_gauge(back.translate((-mid, 0, 9.8)), code+'-back')
    else:
        blank = blank.fuse(arch)
    if direct:
        for opening in windows:
            blank = blank.cut(opening)
        blank = blank.cut(mic_bore(.60, top-.6, 1))
        outline = block(lcd.w, lcd.h, top-.4, top+1, gx).cut(
            block(lcd.w-1, lcd.h-1, top-1, top+2, gx))
        blank = blank.cut(outline)
    blank = blank.cut(block(lcd.aw, lcd.ah, top-.45, top+1, cx))
    blank = blank.cut(block(SOLAR_W, SOLAR_H, top-.45, top+1, sun_x, sun_y))
    export_gauge(blank.translate((-mid, 0, -base if inset else -bottom)), code+'-gauge')
    assy.export(str(OUT / (code+'.step')))
    (OUT / (code+'.json')).write_text(json.dumps(tests, indent=2)+'\n')
    return dict(id=code, name=name, description=note, width=width, height=height, bare=tests.get('uncased mm'),
                depth=round(top-bottom, 3), parts=parts)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True, parents=True)
    small = Screen()
    large = Screen(41.46, 31, .725, 36.36, 27.60, 21.78)
    variants = [
        model('D1', 'D1 · Compact', '1.28″ • Solar strip above the inactive glass edge.', small, 39.4, 28.8, True),
        model('D2', 'D2 · Direct', 'Front microphone inlet, light sensor and RGB indicator. Flashlight and infrared face the 12 o’clock edge.',
              small, small.w+SOLAR_W+3*BORDER, small.h+2*BORDER, False, inset=True),
        model('D3', 'D3 · Wide', '1.8″ • Inset strap ends and a 5 V display rail.', large, 50.6, 33.4, True, inset=True),
    ]
    assert all(v['name'].startswith(v['id']) for v in variants)
    (OUT/'scene.json').write_text(json.dumps(dict(variants=variants), separators=(',', ':')))
