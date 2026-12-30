"""Emit the D2 connection study with embedded symbols. Check exported nets against source."""
import json
from subprocess import run
from uuid import NAMESPACE_URL, uuid5
from xml.etree import ElementTree

from design import OUT

COLUMNS = [
    ('U1', 'BLE, LF clock and NFC'),
    ('SW1', 'Controls and display'),
    ('TP1', 'Fixture and expansion'),
    ('J2', 'USB-C and input protection'),
    ('PV1', 'Harvest, charge and 3 V'),
    ('Q1', 'Cell sense, wake and gating'),
    ('Q5', 'Switched I/O and audio'),
    ('U15', 'IR, light and sound'),
]
OUTPUTS = {'U2': 'Y', 'U5': 'RESET_N', 'U7': 'INT1 INT2', 'M1': 'DATA',
           'U13': 'Y', 'U14': '1Y 2Y', 'U16': 'OUT'}
POWER_OUT = {'U6': 'VOUT', 'U8': 'VOUT', 'U15': 'VOUT'}
INPUTS = {'J1': 'SCLK SI SCS EXTCOMIN DISP', 'U2': 'A', 'U6': 'EN',
          'U8': 'ON', 'U13': 'A', 'U14': '1A 2A', 'M1': 'CLOCK', 'U15': 'ON'}


def kind(ref, name, net):
    if net == '-':
        return 'no_connect'
    for pins, role in [(POWER_OUT, 'power_out'), (OUTPUTS, 'output'), (INPUTS, 'input')]:
        if name in pins.get(ref, '').split():
            return role
    if name in ('VCC', 'VCCA', 'VCCB', 'VDD', 'VDDH', 'VIO', 'VDDA', 'VIN') and net in ('V3', 'SENS', 'IR3'):
        return 'power_in'
    if name in ('SDA', 'SCL') or (ref == 'U1' and name.startswith('P')):
        return 'bidirectional'
    return 'passive'


def uid(key):
    return str(uuid5(NAMESPACE_URL, 'W1D/elec/'+key))


def mm(tick):
    return round(tick * 1.27, 4)


def draw(parts):
    sheet, lib = [], []
    root = uid('root')

    def note(text, x, y, size):
        sheet.append(f'(text "{text}" (at {mm(x)} {mm(y)} 0) (effects (font (size {size} {size})))'
                     f'(uuid "{uid(text)}"))')

    note('W1   /   D2 DIRECT     •     Electrical study     /     NOT FOR FABRICATION', 331, 20, 3.8)
    note('Matching net labels connect. Crosses denote intentional opens including high straps. '
         'Named terminals on provisional parts require a landing and polarity check.', 331, 32, 1.75)
    note('Partial layout   /   No pack approval or hardware tests', 209, 433, 2)
    refs = list(parts)
    offsets = [refs.index(ref) for ref, _ in COLUMNS]+[len(parts)]
    assert sorted(set(offsets)) == offsets and offsets[0] == 0
    for col, (_, heading) in enumerate(COLUMNS):
        x, y = 53 + 79*col, 53
        note(f'{col+1:02}    {heading}', x, 43, 2)
        for ref in refs[offsets[col]:offsets[col+1]]:
            part = parts[ref]
            count = (len(part.nets)+1)//2
            h = 2 + 1.5*(count-1)
            w = 13 if len(part.nets) > 2 else 6
            y += h + 6
            symbol, placed, labels = [], [], []
            for name, value, offset in [('Reference', ref, 4.5), ('Value', part.value, 2)]:
                for arr, px, py in [(symbol, 0, h+offset), (placed, x, y-h-offset)]:
                    arr.append(f'(property "{name}" "{value}" (at {mm(px)} {mm(py)} 0)'
                               '(effects (font (size 1.27 1.27))))')
            symbol.append(f'(symbol "{ref}_0_1"(rectangle (start {-mm(w)} {mm(h)}) (end {mm(w)} {-mm(h)})'
                          f'(stroke (width 0.25) (type default)) (fill (type background))))(symbol "{ref}_1_1"')
            for i, (pad, net) in enumerate(part.nets.items()):
                key = f'{ref}.{pad}'
                name = part.pins[pad]
                side = -1 if i < count else 1
                dx, dy = side*(w+2), h-2-3*(i % count)
                symbol.append(f'(pin {kind(ref, name, net)} line (at {mm(dx)} {mm(dy)} {90+90*side})'
                              f'(length 2.54)(name "{name}" (effects (font (size 1.1 1.1))))'
                              f'(number "{pad}" (effects (font (size 1 1)))))')
                placed.append(f'(pin "{pad}" (uuid "{uid(key)}"))')
                px, py, sn = mm(x+dx), mm(y-dy), uid('net/'+key)
                if net == '-':
                    labels.append(f'(no_connect (at {px} {py})(uuid "{sn}"))')
                else:
                    align = 'right' if side < 0 else 'left'
                    labels.append(f'(global_label "{net}" (shape bidirectional)(at {px} {py} {90-90*side})'
                                  f'(effects (font (size 1.1 1.1))(justify {align}))(uuid "{sn}"))')
            lib.append(f'(symbol "W1D:{ref}" (pin_names (offset 1.016))(exclude_from_sim no)'
                       f'(in_bom yes)(on_board yes){"".join(symbol)}))')
            bom = 'no' if ref.startswith('TP') else 'yes'
            sheet.append(f'(symbol (lib_id "W1D:{ref}")(at {mm(x)} {mm(y)} 0)(unit 1)(in_bom {bom})'
                         f'(on_board yes)(uuid "{uid(ref)}"){"".join(placed)}'
                         f'(instances (project "W1D" (path "/{root}"(reference "{ref}")(unit 1)))))')
            sheet.extend(labels)
            y += h + 3
        assert y < 427, (heading, y)

    symbols = ''.join(lib)
    project = dict(
        board=dict(design_settings=dict(rules=dict(
            min_track_width=.15, min_clearance=.125, min_copper_edge_clearance=.4,
            min_hole_clearance=.2, min_via_diameter=.5, min_through_hole_diameter=.25))),
        net_settings=dict(classes=[dict(name='Default', clearance=.125, track_width=.15,
                                         via_diameter=.5, via_drill=.25)], meta=dict(version=3)),
        meta=dict(filename='W1D.kicad_pro', version=1))
    (OUT / 'W1D.kicad_pro').write_text(json.dumps(project, indent=2)+'\n')
    (OUT/'W1D.kicad_sym').write_text('(kicad_symbol_lib (version 20231120)(generator "kicad_symbol_editor")'
                                    +symbols.replace('symbol "W1D:', 'symbol "')+')')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7)(lib (name "W1D")(type "KiCad")'
                                     '(uri "${KIPRJMOD}/W1D.kicad_sym")(options "")(descr "")))')
    (OUT/'W1D.kicad_sch').write_text(f'(kicad_sch (version 20231120)(generator "eeschema")(uuid "{root}")'
                                     '(paper "A1")(title_block (title "W1 D2   |   Pin and net review")'
                                     f'(rev "D2  /  UNBUILT"))(lib_symbols {symbols}){"".join(sheet)}'
                                     '(sheet_instances (path "/" (page "1"))))')


def verify(parts):
    def cli(*args):
        run(['kicad-cli', 'sch', *args, 'W1D.kicad_sch'], cwd=OUT, check=True)

    cli('erc', '--exit-code-violations', '-o', 'erc.txt')
    cli('export', 'netlist', '--format', 'kicadxml', '-o', 'nets.xml')
    root = ElementTree.parse(OUT / 'nets.xml')
    actual = {node.get('ref')+'.'+node.get('pin'): net.get('name')
              for net in root.findall('./nets/net') for node in net.findall('node')
              if not net.get('name').startswith('unconnected-')}
    expected = {ref+'.'+pad: net for ref, p in parts.items() for pad, net in p.nets.items() if net != '-'}
    assert actual == expected, actual.items() ^ expected.items()
    print('KiCad netlist matches all', len(expected), 'connected terminals')
    cli('export', 'pdf', '-o', 'W1D-Schematic.pdf')
