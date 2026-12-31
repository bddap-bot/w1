"""D2 rear fixture key, board identification and paste-free optical targets."""
from schematic import uid

# X and Y as seen through the front with twelve o'clock up.
TARGETS = {
    'F': [(-19.45, -8.8), (-20.65, 12.7), (8.4, -8.85)],
    'B': [(-20.87, -9.10), (17.25, -9.6), (-20.45, 12.7)],
}
LEGEND = dict(SWDCLK='C', SWDIO='D', GND='G', RESET='R', VTREF='V', VMON='M',
              **{f'AUX{i}': str(i) for i in range(1, 7)})


def label(ref, text, x, y, side='B', size=.8):
    mirror = '(justify mirror)' if side == 'B' else ''
    return (f'(gr_text "{text}" (at {100+x:.4f} {100-y:.4f} 0)(layer "{side}.SilkS")'
            f'(effects (font (size {size} {size})(thickness 0.12)){mirror})'
            f'(uuid "{uid("legend/"+ref)}"))')


def markings(scene, design):
    assert scene['id'] == 'D2'
    yield label('rev', 'W1 D2', 16.55, -12.35, 'F', 1.0)
    x,y = design['cad_reservations']['PV1']['center_mm']
    for pin, mark, dy in [('POS','+',10.8),('NEG','-',-10.8)]:
        yield label('PV1/'+pin, mark, x+4.5, y+dy, 'F')
    # Circuit 1 is the sensor return. Point at its solder tail. Align the
    # power marks with circuits 2 and 4 on the accessible side of the plug.
    x,y = design['cad_reservations']['J3']['center_mm']
    assert (x,y) == (15.35,-3.85)
    assert design['parts']['J3']['nets'] == {'1':'GND','2':'STO','3':'NTC','4':'GND'}
    yield ('(gr_poly (pts (xy 113.70 105.05)(xy 113.10 104.75)(xy 113.10 105.35))'
           '(stroke (width 0)(type default))(fill yes)(layer "B.SilkS")'
           f'(uuid "{uid("legend/J3/pin1")}"))')
    yield label('J3/2', '+', x+2.25, y-.40)
    yield label('J3/4', '-', x+2.25, y+1.20)
    for i in range(1, 15):
        ref = f'TP{i}'
        x, y = design['cad_reservations'][ref]['center_mm']
        net = design['parts'][ref]['nets']['1']
        row = 0 if i <= 7 else 1
        assert abs(y - (11.88, 13.15)[row]) < .001
        # Tighten the lower legend pitch to clear C21's ground pad.
        yield label(ref, LEGEND[net], x if row else -.73+(i-1)*1.2, (10.75, 14.16)[row])
    yield label('swd', 'DIO=D CLK=C', 2.71, -12.65)
    yield ('(gr_poly (pts (xy 97.8 87.2)(xy 97.48 86.54)(xy 98.12 86.54))'
           '(stroke (width 0)(type default))(fill yes)(layer "B.SilkS")'
           f'(uuid "{uid("legend/key")}"))')
    for side, points in TARGETS.items():
        for i, (x,y) in enumerate(points, 1):
            ref = f'FID{side}{i}'
            assert abs(x) + 1 < 21.95 and -9.9 < y < 13.7
            yield (f'(footprint "W1D:Fiducial" (layer "{side}.Cu")(locked yes)'
                   f'(uuid "{uid(ref)}")(at {100+x:.4f} {100-y:.4f})'
                   f'(property "Reference" "{ref}" (at 0 0)(layer "{side}.Fab")(hide yes)'
                   f'(effects (font (size .5 .5)))(uuid "{uid(ref+"/ref")}"))'
                   '(attr smd board_only exclude_from_pos_files exclude_from_bom)'
                   f'(pad "" smd circle (at 0 0)(size 1 1)(layers "{side}.Cu" "{side}.Mask")'
                   f'(solder_mask_margin 0.5)(uuid "{uid(ref+"/pad")}")))')
