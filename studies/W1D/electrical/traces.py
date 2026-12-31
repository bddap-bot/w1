"""Route D2 copper. Inner GND and V3 zones require a refill."""
from dataclasses import replace
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

import harvester
import efuse
import buck
from markings import TARGETS
from optics import clearances
from schematic import uid

# Board coordinates of the finished unplated opening, cross-checked
# against the extracted CAD outline before routing.
FLEX_SLOT = (9.85, -5.48, 11.97, 5.48, .55)


def inputs(pads, parts):
    # Negotiate away from U6 using a reflected local fanout. This
    # reserves a clear bus approach from the module. display_fanout
    # discards the entire temporary launch up to the actual J1 lands.
    row = [p for p in pads if p.ref == 'J1' and p.pin]
    assert [p.pin for p in row] == [str(i) for i in range(1,11)]
    def approach(pad):
        # Set coarse approaches for the three DCK buffers. Keep both
        # ends of C38 aligned before expanding the routing rectangle.
        offset = {'C38':-.30, 'R31':.14, 'U14':.29, 'R34':.45,
                  'R37':.46, 'R6':-.305, 'U2':-.20}.get(pad.ref)
        if offset:
            return replace(pad,y=round(pad.y+offset,6))
        if pad.ref in ('U3','R12'):
            # Keep the established breaker corridors. Fixed tracks still
            # terminate on the actual lands, checked in the exported plots.
            offset = -.030 if pad.ref=='U3' else -.060
            return replace(pad,y=round(pad.y+offset,6))
        if pad.ref=='C32':
            return replace(pad,x=round(pad.x+.13,6))
        if pad.ref == 'J1' and pad.pin:
            return replace(pad, net=row[-int(pad.pin)].net)
        if pad.ref in ('R53','R54','R5','R7','C7','C8','C9'):
            return replace(pad, y=round(-.30-pad.y, 2))
        return pad

    pads = [approach(p) for p in pads]
    small = {(p.ref, p.pin): p for p in pads if p.package == 'C1005'}
    for pad in pads:
        # Hold the negotiated approaches on the east side of the IR
        # cluster and at the microphone bypass. Recenter the LED escapes below, then check the final
        # tracks against the full shifted lands in KiCad.
        dx = {'BZ1':.33, 'D2':.38, 'Q3':.025, 'R34':.04, 'R38':.285, 'R40':.135, 'C37':.12,
              'U11':.03, 'R6':.12, 'U15':-.02, 'R2':.035, 'U13':-.075}.get(pad.ref)
        if dx:
            pad = replace(pad, x=round(pad.x+dx,6), y=round(pad.y+(.05 if pad.ref=='BZ1' else 0),6))
        # Keep the same approaches for the load switches, display buffer
        # and eFuse passives as their placement moves inside the grid.
        # Endpoints stay inside the shifted lands. Check actual copper after refill.
        dy = {'U8':.15, 'U15':-.105, 'C28':-.11, 'R49':-.065,
              'R15':.020, 'C12':.030, 'R3':.06, 'R32':.035, 'R33':.035}.get(pad.ref)
        if dy:
            assert abs(dy)+.05+.075 <= pad.h/2
            pad = replace(pad, y=round(pad.y+dy,6))
        # Bound the charger routing corridor independently of the detailed
        # bypasses. Terminate at coarse launches, then fit the local copper
        # and check the full pads, vias and fixed tracks before plotting.
        if pad.ref == 'R1':
            # Preserve the global RESET and V3 approaches. Recenter
            # both ends at the shifted resistor in the detail pass.
            pad = replace(pad, x=round(pad.x+.20,6))
        if pad.ref == 'C45':
            continue  # fixed parallel extension of C14
        if pad.ref == 'C15':
            assert pad.pin in ('1','2') and pad.side == 'B'
            yield ('-' if pad.pin == '1' else 'GND'),0,-14.27,(
                6.60 if pad.pin == '1' else 5.65),.60,.45,.205,.38
            continue
        if pad.ref == 'R17':
            pad = replace(pad, x=-15.28, y=7.02 if pad.pin == '1' else 5.52)
        if pad.ref == 'C37':
            # Keep the approach below KEY1 while leaving the ground via
            # clear of M1. The snapped launch stays within the real land.
            assert abs(9.5-pad.y)+.075 <= pad.h/2
            pad = replace(pad, y=9.46, h=1.30)
        # Use wider approach corridors at J2. The detail pass takes
        # each connection to the actual 0.25 mm DPL land.
        if pad.package=='DPL0002':
            x = -15.70 if pad.ref=='TVS3' else -15.68
            y = parts[pad.ref][2]
            yield pad.net,0,x,round(y+(.35 if pad.y>y else -.35),6),.5,.3,.205,.38
            continue
        shift = {'J2':.05, 'R11':.05, 'R16':.14}.get(pad.ref)
        if shift:
            assert shift + .075 <= pad.w/2
            pad = replace(pad, x=round(pad.x+shift,6))
        if pad.ref=='C13':
            # Coarse targets in the USB corridor. detail_escapes moves
            # the neighbouring through-via clear of the full VIN5 land.
            assert (pad.w,pad.h)==(1.13,1.42)
            x,y = -15.095, {'1':4.39,'2':1.89}[pad.pin]
            assert abs(round(x,1)-pad.x)+.075 <= pad.w/2
            assert abs(round(y,1)-pad.y)+.075 <= pad.h/2
            pad = replace(pad,x=x,y=y,w=1.20,h=1.20)
        if pad.ref == 'C33':
            # Negotiate two approach corridors south of U10. Use the
            # ground via to the east as a keepout for other signals, then
            # finish both connections directly on B.Cu in compass_loop.
            x = {'1':3.32, '2':4.28}[pad.pin]
            yield pad.net,0,x,-8.45,.56,.62,.205,.38
            continue
        if pad.package in ('C1005','C_GRM18_X7R'):
            # Reserve extra copper clearance for bypasses. The C1005
            # routing targets sit 30 µm outward within their copper lands.
            x,y = pad.x,pad.y
            if pad.package == 'C1005':
                other = small[pad.ref, '2' if pad.pin=='1' else '1']
                x = round(x+(x-other.x)*.03/.90, 6)
                y = round(y+(y-other.y)*.03/.90, 6)
                w,h = .56,.62
            else:
                w,h = .90,.95
            if pad.w>pad.h:
                w,h = h,w
            assert pad.w+2*abs(x-pad.x) <= w and pad.h+2*abs(y-pad.y) <= h, pad
            pad = replace(pad, x=x, y=y, w=w, h=h)
        if pad.package in ('R_0402','R_0402_CC','CPF0402','ERA2A_PMIC'):
            # Reserve a larger rectangle for routing. At R10 and R14 the
            # negotiated targets sit slightly off-centre inside the lands.
            x,y = pad.x,pad.y
            if pad.package=='R_0402_CC':
                assert pad.ref=='R10'
                x = round(x + {'1':-.015,'2':.015}[pad.pin], 6)
                y = round(y+.02, 6)
                w,h = .50,.52
            elif pad.package=='CPF0402':
                assert pad.ref=='R14'
                x = round(x + {'1':.01,'2':-.01}[pad.pin], 6)
                w,h = .54,.64
            elif pad.package=='ERA2A_PMIC':
                w,h = {'R18':(.52,.54), 'R19':(.54,.52), 'R20':(.54,.64)}[pad.ref]
            else:
                w,h = (.54,.64) if pad.w<pad.h else (.64,.54)
            assert pad.w + 2*abs(x-pad.x) <= w and pad.h + 2*abs(y-pad.y) <= h, pad
            pad = replace(pad, x=x, y=y, w=w, h=h)
        if pad.ref=='Y1':
            # Reserve wide approaches on the outside of both XL pads.
            # Even after snapping, the targets must lie on real copper.
            x = round(pad.x + {'1':-.175, '2':.175}[pad.pin], 6)
            assert abs(round(x,1)-pad.x) < pad.w/2 and pad.h == 1
            pad = replace(pad, x=x, w=.75, h=1.4)
        if pad.ref in ('C3','C4'):
            # Keep the sensitive crystal exits and ground returns reserved
            # independently of the smaller copper and paste lands.
            y = round(pad.y + (.03 if pad.pin=='2' else -.03), 6)
            assert pad.w<=.55 and pad.h+.06<=.56
            net = '-' if harvester.internal(pad) else pad.net
            yield net,0,pad.x,y,.55,.56,.205,.38
        elif pad.ref=='U7':
            assert sorted((pad.w,pad.h)) == [.35,.45]
            w,h = (.55,.35) if pad.w>pad.h else (.35,.55)
            yield pad.net,0,pad.x,pad.y,w,h,.205,.38
        elif pad.ref=='U11':
            # Extend the routing exclusion 25 µm along each end of the pad.
            assert sorted((pad.w,pad.h)) == [.35,.375]
            w,h = (.425,.35) if pad.w>pad.h else (.35,.425)
            yield pad.net,0,pad.x,pad.y,w,h,.205,.38
        elif efuse.internal(pad) or buck.internal(pad) or (harvester.internal(pad) and pad.pin != "EP"):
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
    yield from efuse.obstacles()
    yield '-',0,-11.45,-10.3,1.6,1.2,.23,.405
    # Match the inner-plane recess under L1. Keep the reset trace and
    # through-vias out of the coil area, leaving B.Cu for the two feeds.
    for layer in (1,2):
        yield '-',layer,-17.20,13.55,4.70,6.30,.205,.38
    # Keep switch vias out of the short NFC2 escape to the left of L1.
    yield '-',1,-20.075,13.55,1.05,6.30,0,.38
    # Keep the receiver's exposed paddle off both traces and vias.
    _, x, y, _, h = parts['U16']
    yield '-',0,x,y,1.05,h,.205,.38
    for layer,side in enumerate(('B','F','In2')):
        for x,y in TARGETS.get(side,[]):
            yield '-',layer,x,y,2,2,.23,.405
        # Contract the coarse flex obstacle on the solar side by 0.34
        # and at each end by 0.02 for provisional STO, C26 and SD_SW.
        # KiCad checks the full routed slot after the detail pass.
        left, bottom, right, top, _ = FLEX_SLOT
        coarse = round(right-left-.34, 2)
        assert top == -bottom
        slot = (round(left+coarse/2,2), 0, coarse, round(top-bottom-.04,2))
        for x,y,w,h in [slot,(11.15,7.15,.6,.6)]:
            yield '-',layer,x,y,w,h,.49,.66
    # Preserve the SCL escape between the accelerometer and compass.
    yield '-',0,2.6,-6.9,.7,.7,0,.42
    for ref in ('U7','U10','U11','U12','Y1','M1'):
        side, *rect = parts[ref]
        # Global routing uses nominal LGA spans. The final pass checks
        # all through-vias against the maximum package dimensions.
        if ref=='U11':
            rect = [round(rect[0]+.03,6),rect[1],2,2]
        if ref in ('U7','U10'):
            rect[2:] = [3,3] if ref=='U7' else [2,2]
        if ref=='Y1':
            # Give the clock can a 0.15 mm lateral and 0.05 mm
            # vertical guard in addition to the normal via clearance.
            rect[2:] = [2,1.2]
        yield '-',int(side=='F'),*rect,0,.25


def detail_escapes(paths, pads, parts):
    """Finish congested areas in 0.1 mm units after global routing."""
    # Clear the U7 body with the V3 via. Jog IR_TX after the RUN via,
    # and move the SWDCLK bend on front copper to clear V3's annulus.
    # Run SENS_EN through C13's land gap and VBUS south of its ground pad.
    edits = {
        # C15 now returns directly to the planes. Discard its complete
        # approach back to the USB shield, which has its own return.
        'GND B -168 46 -162 52': [],
        'GND B -162 52 -162 58': [],
        'GND B -162 58 -159 61': [],
        'GND B -159 61 -147 61': [],
        'GND B -147 61 -143 57': [],
        # Terminate on the shifted R1 and keep this via off both lands.
        'V3 V -162 66': ['V3 V -164 62'],
        'V3 B -162 66 -168 60': ['V3 B -164 62 -166 60', 'V3 B -166 60 -170 60'],
        # Leave the C15 ground barrel free through all six layers.
        'KEY1 In2 -146 76 -146 41': ['KEY1 In2 -146 76 -146 74',
            'KEY1 In2 -146 74 -139 67',
            'KEY1 In2 -139 67 -139 59',
            'KEY1 In2 -139 59 -146 52',
            'KEY1 In2 -146 52 -146 41'],
        'SENS_EN F -149 74 -144 69': ['SENS_EN F -149 74 -149 58'],
        'SENS_EN F -144 69 -144 53': ['SENS_EN F -149 58 -144 53'],
        'BUZZ F -146 46 -140 52': ['BUZZ F -146 46 -139 53'],
        'BUZZ F -140 52 -140 79': ['BUZZ F -139 53 -139 78'],
        'BUZZ F -140 79 -141 80': ['BUZZ F -139 78 -141 80'],
        # Land the C14 return next to the C45 ground bridge. The
        # IR_EN via then fits between C45 and the V3 trunk to C21.
        'GND V -65 86': ['GND V -65 84'],
        'GND B -65 86 -58 79': ['GND B -65 84 -63 84'],
        'IR_EN V -58 88': ['IR_EN V -56 88'],
        'IR_EN In2 -24 84 -54 84': ['IR_EN In2 -24 84 -52 84'],
        'IR_EN In2 -54 84 -58 88': ['IR_EN In2 -52 84 -56 88'],
        'IR_EN F -58 88 -57 87': ['IR_EN F -56 88 -57 87'],
        # Keep the settled sensor bus and USB escapes. Turn AUX1 above
        # the temperature reference on In2 without adding a layer change.
        'AUX1 In2 -73 103 -89 87': ['AUX1 In2 -73 103 -75 101'],
        'AUX1 In2 -89 87 -89 86': ['AUX1 In2 -75 101 -97 101'],
        'AUX1 In2 -89 86 -94 81': ['AUX1 In2 -97 101 -117 81'],
        'AUX1 In2 -94 81 -128 81': ['AUX1 In2 -117 81 -128 81'],
        # Center the XL2 junction under the crystal, and continue XL1
        # to the middle of the other land. Keep both final turns at 45°.
        'XL1 B -130 20 -133 20': ['XL1 B -128 20 -133 20'],
        'XL2 B -115 20 -112 20': ['XL2 B -117 20 -112 20'],
        'XL2 B -124 2 -124 11': ['XL2 B -124 2 -124 13'],
        'XL2 B -124 11 -115 20': ['XL2 B -124 13 -117 20'],
        'IR_K B 113 149 113 145': ['IR_K B 109 149 109 145'],
        'IR_K B 113 145 120 138': ['IR_K B 109 145 116 138'],
        'IR_K B 120 138 123 138': ['IR_K B 116 138 123 138'],
        'IR_A B 140 149 150 149': ['IR_A B 136 149 150 149'],
        # At the upper right, move BUZZ off the anode. Stack the SDA,
        # SCL and KEY1 vias along X=16.2 west of the piezo land. Keep
        # SWDIO clear of both C37 and the inner-layer clock trace.
        'BUZZ V 131 152': ['BUZZ V 127 152'],
        'BUZZ F 85 152 131 152': ['BUZZ F 85 152 127 152'],
        'BUZZ In2 131 152 211 72': ['BUZZ In2 127 152 207 72', 'BUZZ In2 207 72 211 72'],
        'SENS_SCL V 166 79': ['SENS_SCL V 162 81'],
        'SENS_SCL F 169 76 166 79': ['SENS_SCL F 167 76 162 81'],
        'SENS_SCL F 221 76 169 76': ['SENS_SCL F 221 76 167 76'],
        'SENS_SCL In2 166 79 168 77': ['SENS_SCL In2 162 81 168 75'],
        'SENS_SCL In2 168 77 168 71': ['SENS_SCL In2 168 75 168 71'],
        'SDA_SW V 163 73': ['SDA_SW V 162 74'],
        'SDA_SW B 158 60 166 68': ['SDA_SW B 158 60 162 64'],
        'SDA_SW B 166 68 166 70': ['SDA_SW B 162 64 162 74'],
        'SDA_SW B 166 70 163 73': [],
        'SDA_SW F 163 73 171 73': ['SDA_SW F 162 74 163 73', 'SDA_SW F 163 73 171 73'],
        'SDA_SW In2 148 88 163 73': ['SDA_SW In2 148 88 162 74'],
        'KEY1 V 162 84': ['KEY1 V 162 88'],
        'KEY1 In2 201 51 168 84': ['KEY1 In2 201 51 164 88'],
        'KEY1 In2 168 84 162 84': ['KEY1 In2 164 88 162 88'],
        'KEY1 B 162 84 142 104': ['KEY1 B 162 88 146 104'],
        'KEY1 B 142 104 126 104': ['KEY1 B 146 104 126 104'],
        'SWDIO V 127 88': ['SWDIO V 125 89'],
        'SWDIO F 137 83 132 83': ['SWDIO F 137 83 131 83'],
        'SWDIO F 132 83 127 88': ['SWDIO F 131 83 125 89'],
        'SWDIO B 127 88 125 86': ['SWDIO B 125 89 122 86'],
        'SWDIO B 125 86 99 86': ['SWDIO B 122 86 99 86'],
        # Carry the switched sensor bus past the corner before turning.
        'SD_SW F 96 60 118 60': ['SD_SW F 96 60 124 60'],
        'SD_SW F 118 60 121 57': ['SD_SW F 124 60 127 57'],
        'SD_SW F 121 57 139 57': ['SD_SW F 127 57 139 57'],
        # Keep the 0.8 mm C26 return, heading south instead of west.
        'GND V 123 9': ['GND V 131 1'],
        'GND B 123 9 131 9': ['GND B 131 1 131 9'],
        # The compass capacitor returns directly to pin 6. Remove the
        # coarse approaches and redundant via before adding the two legs.
        'MAGREF B 33 -85 43 -75': [],
        'MAGREF B 43 -75 43 -73': [],
        'GND B 50 -85 43 -85': [],
        'GND V 50 -85': [],
        'RESET B -178 60 -177 59': ['RESET B -180 60 -178 58', 'RESET B -178 58 -178 36'],
        'RESET B -177 59 -177 44': [],
        'RESET B -177 44 -178 43': [],
        'RESET B -178 43 -178 36': [],
        'V3 V 23 -50': ['V3 V 24 -50'],
        'V3 B 23 -50 18 -55': ['V3 B 24 -50 19 -55','V3 B 19 -55 18 -55'],
        'SWDCLK F 32 -93 32 -52': ['SWDCLK F 32 -93 32 -51'],
        'SWDCLK F 32 -52 25 -45': ['SWDCLK F 32 -51 26 -45'],
        'SWDCLK F 25 -45 21 -45': ['SWDCLK F 26 -45 21 -45'],
        'IR_TX In2 51 -29 25 -55': ['IR_TX In2 51 -29 38 -42', 'IR_TX In2 38 -42 38 -43',
                                     'IR_TX In2 38 -43 26 -55'],
        'IR_TX In2 25 -55 12 -55': ['IR_TX In2 26 -55 12 -55'],
        # Take R37 to U14's return between the two DCK rows. The
        # original drill would break into the shifted resistor mask.
        'GND V 56 -27': [],
        'GND B 56 -27 56 -20': [
            'GND B 56 -20 60 -16', 'GND B 60 -16 60 -7', 'GND B 60 -7 58 -5'],
        # Give R6 a short ground return clear of AUX3 on In2.
        'GND B 7 80 4 77': ['GND B 7 80 4 73'],
        'GND B 4 77 4 73': [],
        # Replace doglegs into the three suppressors with short
        # land-centered entries. The last few microns are set below.
        'CC1 B -157 -16 -159 -14': ['CC1 B -157 -16 -164 -14'],
        'CC1 B -159 -14 -164 -14': [],
        'CC2 B -157 5 -158 4': ['CC2 B -157 5 -164 4'],
        'CC2 B -158 4 -164 4': [],
        'VBUS B -168 10 -155 10': ['VBUS B -168 10 -167 9','VBUS B -167 9 -154 9'],
        'VBUS B -155 10 -152 7': ['VBUS B -154 9 -152 7'],
        # Keep the radio ground via out of the C13 ground land.
        'GND V -147 9': ['GND V -147 8'],
        'GND B -147 9 -148 8': ['GND B -147 8 -148 7'],
        'GND B -148 8 -148 2': ['GND B -148 7 -148 2'],
        'SENS_EN V -156 34': ['SENS_EN V -157 31'],
        'SENS_EN F -156 41 -156 34': ['SENS_EN F -156 41 -156 32','SENS_EN F -156 32 -157 31'],
        'SENS_EN In2 -156 34 -155 33': ['SENS_EN In2 -157 31 -155 29'],
        'SENS_EN In2 -155 33 -155 7': ['SENS_EN In2 -155 29 -155 7'],
    }
    # Move the last vias off the antenna edge and return U12 above
    # KEY3. Folding NFC2 off F.Cu saves one via and frees the IR_TX
    # crossing. Replace whole runs between fixed routing anchors.
    edits.update({
        'GND V 108 -104': ['GND V 110 -104'],
        'GND V -164 -105': ['GND V -164 -104'],
        'GND F 108 -104 108 -95': ['GND F 110 -104 110 -99', 'GND F 110 -99 108 -97',
                                    'GND F 108 -97 108 -95'],
        'GND B -164 -105 -157 -105': ['GND B -164 -104 -163 -105', 'GND B -163 -105 -157 -105'],
        'KEY3 V 102 -106': ['KEY3 V 103 -104'],
        'KEY3 V -60 -106': ['KEY3 V -90 -100'],
        'IR_TX V -77 -106': ['IR_TX V -74 -97'],
        'NFC2 V -69 -100': ['NFC2 V -79 -101'],
        'NFC2 V -83 -101': [],
    })
    paths = list(paths)
    for net, start, end, sections in [
        # Lift the front clock trace over BUZZ and KEY1 before it drops
        # to In2. Hold both endpoints fixed so the inner bus stays put.
        ('SENS_SCL', (-134,91), (-151,80),
         [('F', [(-137,88),(-143,88),(-147,84),(-147,83),(-150,80),(-151,80)])]),
        ('KEY3', (110,-95), (72,-104),
         [('In2', [(103,-102),(103,-104)]), ('F', [(72,-104)])]),
        ('KEY3', (23,-99), (-96,-87),
         [('F', [(16,-106),(-84,-106),(-90,-100)]), ('In2', [(-90,-93),(-96,-87)])]),
        ('IR_TX', (-48,-86), (-75,-60),
         [('F', [(-50,-86),(-61,-97),(-74,-97)]), ('B', [(-74,-61),(-75,-60)])]),
        ('NFC2', (-62,-100), (-162,-86),
         [('B', [(-68,-100),(-70,-102),(-78,-102),(-79,-101)]),
          ('In2', [(-84,-106),(-142,-106),(-162,-86)])]),
    ]:
        point = start
        while point != end:
            x, y = point
            old, = [p for p in paths if p.startswith(net+' ') and p.split()[2:4]==[str(x),str(y)]
                    and p.split()[1]!='V']
            paths.remove(old)
            point = tuple(map(int, old.split()[4:]))
        x,y = start
        for layer, points in sections:
            for u,v in points:
                paths.append(f'{net} {layer} {x} {y} {u} {v}')
                x,y = u,v
        assert (x,y)==end
    # Approach U1.1 diagonally so the trace stays inside the land
    # where it enters the rear antenna margin. Keep the via outside R16.
    paths.extend(['GND V -152 -104', 'GND B -152 -104 -149 -104', 'GND B -149 -104 -146 -107'])
    final = []
    for route in paths:
        final.extend(edits.pop(route, [route]))
    assert not edits, edits
    # Leave both return vias and the piezo signal barrel outside
    # the 2.10 mm maximum pressure sensor, including the via rings.
    for net,old,new in [('GND','77 159','76 159'), ('GND','102 159','103 160'),
                        ('BUZZ','77 138','76 138')]:
        assert f'{net} V {old}' in final
        final = [line.replace(' '+old,' '+new) if line.startswith(net+' ') else line for line in final]
    from math import hypot
    lands = [p for p in pads if p.ref=='C13']
    assert len(lands)==2
    body_conflicts = []
    for route in final:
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
    return final


def display_fanout(paths, pads):
    """Replace the complete provisional J1 launch, including its vias."""
    # Preserve the paired approaches from the radio, and all other
    # negotiated buses except the AUX4 dogleg around the connector.
    # Coordinates here are grid points (100 µm). No terminal identity
    # is inferred from the internal router's provisional lane order.
    from collections import Counter

    signals = ('LCD_SCLK', 'LCD_SI', 'LCD_SCS', 'LCD_VCOM')
    row = sorted((p for p in pads if p.ref == 'J1' and p.pin), key=lambda p: -p.y)
    assert [p.net for p in row] == [*signals, 'DISP', 'V3','V3','V3','GND','GND']

    def local(net, layer, x, y, *end):
        if net in signals:
            if layer in ('V','B'):
                return x > -55
            return x >= -90 or (net == 'LCD_SCS' and x == -97)
        if net == 'AUX4' and layer == 'F':
            return 0 < y <= 100 and x <= -28
        if net == 'DISP':
            return (layer in ('V','B') and x < 0) or (layer == 'F' and x == 3)
        if net in ('V3','GND'):
            a,b = end or (x,y)
            return min(x,a) <= 0 and max(x,a) >= -25 and min(y,b) <= 30 and max(y,b) >= -30
        return False

    removed = Counter()
    for line in paths:
        net, layer, *coords = line.split()
        if local(net, layer, *map(int,coords)):
            removed[net] += 1
        else:
            yield line
    assert removed == dict(GND=4, V3=8, DISP=6, AUX4=4, LCD_SCLK=8,
                           LCD_SI=9, LCD_SCS=7, LCD_VCOM=9), removed
    # Keep the SPI pair on opposite sides of In1 ground. Take AUX4
    # east of their via row. C8/C9 now share a local supply via with
    # the three tied inputs, with a new ground return at C8.
    for net, layer, points in [
        ('LCD_SCLK', 'V', [(-23,24)]),
        ('LCD_SI', 'V', [(-22,17)]),
        ('LCD_SCS', 'V', [(-22,10)]),
        ('LCD_VCOM', 'V', [(-23,3)]),
        ('LCD_SCLK', 'B', [(-29,26),(-27,24),(-23,24),(-22,23),(-13,23)]),
        ('LCD_SI', 'B', [(-29,17),(-22,17),(-21,18),(-13,18)]),
        ('LCD_SCS', 'B', [(-29,8),(-27,10),(-22,10),(-19,13),(-13,13)]),
        ('LCD_VCOM', 'B', [(-29,-2),(-24,3),(-23,3),(-22,3),(-17,8),(-13,8)]),
        ('DISP', 'B', [(-30,-11),(-28,-11),(-19,-2),(-19,0),(-16,3),(-13,3),(-5,3)]),
        ('DISP', 'V', [(-5,3)]),
        ('GND', 'V', [(-22,-26)]),
        ('GND', 'B', [(-13,-18),(-13,-23),(-16,-26),(-22,-26)]),
        ('V3', 'V', [(-22,-16)]),
        ('V3', 'B', [(-30,-28),(-30,-19),(-27,-16),(-22,-16),(-19,-13),(-13,-13),(-13,-8),(-13,-3)]),
        ('DISP', 'F', [(3,35),(-5,27),(-5,3)]),
        ('AUX4', 'F', [(-28,100),(-28,52),(-13,37),(-13,-6),(-7,-12)]),
        ('LCD_SCLK', 'In2', [(-90,4),(-36,4),(-29,-3),(-19,-3),(-16,0),(-16,18),(-22,24),(-23,24)]),
        ('LCD_SCS', 'In2', [(-97,15),(-50,15),(-45,10),(-22,10)]),
        ('LCD_SI', 'F', [(-90,4),(-36,4),(-29,-3),(-19,-3),(-16,0),(-16,11),(-22,17)]),
        ('LCD_VCOM', 'F', [(-89,12),(-32,12),(-23,3)]),
        ('GND', 'V', [(-46,-14)]),
        ('GND', 'B', [(-46,-14),(-40,-14)]),
    ]:
        if layer == 'V':
            for x,y in points:
                yield f'{net} V {x} {y}'
        else:
            for (x,y),(a,b) in zip(points, points[1:]):
                assert x == a or y == b or abs(x-a) == abs(y-b)
                yield f'{net} {layer} {x} {y} {a} {b}'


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


def battery(paths):
    # Keep the converter and charger escapes. Replace both negotiated
    # approaches to J3.2 with a short B.Cu connection to the In3 trunk.
    vias = {(-49,35),(-9,75),(74,-53),(25,-104)}
    bypass = {(121,-89,121,-73), (121,-73,128,-66), (128,-66,128,-54),
              (128,-54,139,-43), (139,-43,145,-43), (145,-43,148,-43),
              (148,-43,153,-38), (153,-38,153,-33), (153,-33,155,-31)}
    rear = []
    for route in paths:
        net, layer, *coords = route.split()
        if net != 'STO':
            yield route
        elif layer=='B':
            segment = tuple(map(int,coords))
            if segment in bypass:
                bypass.remove(segment)
            else:
                rear.append(route)
        elif layer=='V' and tuple(map(int,coords)) in vias:
            vias.remove(tuple(map(int,coords)))
            yield route
    assert not vias and not bypass, (vias,bypass)
    yield from rear
    yield 'STO B 145 -43 135 -43'
    yield 'STO V 135 -43'
    for line in [
        [(74,-53),(76,-53),(95,-72),(124,-72),(135,-61),(135,-43)],
        [(-9,75),(-9,68),(14,45),(14,42),(49,7),(49,-29),(73,-53),(74,-53)],
        [(-49,35),(-42,35),(-9,68)],
        [(25,-104),(65,-104),(97,-72)],
    ]:
        for (x,y),(a,b) in zip(line,line[1:]):
            yield f'STO In3 {x} {y} {a} {b}'


def control_links(paths, pads):
    """Use the settled fanout with a short supervisor link across the display bus."""
    # Retain the negotiated neighbours and route RUN across four layers.
    # The global router can only use B, F and In2.
    run = {(p.ref,p.pin,p.side,round(p.x,3),round(p.y,3)) for p in pads if p.net=='RUN'}
    assert run == {('U5','1','B',7.1,-6.45), ('U6','1','B',-1.9,4.35)}, run
    # The original LCD_DISP junction blocks the front channel. Require its
    # complete local geometry before moving the via from (9,11) to (0,8).
    junction = {('V',9,11), ('F',9,11,9,8), ('F',9,8,16,1), ('In2',18,20,9,11)}
    for route in paths:
        net,layer,*coords = route.split()
        if net=='RUN':
            continue
        if net=='LCD_DISP':
            edge = (layer,*map(int,coords))
            if edge in junction:
                junction.remove(edge)
                continue
        yield route
    assert not junction, junction

    def link(net, start, sections):
        # Grid units are tenths of a millimetre. Every layer change needs a via.
        from math import hypot
        total = inner = 0
        x,y = start
        for i,(layer,points) in enumerate(sections):
            if i:
                yield f'{net} V {x} {y}'
            for a,b in points:
                distance = hypot(a-x,b-y)
                total += distance
                if layer=='In3':
                    inner += distance
                yield f'{net} {layer} {x} {y} {a} {b}'
                x,y = a,b
        if net=='RUN':
            assert len(sections)==5 and total<=180 and inner<=30

    yield from link('LCD_DISP', (16,1), [
        ('F', [(7,1),(0,8)]),
        ('In2', [(6,8),(18,20)]),
    ])
    # Limit the cut across V3 near U14 to 3 mm.
    yield from link('RUN', (71,-65), [
        ('B', [(71,-74)]),
        ('In2', [(47,-50),(47,-40),(48,-39)]),
        ('F', [(45,-36),(40,-36),(27,-23),(27,-4),(18,5),(14,5),(2,17)]),
        ('In3', [(0,19),(0,20),(-3,23),(-15,23),(-18,26),(-18,30),(-19,31)]),
        ('B', [(-19,44)]),
    ])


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
    obstacles = ''.join(' '.join(map(str,line))+'\n' for line in inputs(pads,parts))
    with TemporaryDirectory() as tmp:
        router = Path(tmp)/'trial'
        run(['c++','-std=c++17','-O2',Path(__file__).with_name('trial.cpp'),'-o',router], check=True)
        routes = run([router],input=obstacles,text=True,capture_output=True)
    if routes.returncode or routes.stderr:
        raise RuntimeError(routes.stderr.strip() or f'Router exited with {routes.returncode}')

    paths = detail_escapes(control_links(battery(routes.stdout.splitlines()), pads), pads, parts)
    paths = list(display_fanout(paths, pads))
    paths.append('GND B 101 72 105 72')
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
        'STO B 145 -43 135 -43',                       # J3 to In3
        'STO B -9 75 -9 69', 'STO B -9 69 -7 67',     # In3 to C19
        'V3 B -51 67 -51 58',                          # C20 to V3 plane
        'GND B -7 57 -7 49', 'GND B -51 41 -51 49',   # C19 and C20
        'GND B -9 103 -18 103',                        # C21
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
        # Center the DCK entries after reserving flash around each
        # molded body. Drop the sensor bus south of the IR pull-downs.
        ('MIC_CLK',75,-16):(7.57,-1.6), ('DISP',22,55):(2.2,5.675),
        ('DISP',29,63):(2.9,6.45), ('DISP',29,62):(2.9,6.375),
        ('V3',29,50):(2.9,5.15), ('GND',7,63):(0.7,6.45),
        ('LCD_DISP',7,56):(0.7,5.8), ('LCD_DISP',13,56):(1.1,5.8),
        ('LCD_DISP',14,73):(1.31,7.605), ('IR_RAW',14,80):(1.16,8.26),
        ('GND',7,80):(.68,7.35), ('GND',4,73):(.29,7.605),
        ('SD_SW',54,2):(5.4,-0.1), ('SD_BUF',32,2):(3.2,-0.1),
        ('IR_RAW',50,-16):(5.,-2.06), ('IR_RAW',54,-11):(5.4,-1.4), ('IR_RAW',54,-12):(5.4,-1.66),
        ('IR_OUT',32,-11):(3.2,-1.4), ('IR_OUT',32,-16):(3.2,-2.06),
        ('IR_OUT',36,-20):(3.54,-2.45), ('IR_RAW',46,-20):(4.6,-2.46),
        ('GND',58,-5):(5.8,-0.75), ('GND',54,-5):(5.4,-0.75),
        ('V3',32,-5):(3.2,-0.75), ('SENS',90,2):(8.97,0.54),
        ('GND',80,2):(8.07,0.54), ('IR_RX',26,-20):(2.52,-2.45),
        ('SENS_SDA',37,-28):(3.69,-3.05), ('SENS_SDA',18,-28):(1.96,-3.04),
        ('SENS_SDA',41,-24):(4.1,-2.64), ('MIC_CLK',42,-31):(4.28,-3.11),
        ('GND',56,-20):(5.61,-2.46),
        ('GND',60,-16):(6.055,-2.015), ('GND',60,-7):(6.055,-1.005),
        # Midway between the RUN and MIC_CLK barrels on In2.Cu.
        ('IR_TX',51,-29):(5.1,-2.945), ('IR_TX',38,-42):(3.8,-4.245),
        ('KEY1',-146,78):(-14.6,8.), ('KEY1',-145,77):key_via, ('KEY1',-146,76):(-14.6,7.74),
        ('BUZZ',-141,80):(-14.,7.90), ('BUZZ',-141,82):buzz_via,
    }

    def point(net, coords):
        u,v = map(int,coords)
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
            elif route in power:
                power.remove(route)
                width = .40
            else:
                width = {'STO':.45, 'RUN':.15}[net] if kind=='In3' else .15
            lines.append(f'(segment (start {start})(end {end})(width {width})(layer "{kind}.Cu"){key}')
    assert not power and not returns, (power, returns)
    lines.extend(compass_loop(pads,xy))
    lines.extend(harvester.copper(pads,xy))
    lines.extend(buck.copper(parts,xy))
    lines.extend(efuse.copper(xy))
    from os import getenv
    if getenv('W1D_ROUTE_DIAGNOSTICS'):
        import json, re
        copper = []
        for l in lines:
            net = re.search(r'\(net "([^"]+)"',l)[1]
            layer = re.search(r'\(layer "(\w+)\.Cu"',l)
            values = [float(t) for t in re.findall(r'-?\d+(?:\.\d+)?', l.split('(layer')[0])]
            copper.append([net,layer[1] if layer else 'V',*values])
        for name, records in [('controls',obstacles.splitlines()),('grid',routes.stdout.splitlines()),
                              ('details',paths), ('lands',[list(vars(p).values()) for p in pads]),
                              ('bodies',list(parts.items())), ('copper', copper)]:
            for i in range(0,len(records),24):
                print('D2 route',name,i,json.dumps(records[i:i+24],separators=(',',':')))
    return lines, clearances(pads, paths)
