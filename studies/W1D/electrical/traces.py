"""Copper for the evaluated subset. Inner GND and V3 zones require a refill."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

from markings import TARGETS
from optics import LANDS, clearances
from schematic import uid


def inputs(pads, parts):
    for pad in pads:
        yield pad.net,int(pad.side=='F'),pad.x,pad.y,pad.w,pad.h,.205,.38
    yield '-',0,-11.45,-10.3,1.6,1.2,.23,.405
    # Reserve rear optical land envelopes before their footprints are added.
    for rect in LANDS.values():
        yield '-',0,*rect,.205,.38
    for layer,side in enumerate(('B','F','In2')):
        for x,y in TARGETS.get(side,[]):
            yield '-',layer,x,y,2,2,.23,.405
        for x,y,w,h in [(10.74,0,1.78,10.92),(11.15,7.15,.6,.6)]:
            yield '-',layer,x,y,w,h,.49,.66
    # Preserve the SCL escape between the accelerometer and compass.
    yield '-',0,2.6,-6.9,.7,.7,0,.42
    for ref in ('U7','U10','U11','Y1'):
        yield '-',0,*parts[ref][1:],0,.25


def connect(pads, parts, xy):
    obstacles = ''.join(' '.join(map(str,line))+'\n' for line in inputs(pads,parts))
    with TemporaryDirectory() as tmp:
        router = Path(tmp)/'trial'
        run(['c++','-std=c++17','-O2',Path(__file__).with_name('trial.cpp'),'-o',router], check=True)
        routes = run([router],input=obstacles,text=True,check=True,capture_output=True)
    pending = [line.split()[0] for line in routes.stderr.splitlines()]
    assert not pending, pending

    # Signals split the V3 fill beside the radio. Bridge C2 to C1 on the
    # rear, then C1's via to U1's supply via on the front. Fail on movement.
    paths = routes.stdout.splitlines()
    supplies = {(p.ref, p.pin): (p.x,p.y) for p in pads if p.side=='B' and p.net=='V3'}
    assert supplies['C2','1'] == (-8.26,1.47) and supplies['C1','1'] == (-7.025,1.94)
    assert {'V3 V -70 28', 'V3 V -73 -5'} <= set(paths)
    paths.extend(['V3 B -83 15 -74 15', 'V3 B -74 15 -70 19',
                  'V3 F -70 28 -73 25', 'V3 F -73 25 -73 -5'])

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
    return lines, clearances(pads, paths)
