"""Draw the circuit as a KiCad schematic so that ERC and board parity can judge it."""
from board import q, uid
from circuit import HERE, ITEMS, PADS, PARTS
from sexp import dump, text

COLUMNS = [('U1', 'Radio module'), ('J1', 'USB-C and charger'), ('R8', 'Charge temperature window'),
           ('U3', '3 V supply, recovery and gauge'), ('C10', 'Reset, clock and SWD'), ('J3', 'Display and COM clock'),
           ('R30', 'Sensors'), ('MK1', 'Microphone and sounder'), ('R40', 'Infrared receiver'),
           ('C32', 'Light and infrared transmitters')]
ROLES = {
    'power_out': {'ldo': 'VOUT', 'charger': 'SYS', 'ideal_diode': 'VOUT'},
    'output': {'buffer': '1Y 2Y', 'and_gate': 'Y', 'supervisor': 'RESET', 'comparator': 'OUT',
               'accel': 'INT1', 'mic': 'DATA', 'ir_rx': 'OUT'},
    'open_collector': {'charger': 'STAT1 STAT2', 'thermostat': 'OUTA OUTB'},
    'power_in': {'module': 'VCC VCCH GND', 'charger': 'IN GND EP', 'ldo': 'VIN GND', 'ideal_diode': 'VIN GND', 'thermostat': 'VDD GND',
                 'gauge': 'VDD GND EP CTG', 'supervisor': 'VDD GND', 'buffer': 'VCC GND', 'and_gate': 'VCC GND', 'comparator': 'VCC VEE',
                 'accel': 'VDD VDD_IO GND', 'baro': 'VDD VDD_IO GND', 'compass': 'VDD VDD_IO GND', 'light': 'VDD GND', 'mic': 'VDD GND',
                 'ir_rx': 'VS GND', 'lcd': 'VDD VDDA VSS VSSA'},
    'input': {'charger': '/CE', 'ldo': 'EN', 'ideal_diode': 'CE', 'buffer': '1A 2A', 'and_gate': 'A B', 'comparator': 'IN+ IN-',
              'accel': 'CS SA0 SCL', 'baro': 'CS SA0 SCL', 'compass': 'CS SCL', 'light': 'SCL', 'gauge': 'SCL QSTRT CELL',
              'mic': 'CLK SELECT', 'lcd': 'SCLK SI SCS EXTCOMIN DISP EXTMODE', 'nfet': 'G', 'module': 'SWCLK'},
    'bidirectional': {'accel': 'SDA', 'baro': 'SDA', 'compass': 'SDA', 'light': 'SDA', 'gauge': 'SDA', 'module': 'SWDIO'},
}
FLAGS = ['GND', 'VBUS', 'BAT', 'VT', 'VOSC', 'IR_VS']
SWITCHED = {'IR_EN', 'MIC_EN'}  # processor pins that supply a part
STEP = 1.27


def kind(item, name, net):
    if net == '-':
        return 'no_connect'
    for role, items in ROLES.items():
        if name in items.get(item, '').split():
            return role
    if item == 'module' and name[0] == 'P':
        return 'power_out' if net in SWITCHED else 'bidirectional'
    return 'passive'


def mm(ticks):
    return f'{ticks*STEP:.4f}'.rstrip('0').rstrip('.')


def font(size, *extra):
    return ['effects', ['font', ['size', str(size), str(size)]], *extra]


class Sheet:
    def __init__(self):
        self.root = text(uid('sheet'))
        self.library, self.body = {}, []

    def note(self, words, x, y, size):
        self.body.append(['text', q(words), ['exclude_from_sim', 'no'], ['at', mm(x), mm(y), '0'], font(size), ['uuid', uid('note'+words)]])

    def symbol(self, name, pins, width, power=False):
        """Pins are (number, name, type). Numbers sharing a name still get their own pin."""
        count = (len(pins)+1)//2
        half = count+1
        graphic = ['rectangle', ['start', mm(-width), mm(half)], ['end', mm(width), mm(-half)],
                   ['stroke', ['width', '0.2'], ['type', 'default']], ['fill', ['type', 'background']]]
        unit = ['symbol', q(name+'_1_1')]
        spots = []
        for i, (number, label, role) in enumerate(pins):
            side = -1 if i < count else 1
            x, y = side*(width+2), half-2-2*(i % count)
            unit.append(['pin', role, 'line', ['at', mm(x), mm(y), '0' if side < 0 else '180'], ['length', mm(2)],
                         ['name', q(label), font(1)], ['number', q(number), font(1)]])
            spots.append((x, y, side))
        self.library[name] = ['symbol', q('W1:'+name), ['pin_names', ['offset', '0.6']], ['exclude_from_sim', 'no'],
                              ['in_bom', 'yes'], ['on_board', 'yes'], *([['power']] if power else []),
                              *[['property', q(k), q(v), ['at', '0', '0', '0'], font(1.27, *([['hide', 'yes']] if k != 'Reference' else []))]
                                for k, v in [('Reference', '#' if power else 'U'), ('Value', name), ('Footprint', ''), ('Datasheet', '')]],
                              ['symbol', q(name+'_0_1'), graphic], unit]
        return half, spots

    def add(self, ref, value, name, pins, nets, x, top, width, fields, placed=True):
        half, spots = self.symbol(name, pins, width, power=ref[0] == '#')
        y = top+half+3
        props = [('Reference', ref, -half-2.2), ('Value', value, -half-.9)]
        rows = [['property', q(k), q(v), ['at', mm(x), mm(y+dy), '0'], font(1.1)] for k, v, dy in props]
        rows += [['property', q(k), q(v), ['at', mm(x), mm(y), '0'], font(1, ['hide', 'yes'])] for k, v in fields]
        flag = 'yes' if placed else 'no'
        self.body.append(['symbol', ['lib_id', q('W1:'+name)], ['at', mm(x), mm(y), '0'], ['unit', '1'],
                          ['exclude_from_sim', 'no'], ['in_bom', flag], ['on_board', 'no' if ref[0] == '#' else 'yes'], ['dnp', 'no'],
                          ['uuid', uid('symbol/'+ref)], *rows,
                          *[['pin', q(number), ['uuid', uid(f'pin/{ref}/{number}')]] for number, _, _ in pins],
                          ['instances', ['project', q('W1'), ['path', q('/'+self.root), ['reference', q(ref)], ['unit', '1']]]]])
        for (number, _, _), net, (dx, dy, side) in zip(pins, nets, spots):
            at = [mm(x+dx), mm(y-dy)]
            key = uid(f'label/{ref}/{number}')
            if net == '-':
                self.body.append(['no_connect', ['at', *at], ['uuid', key]])
            else:
                self.body.append(['global_label', q(net), ['shape', 'passive'], ['at', *at, '180' if side < 0 else '0'],
                                  font(1, ['justify', 'right' if side < 0 else 'left']), ['uuid', key]])
        return y+half+1


def draw():
    sheet = Sheet()
    refs = list(PARTS)
    names = {id(item): name for name, item in ITEMS.items()}
    starts = [refs.index(ref) for ref, _ in COLUMNS]+[len(refs)]
    assert starts == sorted(starts) and starts[0] == 0
    sheet.note('W1 watch. Matching labels connect. Crosses are deliberate opens.', 110, 12, 3)
    x = 30
    for (_, heading), a, b in zip(COLUMNS, starts, starts[1:]):
        sheet.note(heading, x, 24, 1.8)
        y = 27
        for ref in refs[a:b]:
            part = PARTS[ref]
            item = names[id(part.item)]
            pins = [(pad, name, kind(item, name, part.nets[pad])) for pad, name in part.pins.items()]
            opens = ''.join('x' if part.nets[pad] == '-' else '' for pad in part.pins)
            size = (len(pins)+1)//2*2+5
            if y+size > 440:
                x, y = x+48, 27
            width = 12 if item == 'module' else 8 if len(pins) > 2 else 4
            fields = [('Footprint', 'W1:'+part.item.footprint), ('Datasheet', ''), ('Manufacturer', part.item.maker),
                      ('MPN', part.item.mpn), ('LCSC', part.item.lcsc)]
            y = sheet.add(ref, part.item.value, f'{item}{opens and "_"+ref}', pins, part.nets.values(), x, y, width, fields)
        x += 48
    y = 27
    sheet.note('Bare pads and supply flags', x, 24, 1.8)
    for name, net in PADS.items():
        y = sheet.add('TP_'+name, net, 'Pad', [('1', 'PAD', 'passive')], [net], x, y, 4, [('Footprint', 'W1:Pad'), ('Datasheet', '')], placed=False)
    for net in FLAGS:
        y = sheet.add('#FLG_'+net, net, 'Flag', [('1', 'pwr', 'power_out')], [net], x, y, 4, [('Footprint', ''), ('Datasheet', '')], placed=False)
    assert x < 640, x
    return ['kicad_sch', ['version', '20250114'], ['generator', q('w1')], ['generator_version', q('9.0')], ['uuid', q(sheet.root)],
            ['paper', q('A1')], ['title_block', ['title', q('W1')]], ['lib_symbols', *sheet.library.values()], *sheet.body,
            ['sheet_instances', ['path', q('/'), ['page', q('1')]]]], sheet


def write(out=HERE):
    tree, sheet = draw()
    (out/'W1.kicad_sch').write_text(dump(tree)+'\n')
    library = []
    for symbol in sheet.library.values():
        symbol = list(symbol)
        symbol[1] = symbol[1].replace('W1:', '')
        library.append(symbol)
    (out/'W1.kicad_sym').write_text(dump(['kicad_symbol_lib', ['version', '20241209'], ['generator', q('w1')], *library])+'\n')
    (out/'sym-lib-table').write_text('(sym_lib_table (version 7)\n  (lib (name "W1")(type "KiCad")(uri "${KIPRJMOD}/W1.kicad_sym")(options "")(descr "W1 symbols")))\n')


if __name__ == '__main__':
    write()
