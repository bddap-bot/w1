"""Route D2 copper. Inner GND and V3 zones require a refill."""
from routing import ROUTES
import harvester
import efuse
import buck
from markings import TARGETS
from optics import clearances
from schematic import uid

# Board coordinates of the finished unplated opening, cross-checked
# against the extracted CAD outline before routing.
FLEX_SLOT = (9.85, -5.48, 11.97, 5.48, .55)


def centerlines():
    """Expand the board source once, with no provisional pad assignments."""
    seen = set()
    for net, rows in ROUTES.items():
        for layer, *points in rows:
            assert layer in ('V','B','F','In2','In3')
            assert points and (layer=='V' or len(points)>=2)
            if layer=='V':
                for x,y in points:
                    assert ('via',x,y) not in seen, (net,x,y)
                    seen.add(('via',x,y))
                    yield f'{net} V {x} {y}'
                continue
            for a,b in zip(points,points[1:]):
                key = (layer,min(a,b),max(a,b))
                assert a!=b and key not in seen, (net,key)
                seen.add(key)
                yield f'{net} {layer} {a[0]} {a[1]} {b[0]} {b[1]}'


def check_escapes(paths, pads, parts):
    from math import hypot
    row = sorted((p for p in pads if p.ref=='J1' and p.pin), key=lambda p: -p.y)
    assert [p.net for p in row] == ['LCD_SCLK','LCD_SI','LCD_SCS','LCD_VCOM',
                                    'DISP','V3','V3','V3','GND','GND']
    run = {(p.ref,p.pin,p.side,round(p.x,3),round(p.y,3)) for p in pads if p.net=='RUN'}
    assert run == {('U5','1','B',7.1,-6.45), ('U6','1','B',-1.85,4.35)}, run
    length = inner = 0
    for layer,*points in ROUTES['RUN']:
        if layer=='V':
            assert len(points)==4
            continue
        for (x,y),(a,b) in zip(points,points[1:]):
            length += hypot(x-a,y-b)
            if layer=='In3':
                inner += hypot(x-a,y-b)
    assert length<=180 and inner<=30
    lands = [p for p in pads if p.ref=='C13']
    assert len(lands)==2
    body_conflicts = []
    for route in paths:
        net,kind,*coords = route.split()
        if kind!='V':
            continue
        x,y = (int(t)/10 for t in coords)
        for ref in ('U7','U10','U11','Y1'):
            _,a,b,w,h = parts[ref]
            gap = hypot(max(0,abs(x-a)-w/2),max(0,abs(y-b)-h/2))
            if gap < .25-1e-6:
                body_conflicts.append((route,ref,gap))
        for p in lands:
            gap = hypot(max(0,abs(x-p.x)-p.w/2),max(0,abs(y-p.y)-p.h/2))
            assert gap >= (.25 if p.net==net else .375)-1e-6, (route, p, gap)
    assert not body_conflicts, body_conflicts


def check_coil(pads, parts, paths):
    """Only L1 and its two rear feeds may enter the CAD land envelope."""
    from shapely.geometry import box, LineString, Point

    side,x,y,*_ = parts['L1']
    assert (side,x,y) == ('B',-17.20,12.60)
    region = box(x-2.25,y-1.625,x+2.25,y+1.625)
    for p in pads:
        if p.ref != 'L1':
            assert region.disjoint(box(p.x-p.w/2,p.y-p.h/2,p.x+p.w/2,p.y+p.h/2)), p
    for x,y in TARGETS['B']:
        assert region.distance(Point(x,y)) > .50
    for route in paths:
        net,layer,*coords = route.split()
        if layer == 'B' and net in ('NFC1','NFC2'):
            continue
        x,y,*end = (int(n)/10 for n in coords)
        if layer == 'V':
            assert region.distance(Point(x,y)) > .25, route
        else:
            assert region.distance(LineString([(x,y),end])) > .075, route


def check_reference(paths):
    """Check projected clearance after the final AUX1 escape."""
    from shapely.geometry import box, LineString, Point

    region = box(*harvester.TH_REF_BOUNDS)
    signals = []
    # Include the fixed charger and paddle vias when screening drills.
    holes = [(x,y) for _,x,y in harvester.HOLES]
    holes.extend((-10.9+x,6.06+y) for x,y in harvester.VIA_GRID)
    for path in paths:
        net, layer, *coords = path.split()
        x,y,*end = (int(n)/10 for n in coords)
        if layer == 'V':
            holes.append((x,y))
        elif layer in ('F','In2'):
            distance = region.distance(LineString([(x,y),end]))-.075
            signals.append((distance, path))
    nearest = min((region.distance(Point(x,y))-.25,x,y) for x,y in holes)
    assert nearest[0] >= .20 and min(signals)[0] >= .20, (nearest, min(signals))
    print('TH_REF projected edge gaps in mm', 'via', round(nearest[0],4),
          'signal', round(min(signals)[0],4), min(signals)[1])


def compass_loop(pads, xy):
    """ST LIS2MDL §5. Keep the C1 pulse and return together without vias."""
    from math import dist

    ends = {(p.ref,p.pin):p for p in pads}
    for net,pin,end in [('MAGREF','5','1'), ('GND','6','2')]:
        a,b = ends['U10',pin],ends['C33',end]
        assert a.side == b.side == 'B' and a.net == b.net == net
        assert abs(a.x-b.x) <= .21 and 0 < a.y-b.y and dist((a.x,a.y),(b.x,b.y)) < .9
        yield (f'(segment (start {xy(a.x,a.y)})(end {xy(b.x,b.y)})(width 0.24)'
               f'(layer "B.Cu")(net "{net}")(uuid "{uid("compass/"+pin)}"))')


def connect(pads, parts, xy):
    paths = list(centerlines())
    check_escapes(paths, pads, parts)
    check_coil(pads, parts, paths)
    check_reference(paths)
    # Keep the complete crystal networks on the rear, including both
    # capacitor branches. The plot reconstruction checks every terminal.
    from math import dist
    for net in ('XL1', 'XL2'):
        branches = [p.split() for p in paths if p.startswith(net+' ')]
        assert branches and all(p[1]=='B' for p in branches), (net, branches)
        ends = [(int(x)/10, int(y)/10) for _,_,a,b,c,d in branches for x,y in [(a,b),(c,d)]]
        lands = [p for p in pads if p.net==net]
        assert len(lands)==3
        for p in lands:
            # No marginal edge contact. Require a trace endpoint
            # within one half-grid diagonal of every actual pad center.
            assert min(dist((p.x,p.y), e) for e in ends) <= .071, (net,p,ends)
        length = sum(dist(a,b) for a,b in zip(ends[::2],ends[1::2]))
        print(net, 'B.Cu total including branches and pad overlap, mm', round(length,3))
    # Finish the short B.Cu connections between the large power lands
    # and their vias. Keep the narrower clearances of signal breakouts
    # out of the main pack feed and the local converter return loops.
    power = {
        'STO B 145 -43 135 -43', 'STO B 135 -43 135 -36',  # J3 to In3
        'GND B 145 -20 145 -27', 'GND B 145 -27 153 -27',  # J3 pack return
        'STO B -11 75 -11 67', 'STO B -4 75 -4 67',       # In3 to C19
        'V3 B -51 67 -51 58',                          # C20 to V3 plane
        'GND B -7 57 -7 49', 'GND B -51 41 -51 49',   # C19 and C20
        'GND B -9 103 -18 103',                        # C21
    }
    # Expand the main pack feed on In3 between via fields. Keep the
    # 0.45 mm diagonal through the LCD and ground via gap at C19.
    trunk = {
        'STO In3 16 43 49 10': .70,
        'STO In3 49 10 49 -28': .70,
        'STO In3 49 -28 74 -53': .60,
        'STO In3 74 -53 75 -53': .60,
        'STO In3 75 -53 95 -73': .50,
        'STO In3 95 -73 126 -73': .70,
        'STO In3 126 -73 135 -64': .70,
        'STO In3 135 -64 135 -43': .60,
    }
    # Raytac §2.3. Widen all five ground escapes to their local vias.
    returns = {
        'GND B -140 -101 -146 -107',
        'GND B -139 -94 -141 -96',
        'GND B -141 -96 -146 -96',
        'GND B -147 8 -148 7',
        'GND B -148 7 -148 2',
        'GND B -47 -101 -53 -107',
        'GND B -152 -104 -149 -104',
        'GND B -149 -104 -146 -107',
        'GND B -52 2 -53 2',
        'GND B -53 2 -60 -5',
    }
    # Move BUZZ northeast and centre KEY1 between the SCL and BUZZ
    # barrels. Keep both 45° entries to KEY1. Check the neighbours
    # before emitting segments, then check all layers in KiCad.
    assert {'KEY1 V -145 77', 'SENS_SCL V -151 80', 'BUZZ V -141 82',
            'KEY1 B -146 78 -145 77', 'KEY1 In2 -145 77 -146 76'} <= set(paths)
    key_via, buzz_via = (-14.47,7.87), (-14.,8.30)
    for other in [(-15.1,8.0),buzz_via]:
        assert dist(key_via, other) >= .630
    fine = {
        # Keep the return clear of BUZZ while leaving room to the
        # front KEY1 trace. Neither barrel moves under the barometer.
        ('BUZZ',76,138):(7.60,13.846), ('GND',75,144):(7.50,14.47),
        ('SENS',54,-62):(5.33,-6.2), ('SENS',54,-64):(5.33,-6.4),
        ('VBUS',-166,-22):(-16.52,-2.28), ('VBUS',-157,-22):(-15.85,-2.28),
        ('VBUS',-155,-20):(-15.57,-2.), ('GND',-157,-29):(-15.85,-2.72),
        ('GND',-157,-9):(-15.85,-.98), ('GND',-157,-3):(-15.85,-.12),
        ('CC1',-157,-16):(-15.85,-1.42), ('CC1',-164,-14):(-16.38,-1.42),
        ('CC2',-157,5):(-15.85,.32), ('CC2',-164,4):(-16.48,.32),
        ('SENS_SDA',154,52):(15.40,5.24), ('SENS_SDA',126,52):(12.58,5.24),
        # Land on the U2 pins and keep the bypass beside J1.
        ('DISP',22,55):(2.2,5.675),
        ('DISP',29,63):(2.9,6.45), ('DISP',29,62):(2.9,6.375),
        ('V3',29,50):(2.9,5.15), ('GND',7,63):(0.7,6.45),
        ('RUN',-19,44):(-1.85,4.35),
        ('LCD_DISP',16,53):(1.65,5.30),
        ('LCD_DISP',7,56):(0.78,5.8), ('LCD_DISP',13,56):(1.1,5.8),
        ('LCD_DISP',14,73):(1.31,7.605), ('IR_RAW',14,80):(1.16,8.26),
        ('GND',7,80):(.68,7.35), ('GND',4,73):(.29,7.605),
        ('SENS_SDA',37,-28):(3.69,-3.05), ('SENS_SDA',18,-28):(1.96,-3.04),
        ('SENS_SDA',41,-24):(4.1,-2.64),
        # Preserve the diagonal IR_TX approach past RUN on In2.Cu.
        ('IR_TX',51,-29):(5.1,-2.945), ('IR_TX',38,-42):(3.8,-4.245),
        ('KEY1',-146,78):(-14.6,8.), ('KEY1',-145,77):key_via, ('KEY1',-146,76):(-14.6,7.74),
        ('BUZZ',-141,80):(-14.,7.90), ('BUZZ',-141,82):buzz_via,
    }

    adjusted = set()
    def point(net, coords):
        u,v = map(int,coords)
        adjusted.add((net,u,v))
        return xy(*fine.get((net,u,v),(u/10,v/10)))

    lines = []
    for i,route in enumerate(paths):
        net,kind,*coords = route.split()
        start = point(net,coords[:2])
        key = f'(net "{net}")(uuid "{uid("route/"+str(i))}"))'
        if kind=='V':
            lines.append(f'(via (at {start})(size .5)(drill .25)(layers "F.Cu" "B.Cu"){key}')
        else:
            end = point(net,coords[2:])
            if route in returns:
                returns.remove(route)
                width = .32
            elif route in trunk:
                width = trunk.pop(route)
            elif route in power:
                power.remove(route)
                width = .40
            else:
                width = .45 if kind=='In3' and net=='STO' else .15
            lines.append(f'(segment (start {start})(end {end})(width {width})(layer "{kind}.Cu"){key}')
    assert fine.keys() <= adjusted, fine.keys()-adjusted
    assert not power and not returns and not trunk, (power, returns, trunk)
    lines.extend(compass_loop(pads,xy))
    lines.extend(harvester.copper(pads,xy))
    lines.extend(buck.copper(parts,xy))
    lines.extend(efuse.copper(xy))
    return lines, clearances(pads, paths)
