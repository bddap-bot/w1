"""Report candidate parts and actual footprint coverage. No ordering or centroid files."""
from collections import Counter, defaultdict
import csv
from dataclasses import asdict
import json
import re

from design import OUT, design
from markings import TARGETS
from schematic import uid

CONTACTS = {f'TP{i}' for i in range(1, 15)}
FIDUCIALS = {f'FID{s}{i}' for s, points in TARGETS.items() for i in range(1, len(points)+1)}
BOARD_ONLY = FIDUCIALS | {'H1'}


def read_board(text):
    """Read only the generator's KiCad dialect, before any editor reformatting."""
    stack = [[]]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^()\s"]+', text):
        if token == '(':
            stack.append([])
        elif token == ')':
            expr = stack.pop()
            stack[-1].append(expr)
        else:
            stack[-1].append(json.loads(token) if token.startswith('"') else token)
    assert len(stack) == len(stack[0]) == 1 and stack[0][0][0] == 'kicad_pcb'
    return stack[0][0]


def footprints(board):
    return [node for node in board if node[0] == 'footprint']


def fields(expr, key):
    return [item[1:] for item in expr if isinstance(item, list) and item[0] == key]


def validate(parts, layout, footprints):
    assert parts == {k: asdict(v) for k, v in design()[1].items()}, 'Stale design.json'
    placed = set(layout['placed'])
    assert Counter(layout['placed'] + layout['missing']) == Counter(parts.keys()), 'Layout partition'
    assert CONTACTS <= placed
    assert layout['land_nets'] == {ref: parts[ref]['nets'] for ref in placed}, 'Stale layout.json'
    actual = {}
    for footprint in footprints:
        name = footprint[1]
        (ref,) = [p[1] for p in fields(footprint, 'property') if p[0] == 'Reference']
        assert ref not in actual, ref
        ((layer,),) = fields(footprint, 'layer')
        side = {'F.Cu':'front', 'B.Cu':'rear'}[layer]
        actual[ref] = (name, side)
        attrs, = fields(footprint, 'attr')
        excluded = ref in CONTACTS | BOARD_ONLY
        assert ('exclude_from_bom' in attrs) == excluded, ref
        assert ('exclude_from_pos_files' in attrs) == excluded, ref
        if ref in BOARD_ONLY:
            assert 'board_only' in attrs
            assert name == ('W1D:MicBore' if ref == 'H1' else 'W1D:Fiducial')
            continue
        assert ref in placed and name.startswith('W1D:'), ref
        assert (name == 'W1D:Contact') == (ref in CONTACTS)
        value, = [p[1] for p in fields(footprint, 'property') if p[0] == 'Value']
        assert value == parts[ref]['value'] and fields(footprint, 'path') == [['/'+uid(ref)]], ref
        nets = {}
        if ref == 'PV1':
            assert side == 'front' and name == 'W1D:KXOB25_05X3F'
            assert len(fields(footprint, 'pad')) == 2
        for pad in fields(footprint, 'pad'):
            pin = pad[0]
            if ref == 'PV1':
                # KiCad Y increases toward six. Leave both ends off the normal stencil.
                assert fields(pad, 'layers') == [['F.Cu', 'F.Mask']]
                assert fields(pad, 'at') == [['0', {'POS':'-10.8', 'NEG':'10.8'}[pin]]]
                assert fields(pad, 'size') == [['7.4','2.6']]
            links = fields(pad, 'net')
            if not pin:
                assert not links, ref
                continue
            assert pin not in nets, (ref, pin)
            ((net,),) = links or [['-']]
            nets[pin] = net
        assert nets == parts[ref]['nets'], (ref, nets)
    assert actual.keys() == placed | BOARD_ONLY, 'Footprint coverage'
    return actual


def requirements(ref, value):
    """Return grouping key. Defaults are design targets, never supplier claims."""
    if ref.startswith('R'):
        precision = '0.1%' if ref in ('R14', 'R15', 'R23', 'R24') else '1%'
        assert '%' not in value or value.endswith(' '+precision), ref
        if ref in ('R38','R39'):
            precision += ' / at least 100 mW before derating'
        return 'resistor', value.split()[0], precision+' / check working voltage, dissipation and pulse limits'
    if ref.startswith('C'):
        if ref in ('C5', 'C6'):
            return 'tuning TBD', value, 'C0G matched pair / select after measuring mounted NFC coil'
        if ref in ('C26', 'C40'):
            spec = 'C0G / 16 V or higher / 5% target / confirm timing'
        elif ref in ('C3', 'C4', 'C7', 'C12', 'C18', 'C37'):
            spec = 'C0G / 10 V or higher / 5% target / check available package'
        elif ref in ('C20','C21'):
            spec = 'X5R or X7R / 6.3 V minimum / verify combined bias and temperature curves'
        elif ref in ('C11', 'C43', 'C13'):
            spec = 'X7R / 16 V / 10% target / check effective capacitance'
        else:
            spec = 'X7R / 10 V or higher / 10% target / check DC bias, age and temperature'
        return 'capacitor', value.split()[0], spec
    if ref in ('L2', 'L3'):
        return 'inductor', value, 'check saturation, RMS current, DCR and height'
    if ref == 'Y1':
        return 'crystal TBD', value, 'verify load, ESR, tolerance and startup'
    if 'TBD' in value:
        kind = {'TVS1':'VBUS clamp', 'TVS2':'CC clamp', 'TVS3':'CC clamp',
                'J3':'keyed three-wire board socket', 'Q2':'sense switch'}.get(ref, value)
        return 'selection TBD', value, kind+' / select device and verify pin mapping'
    return 'design ID', value, 'confirm exact ordering code, package, polarity and lifecycle'


NOTES = {
    'C3 C4': '13 pF trial only. Check crystal load and parasitics.',
    'C7': 'DISP edges within 50 ns at J1.',
    'C8 C9': 'Separate LCD supply bypasses. Check derating at 3 V.',
    'C11': 'Total exposed VBUS capacitance 1–10 µF.',
    'C12': 'Verify eFuse slew with downstream load.',
    'C13': 'Above 22.8 µF effective at 5V_IN. Check RC with R17 tolerance.',
    'C18': 'Confirm reset delay across temperature and leakage.',
    'C19': 'Check 5 µF effective input minimum at reference conditions.',
    'C20 C21': 'Combined converter output target 33 µF effective.',
    'C26 C40': 'Check ramp and sensor inrush on both gates.',
    'C37': 'C3216C0G1H104J160AA candidate. Verify height, solder and vibration.',
    'C43': 'Low ESR, above 1 µF effective on VSAFE before R17.',
    'L2': 'Solar boost. At least 135 mA peak.',
    'L3': 'Buck boost. Verify startup and fault peak.',
    'R6 R7': 'Check idle consumption and reset logic levels.',
    'R14 R15': 'Review OVLO thresholds and startup transient.',
    'R17': 'Check startup pulse energy and sustained fault.',
    'R18': 'Set charging current only after pack qualification.',
    'R19': 'Match actual thermistor and check temperature cutoffs.',
    'SW1 SW2 SW3 SW4': 'Verify both paired contacts, button travel, solder strength and debounce.',
    'Q3 Q4': 'Check gate drive, standby leakage and stencil registration.',
    'Q5 Q6': 'Validate sensor bus isolation, logic levels and rise time.',
    'U12': 'Verify 0x10, optical centre, crosstalk and local supply droop.',
    'U16': 'Check shielding, exposed paddle and bypass against receiver drawing.',
    'D1 D2 D3': 'Verify cathode, optical axis, stencil and clearance to case window.',
    'R38 R39': 'Check LED current and optical output across rail limits.',
    'J1': 'Verify latch access, contact order and reduced paste.',
    'J3': 'Pack and mating lead separate. Verify polarity and NTC.',
    'L1': 'Check mounted impedance beside strap and pouch.',
    'PV1': 'Positive at twelve. No stencil. Confirm separate local attachment and joint inspection.',
    'M1': 'Confirm inlet, annular pad, H1 alignment and stencil.',
    'BZ1': 'Check side outlet, piezo load and available drive.',
    'U1': 'Verify land pattern, RF clearance and oscillator.',
    'U4': 'Qualify both input profiles with protected cell.',
}


def natural(ref):
    match = re.fullmatch(r'([A-Z]+)(\d+)', ref)
    return match[1], int(match[2])


def report(folder):
    circuit = json.loads((folder/'design.json').read_text())
    parts = circuit['parts']
    layout = json.loads((folder/'layout.json').read_text())
    board = read_board((folder/'W1D.kicad_pcb').read_text())
    actual = validate(parts, layout, footprints(board))
    for ref, spot in circuit['cad_reservations'].items():
        if ref in actual:
            assert actual[ref][1] == spot['side'], ref
    refs = parts.keys() - CONTACTS
    notes = {ref: note for keys, note in NOTES.items() for ref in keys.split()}
    assert notes.keys() <= refs
    groups = defaultdict(list)
    for ref in sorted(refs, key=natural):
        spec = requirements(ref, parts[ref]['value'])
        package, _ = actual.get(ref, ('TBD', ''))
        groups[(*spec, package)].append(ref)

    bom, audit = [], []
    for i, ((kind, label, target, package), members) in enumerate(groups.items(), 1):
        group = f'G{i:03d}'
        bom.append([group, len(members), ' '.join(members), kind, label, package, target])
        for ref in members:
            _, side = actual.get(ref, ('', ''))
            part = parts[ref]
            state = 'draft footprint' if side else 'missing'
            note = notes.get(ref, '')
            if not side and any(not pin.isdecimal() and pin != 'EP' for pin in part['nets']):
                note = ('Map named terminals to physical pads. '+note).rstrip()
            audit.append([ref, part['value'], group, state, side, package, part['cad'],
                          ' '.join(sorted(set(part['nets'].values())-{'-'})), note])
    assert Counter(r for row in bom for r in row[2].split()) == Counter(refs)
    assert Counter(row[0] for row in audit) == Counter(refs)
    assert sum(row[1] for row in bom) == len(refs)
    assert {row[0] for row in audit if row[3] == 'missing'} == set(layout['missing'])

    def write(filename, header, rows):
        with (folder/filename).open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream, lineterminator='\n')
            writer.writerow(header)
            writer.writerows(rows)

    write('BOM-review.csv', ['Group', 'Qty', 'References', 'Type', 'Value or design ID',
                             'Draft footprint', 'Proposed criteria only'], bom)
    write('placement-audit.csv', ['Reference', 'Design entry', 'Group', 'Status', 'Side',
                                  'Draft footprint', 'CAD reservation', 'Nets', 'Specific checks'],
          sorted(audit, key=lambda row: natural(row[0])))
    print(f'{len(bom)} review groups / {len(refs)} component positions / '
          f'{len(refs & actual.keys())} draft footprints / {len(layout["missing"])} missing. '
          'No procurement or placement approval.')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    report(OUT)
