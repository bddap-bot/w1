"""Copper for the evaluated subset. Inner GND and V3 zones require a refill."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

import harvester
import buck
from markings import TARGETS
from optics import clearances
from schematic import uid


def inputs(pads, parts):
    for pad in pads:
        if buck.internal(pad) or (harvester.internal(pad) and pad.pin != "EP"):
            yield '-',0,pad.x,pad.y,pad.w,pad.h,.205,.38
        elif (pad.ref,pad.pin) == ('U4','EP'):
            # Nine fixed ground vias on this exposed paddle.
            for layer in (0,1,2):
                yield '-',layer,pad.x,pad.y,pad.w,pad.h,.205,.38
        elif (pad.ref,pad.pin) == ('M1','3'):
            assert pad.net == 'GND' and (pad.x,pad.y) == (11.15,7.15)
            # Solid obstacle covers the annulus and the hole. Start at
            # the end of the short ground stub, outside the keepout.
            yield '-',0,pad.x,pad.y,pad.w,pad.h,.205,.38
            yield 'GND',0,10.1,7.2,.15,.15,.205,.38
        else:
            # Allow for a diagonal skimming the corner of D2's anode.
            gap = .22 if (pad.ref,pad.pin) == ('D2','A') else .205
            yield pad.net,int(pad.side=='F'),pad.x,pad.y,pad.w,pad.h,gap,.38
    a,b,c,d = harvester.PVSW_BOUNDS
    for layer in (1,2):
        yield '-',layer,(a+c)/2,(b+d)/2,c-a,d-b,.205,.38
    # Waypoints behind the connector leave room for the two VBUS escapes.
    yield 'CC1',0,-18.25,-2.0,.20,.20,.205,.38
    yield 'CC2',0,-18.25,1.05,.20,.20,.205,.38
    yield from harvester.obstacles()
    yield from buck.obstacles()
    yield '-',0,-11.45,-10.3,1.6,1.2,.23,.405
    # Match the inner-plane recess under L1. Keep the reset trace and
    # through-vias out of the coil area, leaving B.Cu for the two feeds.
    for layer in (1,2):
        yield '-',layer,-17.20,12.55,4.70,4.30,.205,.38
    # Keep switch vias out of the short NFC2 escape to the left of L1.
    yield '-',1,-20.075,12.55,1.05,4.30,0,.38
    # Keep the receiver's exposed paddle off both traces and vias.
    _, x, y, _, h = parts['U16']
    yield '-',0,x,y,1.05,h,.205,.38
    for layer,side in enumerate(('B','F','In2')):
        for x,y in TARGETS.get(side,[]):
            yield '-',layer,x,y,2,2,.23,.405
        for x,y,w,h in [(10.74,0,1.78,10.92),(11.15,7.15,.6,.6)]:
            yield '-',layer,x,y,w,h,.49,.66
    # Preserve the SCL escape between the accelerometer and compass.
    yield '-',0,2.6,-6.9,.7,.7,0,.42
    for ref in ('U7','U10','U11','U12','Y1','M1'):
        side, *rect = parts[ref]
        yield '-',int(side=='F'),*rect,0,.25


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


def connect(pads, parts, xy):
    obstacles = ''.join(' '.join(map(str,line))+'\n' for line in inputs(pads,parts))
    with TemporaryDirectory() as tmp:
        router = Path(tmp)/'trial'
        run(['c++','-std=c++17','-O2',Path(__file__).with_name('trial.cpp'),'-o',router], check=True)
        routes = run([router],input=obstacles,text=True,capture_output=True)
    if routes.returncode or routes.stderr:
        raise RuntimeError(routes.stderr.strip() or f'Router exited with {routes.returncode}')

    paths = routes.stdout.splitlines()
    paths.append('GND B 101 72 105 72')
    check_coil(pads, parts, paths)
    lines = []
    for i,route in enumerate(paths):
        net,kind,*coords = route.split()
        start = xy(*(int(d)/10 for d in coords[:2]))
        key = f'(net "{net}")(uuid "{uid("route/"+str(i))}"))'
        if kind=='V':
            lines.append(f'(via (at {start})(size .5)(drill .25)(layers "F.Cu" "B.Cu"){key}')
        else:
            end = xy(*(int(d)/10 for d in coords[2:]))
            lines.append(f'(segment (start {start})(end {end})(width .15)(layer "{kind}.Cu"){key}')
    lines.extend(harvester.copper(pads,xy))
    lines.extend(buck.copper(parts,xy))
    return lines, clearances(pads, paths)
