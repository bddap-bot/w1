"""Split the nominal frame around the USB-C nose for an inert drop-in fit test."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import cadquery as cq
import trimesh

HERE = Path(__file__).resolve().parent
SPLIT = -1.90
GROWTH = .75


def margins(shapes):
    def box(name):
        return shapes[name].BoundingBox()

    glass = box('LCD module')
    cover = box('Clear cover').zmin
    cell = box('150 mAh allowance')
    gaps = {}

    def budget(name, nominal, **losses):
        value = round(nominal - sum(losses.values()), 4)
        gaps[name] = dict(nominal=round(nominal, 4), allowances=losses, remaining=value)
        return value

    # Independent worst directions. A negative margin is a release blocker.
    stack = dict(print_depth=.20, board_thickness=.10, cover_flex=.10)
    assert budget('LCD to cover', cover-glass.zmax, **stack, glass=.11, pads=.10) >= .5
    assert budget('LCD to frame', shapes['LCD module'].distance(shapes['Frame']),
                  print_xy=.20, board_float=.40, glass_placement=.20, glass_edge=.15) > .5
    assert budget('pack to back', cell.zmin-box('Caseback').zmax, growth=GROWTH,
                  rear_depth=.20, pack_stack=.15, back_flex=.10) > 0
    assert budget('sounder to frame', shapes['Sounder allowance'].distance(shapes['Frame']),
                  print_xy=.20, board_float=.40, placement_xy=.10*2**.5, yaw=.029) >= .329
    # Measure board travel toward six o'clock against the printed stops.
    board = shapes['Board']
    frame = shapes['Frame']
    travel = .20
    assert board.translate((0,-travel,0)).distance(frame) < 1e-6
    assert board.translate((0,-travel-.01,0)).intersect(frame).Volume() > 1e-5
    radio = shapes['Raytac module']
    assert budget('radio to frame', radio.distance(frame), board_float=travel,
                  print_differential=.20, board_edge=.20, placement=.10) >= .05
    gap = cover-box('SolarBIT').zmax
    assert budget('solar to cover', gap, **stack, cell=.30, solder=.05) > .10
    assert budget('pack to strap boss', shapes['150 mAh allowance'].distance(shapes['Frame']),
           print_xy=.20, pack_placement=.15, board_float=.4) >= .2
    # Relative radial errors, including bore shrink, not separate X and Y errors.
    for name, opening, port, shrink, offset in [
        ('mic to PCB', .60, .375, .025, .075),
        ('PCB to gasket', .90, .60, .05, .08),
        ('gasket to lens', 1.20, .90, .05, .08),
    ]:
        assert budget(name, (opening-port)/2, radial_size=shrink, registration=offset) > 0
    return gaps


def kit(out, solids, mid, block, bundle, pcb_radius):
    shapes = {name: s.translate((-mid, 0, 0)) for name, (s, b, group) in solids.items()}
    frame = shapes['Frame']
    pcb = shapes['Board']
    board = pcb.BoundingBox()
    def outer(side):
        return board.xmax if side > 0 else -board.xmin

    keys = ['Key 1', 'Key 2', 'Key 3', 'Reset']
    checks = {'budgets_mm': margins(shapes)}

    def box(x0, x1, y0, y1, z0, z1):
        return block(x1-x0, y1-y0, z0, z1, (x0+x1)/2, (y0+y1)/2)

    def clear(label, a, b):
        v = a.intersect(b).Volume()
        assert v < 1e-6, (label, v)
        checks[label] = 'clear'

    def hand(shape, sign):
        return shape if sign > 0 else shape.mirror('YZ')

    caps = {}
    play = {name: .275 if name != 'Reset' else .20 for name in keys}
    for name in keys:
        side = -1 if name == 'Reset' else 1
        cap = hand(shapes[name], side)
        b = cap.BoundingBox()
        # Ears slide in grooves cut from inside. Relieve the back of the actuator
        # below the board so a fully depressed button can't scrape its rear face.
        edge = outer(side)
        # Keep one continuous groove under all three user keys.
        extra = 1.10 if side > 0 else .80
        pocket = box(edge-.15, edge+.75, b.ymin-extra, b.ymax+extra, -2.85, -.95)
        frame = frame.cut(hand(pocket, side))
        ears = box(b.xmin, edge+.75, b.ymin-.60, b.ymax+.60, -2.50, -1.30)
        relief = box(edge-.95, edge+.65, b.ymin-1, b.ymax+1, -1.10, 0)
        cap = cap.fuse(ears).cut(relief).clean()
        for gap in (.05, .15):
            trim = box(edge-.95, b.xmin+gap-.05, b.ymin-1, b.ymax+1, -4, 0)
            caps[name, gap] = hand(cap if gap == .05 else cap.cut(trim), side)

    # The ears share a shallow channel. Check axial separation of
    # adjacent pairs independently of how far each key is pressed.
    for a,b in zip(keys[:2],keys[1:3]):
        free = caps[a,.05].BoundingBox().ymin - caps[b,.05].BoundingBox().ymax
        worst = free - play[a] - play[b]
        assert worst >= .20-1e-6, (a, b, worst)
        checks[a+' to '+b+' mm'] = dict(centered=round(free,3), shifted=round(worst,3))

    # Shelves register only the underside. Neither the glass nor the rear lid
    # is a hard stop on the board. No post loads the PCB through the battery.
    lower = frame.intersect(block(60, 50, -10, SPLIT))
    upper = frame.intersect(block(60, 50, SPLIT, 4))
    seats = []
    for x, w, sy, depth in [(-19.55, 2.25, -1, 1.75), (21.55, 2.25, -1, 1.75),
                     (-20.28, 1.2, 1, 1.75), (4.75, 3.20, 1, .90)]:
        # Shorten the upper right shelf to keep it off the rear test lands.
        y = (board.ymax if sy>0 else board.ymin)+sy*(.20-depth/2)
        ledge = block(w, depth+.75, -3.55, SPLIT, x, y+sy*.375)
        seat = block(w, depth, -3.55, -.80, x, y)
        lower = lower.fuse(ledge, seat)
        assert seat.distance(pcb) < 1e-6
        seats.append([x, y, w, depth])
    checks['seats_xywh_mm'] = seats
    lower = lower.clean()
    upper = upper.clean()
    clear('halves meet', lower, upper)
    clear('back seated', shapes['Caseback'], lower)
    assert shapes['Caseback'].distance(lower) < 1e-6
    # Vertical swept bounding boxes are conservative. Keep the actual rounded
    # PCB corners since a square-cornered substitute would snag the wall.
    up, down = [], []
    for name, shape in shapes.items():
        if solids[name][2] in ('case', 'lens', 'plug', 'strap'):
            continue
        b = shape.BoundingBox()
        if b.zmin < -.8-1e-5:
            up.append(box(b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, 0))
        if b.zmax > SPLIT+1e-5:
            down.append(block(b.xlen, b.ylen, SPLIT-.1, b.zmax,
                              (b.xmin+b.xmax)/2, (b.ymin+b.ymax)/2, pcb_radius if name == 'Board' else 0))
    clear('board onto ledges', lower, pcb)
    for sign in (-1, 1):
        clear(f'strap {sign}', lower, shapes[f'Band end {sign}'])
    pack = shapes['150 mAh allowance'].BoundingBox()
    pack_block = box(pack.xmin, pack.xmax, pack.ymin, pack.ymax, pack.zmin-GROWTH, -.8)
    up.append(pack_block)
    for name in keys:
        side = -1 if name == 'Reset' else 1
        b = hand(caps[name, .05], side).BoundingBox()
        for end, probes, sign in [(0, up, -1), (SPLIT, down, 1)]:
            def span(low, high):
                return (low, end) if sign < 0 else (end, high)
            probes.append(hand(box(b.xmin, outer(side)+.75, b.ymin, b.ymax, *span(-2.50, -1.30)), side))
            probes.append(hand(box(b.xmin, b.xmax, b.ymin+.6, b.ymax-.6, *span(b.zmin, b.zmax)), side))
    for who, shell, probes in [('insert into tray', lower, up), ('close bezel', upper, down)]:
        for i, probe in enumerate(probes):
            assert shell.intersect(probe).Volume() < 1e-6, (who, i, probe.BoundingBox().__dict__)
        checks[who] = len(probes)

    shell = bundle([upper, lower])
    for name in keys:
        sign = -1 if name == 'Reset' else 1
        edge = outer(sign)
        stem = shapes[name+' stem']
        body = shapes[name+' body']
        for gap in (.05, .15):
            cap = caps[name, gap]
            label = f'{name} gap {gap:.2f}'
            slack = play[name]
            b = hand(cap, sign).BoundingBox()
            if sign > 0:
                assert abs(b.xmax-edge-1.40-.60) < 1e-6
                assert b.xmax-edge-1.40-gap-.30 >= .15-1e-6
            # At either lateral limit the outer lip must still catch each
            # ear. Also prove the opening actually bounds the user keys.
            if sign > 0:
                for direction in (-1, 1):
                    outside = cap.translate((0, direction*(slack+.01), 0))
                    assert outside.intersect(shell).Volume() > 1e-5
            for shift in (-slack, 0, slack):
                moved = cap.translate((0, shift, 0))
                assert abs(moved.distance(stem)-gap) < 1e-6
                for stroke in (.20, .30):
                    pressed = moved.translate((-sign*(gap+stroke), 0, 0))
                    tip = stem.translate((-sign*stroke, 0, 0))
                    assert pressed.distance(tip) < 1e-6
                    assert pressed.intersect(tip).Volume() < 1e-6
                    assert pressed.distance(body) > .06
                for half in [lower, upper]:
                    stop = moved.translate((sign*.10, 0, 0)).intersect(half)
                    assert stop.Volume() > .001
                    contact = stop.BoundingBox()
                    assert contact.ymin < b.ymin+shift+.04 and contact.ymax > b.ymax+shift-.04
            # Minkowski sum with full X stroke and independent Y play.
            # A rounded opening needs the true rounded cap, not a box.
            length = b.xlen + gap + .30
            face = block(length, b.ylen-1.20+2*slack, b.zmin, b.zmax,
                         b.xmax-length/2, (b.ymin+b.ymax)/2, .55, 'X')
            relief = box(edge-.95, edge+.65-gap-.30, b.ymin-1, b.ymax+1, -1.10, 0)
            ears = box(b.xmin-gap-.30, edge+.75, b.ymin-slack, b.ymax+slack, -2.50, -1.30)
            for part in (face.cut(relief), ears):
                assert hand(part, sign).intersect(bundle([shell, pcb, body])).Volume() < 1e-6, label
            checks[label] = dict(travel=round(gap+.30,2), lateral=slack, outward_stop=True)

    # A tray fitted with the blank PCB can be tested at either limit of travel.
    blanks = {}
    for state, stroke in [('rest', 0), ('pressed', .20)]:
        piezo = shapes['Sounder allowance'].BoundingBox()
        blank = pcb.fuse(pack_block, box(piezo.xmin, piezo.xmax, piezo.ymin, piezo.ymax,
                                         piezo.zmin, -.8))
        blank = blank.fuse(shapes['Raytac module'])
        u = shapes['USB-C shell'].BoundingBox()
        blank = blank.fuse(box(u.xmin, u.xmax, u.ymin, u.ymax, u.zmin, u.zmax))
        for name in keys:
            sign = -1 if name == 'Reset' else 1
            blank = blank.fuse(shapes[name+' body'], shapes[name+' stem'].translate((-sign*stroke, 0, 0)))
        blanks[state] = blank.clean()
        clear(state+' surrogate', blanks[state], shell)

    # Over-height LCD/pad and solar/solder substitutes travel as a single piece.
    glass = shapes['LCD module'].BoundingBox()
    solar = shapes['SolarBIT'].BoundingBox()
    deck = box(glass.xmin, glass.xmax, glass.ymin, glass.ymax, 0, 1.50).fuse(
        box(solar.xmin, solar.xmax, solar.ymin, solar.ymax, 0, 2.30),
        box(glass.xmax, solar.xmin, -2, 2, 0, .4)).clean()
    clear('height gauge', deck, upper)
    clear('cover over gauge', deck, shapes['Clear cover'])

    with TemporaryDirectory() as work:
        work = Path(work)

        def write(name, shape, axis=None):
            if axis:
                shape = shape.rotate((0, 0, 0), (0, 1, 0), axis)
            b = shape.BoundingBox()
            obj = shape.translate((-(b.xmin+b.xmax)/2, -(b.ymin+b.ymax)/2, -b.zmin))
            assert obj.isValid() and len(obj.Solids()) == 1, name
            path = work / (name+'.stl')
            obj.exportStl(str(path), .015, .12)
            mesh = trimesh.load_mesh(path)
            assert mesh.is_volume and mesh.body_count == 1, name
            assert abs(mesh.bounds[0, 2]) < 1e-5 and abs(mesh.volume-obj.Volume()) < .001*obj.Volume(), name

        write('01-tray', lower)
        write('02-bezel', upper, 180)
        write('03-cover', shapes['Clear cover'])
        write('04-back', shapes['Caseback'])
        for state, blank in blanks.items():
            write('05-board-'+state, blank, 180)
        for gap in (.05, .15):
            write(f'06-key-{gap:.2f}', caps['Key 1', gap], -90)
            write(f'07-reset-{gap:.2f}', caps['Reset', gap], 90)
        write('08-height-gauge', deck)
        write('09-tab', shapes['Band end 1'])
        assembly = cq.Assembly(name='D2 inert fit')
        for name, obj in [('Tray', lower), ('Bezel', upper), ('Blank', blanks['rest']),
                          ('Height gauge', deck), ('Caseback', shapes['Caseback']),
                          ('Clear cover', shapes['Clear cover'])]:
            assembly.add(obj, name=name)
        for name in keys:
            assembly.add(caps[name, .05], name=name)
        assembly.export(str(work/'D2-inert.step'))
        (work/'checks.json').write_text(json.dumps(checks, indent=2)+'\n')
        with ZipFile(out/'D2-enclosure.zip', 'w', ZIP_DEFLATED, compresslevel=9) as z:
            for path in sorted(work.iterdir()):
                z.write(path, path.name)
            z.write(HERE/'enclosure.md', 'README.md')
            for name in ['LICENSE-MIT', 'LICENSE-APACHE']:
                z.write(HERE.parents[1]/name, name)
    print('D2 enclosure. Inert gauges only.', json.dumps(checks), flush=True)
    return checks
