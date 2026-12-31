"""W1D packaging screen. All lengths in mm. Z=0 at front copper, +Y at twelve."""
from dataclasses import dataclass
from itertools import combinations
import json
from math import cos, pi, radians, sin, tan
from pathlib import Path

import cadquery as cq
from shapely.geometry import LineString
from enclosure import kit
import flex
from electrical.optics import LANDS

OUT = Path(__file__).resolve().parents[2] / 'dist/W1D'
DARK, BLACK, IRON = '#164043', '#101e23', '#38575b'
GOLD, STEEL, GREEN = '#ffbb4e', '#b0bec3', '#057664'
BORDER = 2.8
DATUM_X = 11.8  # Right end of the mounting area in model coordinates.
SOLAR_W, SOLAR_H = 8, 23
EXTENSION = 2.0  # Keep the existing electrical datum and grow north and east.
PCB_RADIUS = .80
J3_FACE = -.8-4.15  # Rear board face minus the mated JST SUH height.


def block(w, h, bottom, top, x=0, y=0, r=0, axis='Z'):
    solid = cq.Workplane('XY').box(w, h, top - bottom)
    if r:
        solid = solid.edges('|' + axis).fillet(r)
    return solid.translate((x, y, (top + bottom)/2)).val()


def bundle(shapes):
    return cq.Compound.makeCompound(list(shapes))


def pack_leads(x, tails, end):
    # Preformed cable study. Each wire leaves the housing along -Z, turns
    # toward three and loops back to the pack. Exit X is an assumption.
    wires, lengths, exits = [], [], []
    radius = 1.85
    z = J3_FACE-.40
    level = z-radius
    # The northernmost wire takes the inner turn. Return order reverses
    # at the pack edge, so pin 1 ends nearest twelve without a crossover.
    turn, cy = x+2.20, tails[-1]+radius
    for tail in tails:
        r = cy-tail
        a, b = (x,tail,J3_FACE), (x,tail,z)
        c, d = (x+radius,tail,level), (turn,tail,level)
        e, f = (turn,cy+r,level), (end,cy+r,level)
        arc = radius/2**.5
        path = cq.Wire.assembleEdges([
            cq.Edge.makeLine(a,b),
            cq.Edge.makeThreePointArc(b, (x+radius-arc,tail,z-arc), c),
            cq.Edge.makeLine(c,d),
            cq.Edge.makeThreePointArc(d, (turn+r,cy,level), e),
            cq.Edge.makeLine(e,f)])
        lengths.append(round(path.Length(),2))
        exits.append(round(f[1],2))
        wires.append(cq.Workplane('XY', origin=a).circle(.30).sweep(path).val())
    assert min(a.distance(b) for a,b in combinations(wires,2)) >= .199
    return bundle(wires), lengths, exits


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


def model():
    lcd = Screen()
    width = lcd.w + SOLAR_W + 3*BORDER + EXTENSION
    height = lcd.h + 2*BORDER + EXTENSION
    code = 'D2'
    parts, solids, tests = [], {}, {}
    assy = cq.Assembly(name=code)
    left = DATUM_X-lcd.w-BORDER
    right = left+width
    # Mid is the electrical X origin. The new case centre is (1,1)
    # relative to this datum, leaving the slot, solar lands and J2 fixed.
    bx, by = (left+right)/2, EXTENSION/2
    mid = bx-EXTENSION/2
    north, south = by+height/2, by-height/2
    edge, base = north-1.4, south+1.4
    bw, bh = width-2.8, height-2.8
    sun_x, sun_y = DATUM_X+BORDER+SOLAR_W/2, (lcd.h-SOLAR_H)/2
    pv_base, lens = .10, 2.8
    top, bottom = lens+.6, -9.8
    cx = flex.EXIT_X-lcd.offset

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
    body = block(width, height, -8.7, lens, bx, by, 2.6)
    # Offset the board outline for the cavity and the outer case for
    # the bezel. Independent radii can pinch the wall at 45 degrees.
    cavity = block(width-2, height-2, -9, .35, bx, by, PCB_RADIUS+.40)
    rebate = block(width-1.6, height-1.6, .30, lens+1, bx, by, 1.80)
    shell = body.cut(cavity).cut(rebate)
    # Move port and opening together to clear the four-pad reset switch.
    usb_y = -.5
    mouth = block(4, 10.1, -4.60, -.25, left, usb_y, 1.1, 'X')
    shell = shell.cut(mouth)
    travel = []
    key_positions = (3.45, -2.35, -8.15, 8.275)
    proud = .60  # thumb surface beyond the wall, preserving the tip gap
    for k, y in enumerate(key_positions):
        sign = 1 if k < 3 else -1
        x = right if k < 3 else left
        key = 'Key '+str(k+1) if k < 3 else 'Reset'
        span = 3.85 if k < 3 else 2.35
        shell = shell.cut(block(4, span+.55, -3.2, -.6, x, y, .65, 'X'))
        reach = proud if k < 3 else -.33
        cap = block(1.33+reach, span, -2.95, -.85,
                    x+sign*(reach-1.33)/2, y, .55, 'X')
        add(key, 'case', GOLD if k in (1, 3) else STEEL, cap)
        # EVQP7J01P, excluding leads. Preserve the tip 0.02 beyond the board.
        add(key+' body', 'controls', IRON, block(2.9, 3.5, -2.15, -.8, x-sign*3.48, y, .12))
        stem = block(.65, 1.7, -2.025, -.925, x-sign*1.705, y, .2, 'X')
        add(key+' stem', 'controls', BLACK, stem)
        # Nominal switch travel plus a separate CAD-only overshoot screen.
        for stroke in (.20, .30):
            travel.append((key, stroke, cap.translate((-sign*(.05+stroke), 0, 0)),
                           stem.translate((-sign*stroke, 0, 0))))

    # Offset the pressure vent toward the lamp to preserve the web beside
    # the IR window. U11 stays put. Keep the air probe within its span.
    vent_x = 10.62
    assert abs(vent_x-10.97)+1.15/2 <= 1
    shell = shell.cut(block(1.7, 4, -2.65, -.95, vent_x, north, .8, 'Y'))
    add('Barometer', 'io', STEEL, block(2.65, 2.25, -2.65, -.8, 10.97, north-3.25, .2))
    # Recess the inner corner around the maximum piezo body. Keep the
    # same 0.65 wall as the button lips and preserve the outer silhouette.
    relief = block(width-1.30, height-1.30, -4.25, .35, bx, by, 1.95)
    shell = shell.cut(relief.intersect(block(8, 13, -4.35, .40, right-3, 12.25)))
    # Recess only the radio span. Two stops on the straight board
    # edge take registration loads instead of the overhanging module.
    rx = left+13.4
    # 0.55 mm wall over the antenna. Preserve both corner stops.
    shell = shell.cut(block(13.1, 1.45, -4.25, .35, rx, south+.55+1.45/2))
    for x in (-19.55, 21.55):
        shell = shell.fuse(block(2.0, .60, -1.85, .30, mid+x, base-.50))
    # A rear-facing piezo opens into the space below the board. Leave
    # that air path open to the side even when the back is installed.
    shell = shell.cut(block(4, 3.0, -5.45, -3.45, right, 13.95, .55, 'X'))
    lamp, detector, emitter = (mid+x for x in (-5.30, -11.15, 12.22))
    windows = [(detector, -1.95, 4.6, 4.25), (lamp, -1.65, 5.2, 4.3),
               (emitter, -1.4, 3.8, 3.5)]
    webs = [x2-x1-(w1+w2)/2 for (x1,_,w1,_),(x2,_,w2,_) in zip(windows, windows[1:])]
    webs += [emitter-1.9-vent_x-.85, vent_x-.85-lamp-2.60]  # pressure vent
    tests['minimum edge window web mm'] = round(min(webs), 3)
    assert min(webs) >= .89
    for x, z, w, h in windows:
        shell = shell.cut(block(w, 3, z-h/2, z+h/2, x, north, .65, 'Y'))

    for sign in (-1, 1):
        def tee(w, h, neck, offset, z, t):
            y = by+sign*(height/2-3.05)
            cross = block(w, h, z, z+t, bx, y, .4)
            tab = block(neck, offset, z, z+t, bx, y+sign*offset/2, .3)
            return cross.fuse(tab).clean()

        cut = tee(25.6, 2.6, 20.6, 5, -9.1, 2.4)
        boss = block(27.8, 5.25, -8.7, -5.65, bx, by+sign*(height/2-2.625), .75)
        shell = shell.fuse(boss).cut(cut)
        band = tee(25, 2, 20, 16, -8.45, 1.5)
        add('Band end '+str(sign), 'strap', '#aa592b', band, -20)
    add('Frame', 'case', DARK, shell, 2)
    cover = block(width-.06, height-.06, lens, top, bx, by, 2.6)
    pcb = block(bw, bh, -.8, 0, bx, by, PCB_RADIUS)

    # Compare complete CAD profiles, including all four arcs. These
    # are the uncut sections, before local reliefs, stops and windows.
    def planar_rim(shape):
        top_face = max(shape.Faces(), key=lambda f: f.Center().z)
        return top_face.outerWire().translate((0, 0, -top_face.Center().z))

    case_rim, cavity_rim, bezel_rim, board_rim = map(planar_rim, (body, cavity, rebate, pcb))
    for label, outside, inside, limit in [
        ('PCB to plain cavity', cavity_rim, board_rim, .40),
        ('PCB through bezel', bezel_rim, board_rim, .40),
        ('plain cavity wall', case_rim, cavity_rim, .80),
        ('plain bezel wall', case_rim, bezel_rim, .80),
    ]:
        gap = outside.distance(inside)
        tests[label+' mm'] = round(gap, 4)
        assert gap >= limit-1e-6, (label, gap)
    slot_w = flex.SLOT_RIGHT-flex.SLOT_LEFT
    flex_slot = block(slot_w, 2*flex.SLOT_HALF, -2, 1, flex.SLOT_LEFT+slot_w/2, 0, flex.SLOT_RADIUS)
    aisle = (DATUM_X+sun_x-4)/2

    def mic_bore(radius, z, length):
        return cq.Solid.makeCylinder(radius, length, (aisle, 7.15, z))

    pcb = pcb.cut(mic_bore(.30, -1, 2)).cut(flex_slot)
    cover = cover.cut(mic_bore(.60, lens-.1, 1))
    add('Mic gasket', 'case', IRON, mic_bore(1.05, 0, lens).cut(mic_bore(.45, -.1, lens+.2)), 17)
    mic = block(3.5, 2.65, -1.9, -.8, aisle+.71, 7.15, .15)
    add('Microphone', 'io', STEEL, mic.cut(mic_bore(.1875, -1.0, .3)), -4)
    add('Mic inlet', 'io', GOLD, mic_bore(.65, 0, .03).cut(mic_bore(.30, -.1, 1)), 0, True)
    for label, y, w, h, t, color in [
            ('Ambient light', -8.55, 1.35, 2.10, 1.1, BLACK), ('ALS bypass', -6.43, 1.05, .55, .55, STEEL),
            ('RGB status', 10.8, 1.1, 1.8, .65, '#ecebd9')]:
        add(label, 'io', color, block(w, h, 0, t, aisle, y, .12), 5)
    add('Light aperture', 'io', '#64d0c8', block(.29, .36, 1.1, 1.11, aisle, -8.55, .03), 5, True)
    for i, color in enumerate(('#ff7266', '#73edb1', '#539cff')):
        add('RGB die '+str(i), 'io', color, block(.62, .29, .65, .66, aisle, 10.42+i*.38, .06), 5, True)
    # Nonconductive silkscreen below the shorter solar strip.
    mark = ('100010010', '100010110', '101010010', '101010010', '010100111')
    add('W1 mark', 'board', '#dae5cf', bundle(
        block(.40, .32, 0, .012, sun_x+(i-4)*.40, -lcd.h/2+1.5+(2-j)*.32)
        for j,row in enumerate(mark) for i,pixel in enumerate(row) if pixel=='1'), ink=True)
    add('Flashlight', 'io', '#f5efe0', block(3.8, 1, -1.40, -.8, lamp, 15.45, .06), -4)
    add('Flashlight phosphor', 'io', '#ffe28b', block(2.1, .03, -1.32, -.88, lamp, 15.965), -4, True)
    add('IR receiver', 'io', '#30283d', block(3.8, 2.55, -3.1, -.8, detector, 14.9, .3), -4)
    add('IR demodulator', 'io', BLACK, block(2, 2, -1.56, -.8, detector-.37, 12.35, .1), -4)
    add('IR transmitter', 'io', STEEL, block(3, 1.1, -2, -.8, emitter, 14.88, .1), -4)
    add('IR lens', 'io', '#886b8c', block(1.6, 1.41, -2, -.8, emitter, 16.135, .42, 'Y'), -4)
    add('Clear cover', 'lens', '#cde8f0', cover, 29)
    add('Board', 'board', GREEN, pcb)

    panel_top = .50+lcd.t
    gx = flex.EXIT_X-lcd.w/2
    # Keep the adhesive registered to the board, clear of the fiducials.
    pad_x = DATUM_X-lcd.w/2
    assert 1.50-abs(gx-pad_x) >= 1.15-1e-6
    assert abs(flex.EXIT_X-mid-9.40) < 1e-6 and abs(pad_x-mid+5.40) < 1e-6
    add('Edge pads', 'display', IRON, bundle(block(lcd.w-3, .88, 0, .5, pad_x, s*(lcd.h/2-.8))
                                             for s in [-1, 1]), 6)
    add('LCD module', 'display', BLACK, block(lcd.w, lcd.h, .5, panel_top, gx), 6)
    add('Active area', 'display', '#c6d1b3', block(lcd.aw, lcd.ah, panel_top, panel_top+.01, cx), 6, True)
    add('Clock artwork', 'display', '#142724',
        bundle(artwork(cx, lcd.aw, lcd.ah, panel_top+.01)), 6, True)
    add('Edge foil', 'display', IRON, block(.65, lcd.h-2, panel_top, panel_top+.01,
                                          (flex.EXIT_X+cx+lcd.aw/2)/2), 6, True)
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

    def folded_tail(profile):
        line = LineString(profile.points)
        assert line.is_simple
        outline = list(line.buffer(flex.HALF_THICKNESS, cap_style=2).exterior.coords)[:-1]
        return cq.Workplane('XZ').polyline(outline).close().extrude(lcd.neck/2, both=True).val()

    assert abs(solids['LCD module'][1].xmax-flex.EXIT_X) < 1e-6
    profile = flex.path(lcd.tail)
    add('Folded tail', 'flex', '#eb9639', folded_tail(profile), 4)
    tip, end = flex.TIP_X, flex.END_Z
    tongue = block(flex.STIFFENER, lcd.tongue, end-.15, end+.15, tip+flex.STIFFENER/2)
    add('Stiffener', 'flex', GOLD, tongue, 1)
    insertion = flex.INSERTION
    slot = block(2, 5.82, end-.20, end+.20, tip+.9)
    add('LCD connector', 'flex', '#e8e5cf',
        block(3.8, 7.15, -1.9, -.8, tip+insertion-1.9).cut(slot), -4)
    assert abs(solids['LCD connector'][1].xmax-tip-insertion) < 1e-6
    tests['J1 insertion mm'] = insertion
    tests['nominal bend mm'] = dict(start=round(profile.start, 3), stop=round(profile.stop, 3),
                                     inner=flex.RADIUS-flex.HALF_THICKNESS)

    # GCT USB4135 A2. Nominal mating axis 1.68 below the rear board face.
    zc = -.8-1.68
    def sleeve(length, w, h, x, radius, z=zc):
        return block(length, w, z-h/2, z+h/2, x, usb_y, radius, 'X')

    lip = left+.05
    sock = sleeve(6.9, 8.94, 3.25, lip+3.45, 1.36, -.8-3.25/2)
    bore = sleeve(6.7, 8.34, 2.56, lip+3.05, 1.25)
    add('USB-C shell', 'port', STEEL, sock.cut(bore), -2)
    add('USB-C contact carrier', 'port', BLACK, sleeve(5.65, 6.69, .70, lip+3.575, .23), -2)
    add('USB-C retention', 'port', STEEL,
        bundle(block(w, 1.10, -1.12, -.8, lip+x, usb_y+s*5.02)
               for x,w in ((2.85,1.10),(6.43,.95)) for s in (-1,1)), -2)
    # GCT's seated reference plug has 6.65 projection and 1.85 exposed.
    seat = lip-1.85
    add('Cable relief', 'plug', '#c1cbc6', sleeve(16, 14, 8, seat-8, 2.6), -2)
    add('USB-C plug', 'plug', STEEL, sleeve(6.65, 8.25, 2.5, seat+3.325, 1.18)
        .cut(sleeve(7, 7.8, 2.0, seat+3.325, .95)), -2)
    tests['USB boot to wall mm'] = round(left-seat,3)
    assert tests['USB boot to wall mm'] >= 1.70
    # Raytac K p.7. Keep the pad datum and the PCB exclusion fixed.
    # Grow the maximum body symmetrically and allow .10 solder lift.
    radio = block(10.70, 15.70, -3.15, -.8, rx, base+7.75)
    add('Raytac module', 'radio', IRON, radio, -4)
    add('BLE antenna zone', 'radio', '#d7c8a0', block(10.5, 3.8, -3.16, -3.15, rx, base+1.9), -4, True)
    add('Module shield', 'radio', STEEL, block(9.7, 10.5, -3.16, -3.15, rx, base+9.5, .45), -4, True)
    for label, x, y, w, h in [('Harvester', -8.85, 6.06, 5, 5), ('Solar coil', -4.84, 6.14, 1.8, 2.2),
                               ('Buck boost', -.80, 5.50, 2.6, 2.6), ('Power coil', -.80, 8.10, 2.2, 1.8)]:
        add(label, 'power', BLACK if 'coil' not in label else IRON,
            block(w, h, -3.05, -.8, x, y, .24), -4)
    # Buffer lead spans and molded projections. Reserve 0.10 mm solder lift.
    for name, x, y, leads, mold, low, high, offset in [
        ('Microphone clock buffer',22.25,-1,(2.15,2.4),(2.65,1.9),0,1.20,5),
        ('Microphone and IR buffer',22.25,7.2,(2.15,2.4),(2.45,1.7),0,1.20,5),
        ('IR supply switch',14.25,-8.925,(3,3.05),(2.25,3.55),-2.35,-.8,-4),
    ]:
        base_body = block(*leads, low, high, mid+x, y, .05)
        flash = block(*mold, low, high, mid+x, y, .05)
        add(name, 'io', IRON, base_body.fuse(flash).clean(), offset)
    for name, x, y, w, h, t, front in [
        ('Clock buffer bypass', 22.25, 1.4, 1.05, .55, .65, True),
        ('Clock input bias', 22.25, -3.5, 1.05, .55, .50, True),
        ('Data buffer bypass', 22.05, 4.7, 1.05, .55, .65, True),
        ('Microphone data bias', 22.9, 10.2, .55, 1.05, .50, True),
        ('IR input bias', 21.6, 10.2, .55, 1.05, .50, True),
        ('Microphone data resistor', 22.9, 3.05, .55, 1.05, .50, True),
        ('IR data resistor', 21.6, 3.05, .55, 1.05, .50, True),
        ('IR switch bypass', 17.23, -7.75, 1.05, .55, .65, False),
        ('IR ramp capacitor', 11.8, -9.62, .55, 1.05, .65, False),
        ('IR enable bias', 10.99, -9.62, .55, 1.05, .50, False),
    ]:
        low, high = (0,t) if front else (-.8-t,-.8)
        add(name, 'io', STEEL, block(w,h,low,high,mid+x,y,.05), 5 if front else -4)
    # Maximum TDK bodies with 0.10 mm allowed for solder lift. Derive
    # the positions of the rear lands from these reservations.
    add('V3 reservoir', 'power', IRON, block(3.5, 1.9, -2.80, -.8, mid-3.35, 10.25, .08), -4)
    add('Microphone bypass', 'power', IRON, block(3.4, 1.8, -2.70, -.8, mid+11.96, 9.64, .08), -4)
    add('USB protection', 'power', BLACK, block(2.1, 2.1, -1.95, -.8, mid-17.72, -8.90, .12), -4)
    add('Charge switch', 'power', BLACK, block(2.1, 2.1, -1.75, -.8, mid-17.02, 8.48, .12), -4)
    # C13 case A maximum height 1.8 mm plus 0.10 mm trial solder lift.
    add('USB reservoir', 'power', IRON, block(1.8, 3.4, -2.7, -.8, mid-15.125, 3.015, .08), -4)
    # NDKX01-00010-002 p. 4. Bound the package at maximum size and
    # add 0.10 mm for the solder joint.
    add('Watch crystal', 'io', STEEL, block(1.70, 1.10, -1.40, -.8, mid-12.27, 2.01), -4)
    # Maximum TPS3840 DBV body and the two local 0402 capacitors on the rear.
    add('Supervisor', 'power', IRON, block(3.05, 3, -2.25, -.8, mid+8.05, -7.75, .12), -4)
    for name,x,y in [('Supervisor bypass', 8.45, -5.40), ('Supervisor delay', 7.50, -10.10)]:
        add(name, 'power', STEEL, block(1.05, .55, -1.35, -.8, mid+x, y, .05), -4)
    # PUI SMTB-0940-T-3V-R p. 3, maximum planform and height plus
    # 0.10 solder allowance. The drawing does not dimension the port centre.
    sx, sy = mid+18.87, 11.15
    port_x, port_y = sx+3, sy+3
    piezo = block(9.30, 9.30, -3.20, -.8, sx, sy)
    assert abs(piezo.distance(pcb)) < 1e-6
    # Sweep both placement axes independently. Bound the extra projection
    # of a rotated square along either axis by its maximum support.
    theta = radians(.25)
    span = 9.30*(cos(theta)+sin(theta)) + 2*.10
    sweep = block(span, span, -.80, 0, sx, sy)
    assert sweep.cut(pcb).Volume() < 1e-6
    # Measure to the curved perimeter and every opening on the actual
    # solid. Containment alone misses a board routed 0.20 inward.
    def rim_gap(shape):
        return min(e.distance(shape) for e in pcb.Edges() if e.BoundingBox().zmin > -1e-6)
    nominal = rim_gap(block(9.30, 9.30, -.80, 0, sx, sy))
    remaining = rim_gap(sweep)-.20
    tests['sounder to routed edge mm'] = dict(nominal=round(nominal,4), xy_each=.10,
                                              yaw_deg=.25, edge=.20, remaining=round(remaining,4))
    assert remaining >= .10, tests['sounder to routed edge mm']
    hole = cq.Solid.makeCylinder(.25, .30, (port_x, port_y, -3.30))
    add('Sounder allowance', 'io', BLACK, piezo.cut(hole), -4)
    for label, x, y, w, h in [('Accelerometer', 2.6, -6.5, 3.15, 3.15), ('Magnetometer', 6.1, -6.5, 2.4, 2.4)]:
        add(label, 'io', IRON, block(w, h, -3.15, -.8, x, y, .25), -4)
    # Illustrative rear-face dot directly over U7 land 1. Seen from
    # the glass this corner is at positive X, positive Y.
    ax = solids['Accelerometer'][1]
    add('U7 orientation dot', 'io', '#e1e7d4',
        cq.Solid.makeCylinder(.20, .01, (ax.center.x+1.225, ax.center.y+1, ax.zmin-.01)),
        -4, True)
    # JST SUH pp. 1–2, top-entry BM04B-SURS-TF with plain SUHR-04V-S.
    # Bound both pieces by the full header footprint and mated height.
    plug_x, plug_y = mid+15.35, -3.85
    # Pins 1/3 are the isolated thermistor pair, 2/4 the protected cell.
    pin_y = [round(plug_y+i*.80,2) for i in (-1.5,-.5,.5,1.5)]
    assert pin_y == [-5.05, -4.25, -3.45, -2.65]
    add('Pack plug', 'io', '#e8e5cf', block(2.20,5.40,J3_FACE,-.8,plug_x,plug_y), -4)
    add('NFC chip', 'radio', '#c8853b', block(3.5, 2.8, -3.1, -.8, -15.15, 12.60, .12), -4)
    add('NFC tuning', 'radio', STEEL, bundle(block(1, .5, -1.35, -.8, -12.09, y)
                                             for y in (12.78, 13.78)), -4)
    add('SWD and GPIO', 'io', GOLD, bundle(block(.95, .95, -.83, -.8, .95+i*1.27, 11.88+j*1.27, .22)
                                           for j in range(2) for i in range(7)))

    px, py = mid+.1, 0
    # Centres in PCB coordinates. Narrow the foot between C2 and C4 and
    # leave the lower right corner free for the switched IR supply.
    supports = [(-9.50, 2.05, 1.20), (-2.23, -8.50, 1.55), (11.15, -7.55, 1.55),
                (8.15, 9.30, 1.55), (-.08, 9.12, 1.55)]
    add('Bonded supports', 'battery', '#809694',
        bundle(block(w, 1.55, -3.35, -.8, mid+x, y, .15) for x,y,w in supports), -6)
    add('Pack adhesive', 'battery', '#dfd6ac',
        bundle(block(3.5, 14, -3.65, -3.5, px+i*7, py) for i in (-1,1)), -10)
    add('Insulation', 'battery', '#c69251', block(27.2, 20.8, -3.5, -3.35, px, py, .75), -8)
    add('150 mAh allowance', 'battery', '#a1acb7',
        block(26.02, 19.75, -7.45, -3.65, px, py, .9), -13)
    leads, lengths, exits = pack_leads(plug_x, pin_y, px+13.01)
    assert len(leads.Solids()) == 4
    for wire in leads.Solids():
        assert wire.distance(solids['Pack plug'][0]) < 1e-6
        assert wire.distance(solids['150 mAh allowance'][0]) < 1e-6
    add('Pack leads', 'battery', '#945636', leads, -13)
    add('Pack tape', 'battery', GOLD, block(2.1, 19.35, -7.47, -7.45, px+11.7, py, .35), -13, True)
    back = block(width, height, -9.8, -8.7, bx, by, 2.6)
    add('Caseback', 'case', IRON, back, -24)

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
    # Only the free part changes shape. The glass, connector, tongue and
    # all other bodies remain in their nominal installed locations.
    for length, candidate in flex.sweep(lcd.tail).items():
        trial = folded_tail(candidate)
        assert trial.isValid() and trial.distance(tongue) < 1e-6
        clearance(f'Flex {length:.2f} mm', trial, ['Folded tail'])
        gap = trial.distance(pcb)
        assert gap >= .29, (length, gap)
        tests[f'Flex {length:.2f} mm to PCB'] = round(gap, 4)
        tests[f'Flex {length:.2f} mm first arc deg'] = round(candidate.turn_deg, 3)
    for tolerance in (.10, .20):
        gap = flex.slot_margin(lcd.tail, tolerance)
        tests[f'Flex slot margin at ±{tolerance:.2f} mm exit error'] = round(gap, 4)
        assert gap > (.26 if tolerance == .10 else .18), gap
    # Bound the edge of the full neck, including a 50 µm Y guard. If the
    # XZ clearance in that whole band also exceeds 50 µm, no wall of the
    # rounded slot can approach within 50 µm in 3D for these sampled folds.
    guard = .05
    span = (lcd.neck+.10)/2 + .20 + guard
    relief = flex.corner_inset(span, flex.SLOT_HALF-.10, flex.SLOT_RADIUS+.05)
    assert .056 < relief < .058
    # An untwisted flex aligned with J1 can rotate as well as translate.
    # Include the full lateral spread out to the far lip of the slot.
    arm = flex.SLOT_RIGHT - (flex.TIP_X + insertion - 1.9)
    def drift(degrees):
        a = radians(degrees)
        half = (lcd.neck+.10)/2
        return half*sin(a)+arm*(1-cos(a)), .05+arm*sin(a)
    assert drift(1.5)[1] > .20  # ordinary placement stress is insufficient
    dx,dy = drift(.20)
    assert dx <= .09 and dy <= .20
    tests['J1 trial yaw and drift'] = dict(yaw_deg=.20, x_skew_mm=round(dx,5),
                                           y_total_mm=round(dy,5))
    inset = relief + .09  # additional X skew at either edge
    motion = flex.slot_margin(lcd.tail, .20, inset=inset, insertion=True)
    assert motion['xz_gap_mm'] > guard, motion
    tests['Flex XZ margin with skew and rounded ends mm'] = round(motion['xz_gap_mm'], 4)
    # The frame, battery and its support sheet are absent. Keep the glass
    # free until seated. Check both rigid sweeps against the CAD solids.
    absent = [k for k,(_,_,group) in solids.items()
              if group in ('case','lens','strap','plug','battery')]
    clearance('LCD slide', block(lcd.w+insertion, lcd.h, .5, panel_top, gx-insertion/2),
              [*absent, 'LCD module', 'Edge pads'])
    clearance('Tongue slide',
              block(flex.STIFFENER+insertion, lcd.tongue, end-.15, end+.15,
                    tip+(flex.STIFFENER+insertion)/2),
              [*absent, 'Stiffener', 'Folded tail', 'LCD connector'])
    motion['glass_overhang_mm'] = round(pcb.BoundingBox().xmin-(gx-insertion-lcd.w/2), 4)
    assert abs(motion['glass_overhang_mm']-.25) < 1e-4
    tests['J1 insertion sweep'] = motion
    print('J1 insertion sweep', motion)
    tests['Flex 3D clearance screen mm'] = guard
    for key, stroke, probe, stem in travel:
        skip = [key, key+' stem', key+' body']
        assert probe.distance(stem) < 1e-6 and probe.intersect(stem).Volume() < 1e-6
        clearance(f'{key} stroke {stroke+.05:.2f}', bundle([probe, stem]), skip)
    # Four-pad Panasonic EVQP7 land pattern on the back. Check the whole
    # footprint including the toes against the USB anchors and sounder.
    for k, y in enumerate(key_positions):
        key = 'Key '+str(k+1) if k < 3 else 'Reset'
        key_x = mid+(21.87 if k < 3 else -19.87)
        clearance(key+' land envelope', block(2.5, 5, -.95, -.8, key_x, y), [key+' body'])
    clearance('Barometer corridor', block(1.15, 2.4, -2.375, -1.225, vent_x, north-.85, .56, 'Y'))
    clearance('Sounder lands', bundle(block(4.40, 2.10, -.95, -.8, sx, sy+i)
                                       for i in (-3.95,3.95)), ['Sounder allowance'])
    clearance('Sounder port', block(1.60, 1.60, -4.65, -3.20, port_x, port_y))
    clearance('Sounder corridor', block(5, 2.0, -5.10, -3.80, right-1.75, 13.95, .45, 'X'))
    tests['sounder toe to north edge mm'] = round(edge-sy-5,3)
    assert tests['sounder toe to north edge mm'] >= .40

    for name in ('Microphone bypass', 'V3 reservoir'):
        clearance(name+' fit', solids[name][0], [name])
    clearance('Mic package entry', mic_bore(.1875, -.99, .20))
    clearance('Mic through board', mic_bore(.30, -.8, top+1))
    clearance('Mic through gasket', mic_bore(.45, 0, top+.2))
    clearance('Mic through cover', mic_bore(.60, lens, top-lens+.1))
    for face in ('Board', 'Clear cover'):
        assert solids['Mic gasket'][0].distance(solids[face][0]) < 1e-6
    tests['mic diameters from package to cover mm'] = [.375, .60, .90, 1.20]
    for ref,(dx,y,w,h) in LANDS.items():
        label = {'D1':'IR receiver', 'D2':'IR transmitter', 'D3':'Flashlight'}[ref]
        x = mid+dx
        b = solids[label][1]
        assert abs((b.xmin+b.xmax)/2-x) < 1e-5 and abs((b.ymin+b.ymax)/2-y) <= .051
        clearance(label+' land envelope', block(w,h,-.85,-.8,x,y), [label,'IR lens'])
        assert edge - (y+h/2) >= .4
        tests[label+' land to edge mm'] = round(edge-y-h/2, 3)
    optics = []
    for name,face,angle in [('Flashlight','Flashlight',18), ('IR receiver','IR receiver',35),
                            ('IR transmitter','IR lens',9)]:
        b = solids[face][1]
        x,y,z = (b.xmin+b.xmax)/2, b.ymax, (b.zmin+b.zmax)/2
        optics.append(dict(name=name, origin=[round(v,4) for v in (x-mid,y,z)], angle=angle))
        tests[name+' setback mm'] = round(edge-y, 3)
        assert -.2 < edge-y < .8
        length = north+.1-y
        beam = cq.Solid.makeCone(.01, .01+length*tan(radians(angle)), length, (x,y,z), (0,1,0))
        clearance(f'{name} central cone {angle} deg', beam)
        # Move the board relative to the case, not relative to its own components.
        for dx,dz in [(-.40,-.20), (-.40,.20), (.40,-.20), (.40,.20)]:
            assert shell.intersect(beam.translate((dx,0,dz))).Volume() < 1e-6, (name, dx, dz)
    tests['window offsets mm'] = dict(lateral=.40, vertical=.20)
    # Widen a rectangular path from the whole luminous surface as a separate
    # test. Rays from the upper edge hit the PCB sooner than centre rays.
    y = solids['Flashlight'][1].ymax
    length = north+.1-y
    spread = 2*length*tan(radians(4))
    clearance('Flashlight whole face 4 deg',
              cq.Workplane('XZ', origin=(lamp,y,-1.1)).rect(2.1,.44)
              .workplane(offset=-length).rect(2.1+spread,.44+spread).loft(ruled=True).val())
    glass = solids['LCD module'][1]
    panel = solids['SolarBIT'][1]
    margins = [glass.xmin-left, glass.ymin-south, panel.xmin-glass.xmax]
    assert all(abs(measured-target)<1e-5 for measured,target in zip(margins, (2.45, 2.80, 3.15)))
    outer = [north-glass.ymax, right-panel.xmax, north-panel.ymax]
    assert all(abs(gap-BORDER-EXTENSION)<1e-5 for gap in outer)
    tests['left border, bottom border and panel gap mm'] = [round(v, 2) for v in margins]
    tests['top and right border mm'] = BORDER+EXTENSION
    tests['solar footer mm'] = round(panel.ymin-glass.ymin, 3)
    clearance('NFC land and package envelope', block(4.5, 3.25, -3.3, -.8, -15.15, 12.60), ['NFC chip'])
    clearance('Rear test access', block(8.61, 2.25, -12, -.83, 4.76, 12.515),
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
    clearance('Front RF strip except LCD', block(bw, 3.8, 0, lens, bx, base+1.9),
              ['LCD module', 'Edge pads', 'Frame'])
    tests['solar gap to slot mm'] = round(sun_x-4-flex_slot.BoundingBox().xmax, 3)
    tests['solar gap to edge mm'] = round(bx+bw/2-sun_x-4, 3)
    assert min(tests['solar gap to slot mm'], tests['solar gap to edge mm']) > .1
    for k, y in enumerate(key_positions):
        key = 'Key '+str(k+1) if k < 3 else 'Reset'
        x = right+.38 if k < 3 else left-.38
        clearance(key+' uncased approach', block(3.5, 1, -1.85, -.95, x, y),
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
    clearance('Pack plug lands', bundle(
        [block(1.10, .50, -.90, -.8, plug_x-.85, y) for y in pin_y] +
        [block(1.70, 1.20, -.90, -.8, plug_x+.55, plug_y+s*2.50) for s in (-1,1)]),
        ['Pack plug'])
    # No caseback during insertion. Sweep the mating face straight out.
    clearance('Pack plug access', block(2.60, 5.80, -10, J3_FACE, plug_x, plug_y),
              ['Caseback', 'Pack leads'])
    # Allow .30 beyond the insulation of the two outer leads on each side.
    relief = block(2.0, exits[0]-exits[-1]+1.20, -7.80, -6.60, px+14.01, (exits[0]+exits[-1])/2)
    clearance('Pack strain relief', relief, ['Pack leads'])
    tests['plug to insulation mm'] = round((plug_x-1.10)-(px+13.6),3)
    tests['lead lengths at pins 1 to 4 mm'] = lengths
    tests['lead Y at pack edge in pin order mm'] = exits
    tests['lead to wall mm'] = round(leads.distance(solids['Frame'][0]),3)
    tests['lead to back mm'] = round(leads.distance(back),3)
    tests['strain relief to back mm'] = round(relief.distance(back),3)
    assert tests['plug to insulation mm'] >= .50
    assert tests['lead to wall mm'] >= 2 and tests['lead to back mm'] >= 1.20
    assert tests['strain relief to back mm'] >= .90
    clearance('Active rectangle', block(lcd.aw, lcd.ah, panel_top, lens, cx))
    # Screen the full land rectangles, not just the shell's folded SMT feet.
    clearance('USB shield lands', bundle(
        block(w, 1.80, -.90, -.8, lip+x, usb_y+s*5.125)
        for x,w in ((2.85,1.50),(6.43,1.35)) for s in (-1,1)),
        ['USB-C shell', 'USB-C retention', 'USB-C contact carrier', 'USB-C plug'])
    clearance('Plug insertion', sleeve(7, 8.25, 2.5, left+2.7, 1.18),
              ['USB-C contact carrier', 'USB-C plug', 'Cable relief'])
    clearance('Rear RF band except antenna and plastic', block(bw, 3.8, -8.7, -.8, bx, base+1.9),
              ['Raytac module', 'Frame', 'Band end -1'])
    solar_edge = min(b.ymin for s, b, group in solids.values() if group == 'solar')
    tests['solar to RF band in plan mm'] = round(solar_edge-base-3.8, 3)
    assert solar_edge > 3.8+base
    assert abs(pcb.distance(solids['Frame'][0])-.20) < 1e-6
    for name, limit in [('Frame', .75), ('Insulation', .20), ('Bonded supports', .375)]:
        gap = radio.distance(solids[name][0])
        assert gap >= limit-1e-6, (name,gap)
        tests['U1 maximum body to '+name+' mm'] = round(gap, 4)
    tests['nominal gaps mm'] = {a+' to '+b: round(solids[a][0].distance(solids[b][0]), 3)
                                for a,b in [('LCD module', 'Frame'), ('Folded tail', 'Board'),
                                            ('SolarBIT', 'Clear cover'), ('Insulation', 'Sounder allowance'),
                                            ('NFC chip', 'Reset body'), ('Folded tail', 'Supervisor bypass'),
                                            ('Key 2', 'Key 2 stem')]}
    assert tests['nominal gaps mm']['Folded tail to Supervisor bypass'] >= .35
    actual = bundle(s for s, _, g in solids.values() if g not in ('plug', 'strap')).BoundingBox()
    dims = [actual.xlen, actual.ylen, actual.zlen]
    assert all(abs(a-b) < 1e-5 for a,b in zip(dims, [width+proud, height, top-bottom])), dims
    tests.update(outside_mm=[round(d, 3) for d in dims],
                 board_mm=[round(bw, 2), round(bh, 2)], active_mm2=round(lcd.aw*lcd.ah, 2),
                 face_percent=round(100*lcd.aw*lcd.ah/(width*height), 1))
    print(json.dumps(tests), flush=True)
    assy.export(str(OUT / (code+'.step')))
    tests['enclosure'] = kit(OUT, solids, mid, block, bundle, PCB_RADIUS)
    (OUT / (code+'.json')).write_text(json.dumps(tests, indent=2)+'\n')
    return dict(id=code, name='D2 · Direct', width=round(width+proud, 3), height=height, bare=tests['uncased mm'],
                description='Front microphone inlet, light sensor and RGB indicator. '
                            'Flashlight and infrared face the 12 o’clock edge.',
                depth=round(top-bottom, 3), parts=parts, optics=optics)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT/'scene.json').write_text(json.dumps(model(), separators=(',', ':')))
