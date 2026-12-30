"""TPS63900 local routing, viewed through the LCD with twelve up."""
from schematic import uid


def converter(put, passive):
    # TI DSK0010A. Terminal 1 on the lower right, switch nodes face L3.
    row = [(x,-1.15,.25,.60) for x in (1,.5,0,-.5,-1)]
    put('U6','DSK0010A',(2.6,2.6),row+[(-x,-y,w,h) for x,y,w,h in row]+[(0,0,2,1.2)],
        names=tuple(map(str,range(1,11)))+('EP',),radius=.2)
    # Murata J(E)TE243A-0006-01 p. 5. 2.4 mm span and .80 mm inner gap.
    put('L3','DFE201612E',(2.2,1.8),[(x,0,.8,1.8) for x in (.8,-.8)])
    # TDK C2012 reflow dimensions. Include maximum body in collision checks.
    for ref,x in [('C19',-.7),('C20',-5.1)]:
        put(ref,'C_0805',(1.45,2.2),[(0,k,1.2,.8) for k in (.9,-.9)],
            (x,5.8),radius=.125,rotation=-90)
    put('C21','C3216X5R1A107M160AC',(3.5,1.9),[(-1.55,0,1,1.3),(1.55,0,1,1.3)],
        (-3.35,10.25),rotation=180)
    passive('R20',-3.4,3.5)


def exposed_pad(label):
    # TI DSK0010A stencil for 0.125 mm foil. No open via in paste.
    yield ('(pad "EP" smd roundrect (at 0 0)(size 2 1.2)(layers "B.Cu" "B.Mask")'
           f'(roundrect_rratio .041666667){label}(uuid "{uid("pad/U6/EP")}"))')
    for x in (-.555,.555):
        yield (f'(pad "" smd roundrect (at {x} 0)(size .89 1.13)(layers "B.Paste")'
               f'(roundrect_rratio .056179775)(uuid "{uid("paste/U6/"+str(x))}"))')


def internal(pad):
    # Expose RUN and the supply and ground terminals to the rest of the board.
    return (pad.ref in ('L3','R20') or (pad.ref=='U6' and pad.pin!='1')
            or (pad.ref,pad.pin)==('C21','1'))


def obstacles():
    # Reserve only the component side. All via centres must also stay clear.
    yield '-',0,-2.90,6.90,3.20,4.20,.205,.38
    yield '-',0,-3.40,3.97,1.30,.64,.205,.38
    yield '-',0,-5.00,8.50,.65,2.90,.205,.38


def copper(parts, xy):
    """Bridge U6 to its capacitors on B.Cu per §10.1, with no switch vias."""
    assert parts['U6'][1:3] == (-2.9,5.5) and parts['L3'][1:3] == (-2.9,8.1)
    tracks = [
        ('STO',.4,(-1.9,6.65),(-.7,6.65)),
        ('V3',.4,(-3.9,6.65),(-5.1,6.65)),
        ('V3',.45,(-5.1,6.65),(-5.1,7.4),(-4.9,7.6),(-4.9,10.25)),
        ('GND',.4,(-.7,4.9),(-1.4,4.9),(-2,5.5),(-3.8,5.5),(-4.4,4.9),(-5.1,4.9)),
        ('GND',.35,(-2.9,6.65),(-2.9,5.5)),
        ('GND',.25,(-3.4,4.35),(-3.4,5.5)),
        ('GND',.25,(-2.4,4.35),(-2.4,5.5)),
        ('GND',.25,(-2.9,3.5),(-2.9,5.5)),
        ('SET3',.2,(-3.9,3.5),(-3.9,4.35)),
    ]
    for s,net in [(1,'LX1'),(-1,'LX2')]:
        x,t = -2.9+s*.5,-2.9+s*.8
        tracks.append((net,.32,(x,6.65),(x,7.05),(t,7.35),(t,8.1)))
    for i,(net,width,*points) in enumerate(tracks):
        for j,(a,b) in enumerate(zip(points,points[1:])):
            key = uid(f'buck/{i}/{j}')
            yield (f'(segment (start {xy(*a)})(end {xy(*b)})(width {width})(layer "B.Cu")'
                   f'(net "{net}")(uuid "{key}"))')
