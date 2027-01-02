"""Common units: V, mA, ohms, uF, mm, ns. Positive margin is spare."""

import math
import re
import sys
from collections import defaultdict


from board import placement, route_rows
from circuit import HERE, MODULE, PARTS, nets

pos = {ref: xy[1:3] for ref, xy in placement().items()}
length = defaultdict(float)
copper = defaultdict(float)
nominal = defaultdict(float)
vias = defaultdict(int)
for segment in route_rows():
    net = segment['net']
    if segment['kind'] == 'via':
        vias[net] += 1
        continue
    x, y, x2, y2, width = (float(segment[k]) for k in ('x1', 'y1', 'x2', 'y2', 'width'))
    run = math.hypot(x - x2, y - y2)
    length[net] += run
    # Bound by charging every branch with full current. 20% etch loss
    # (MANUFACTURING, covered copper), board.py stackup minus 20% thickness, 20 nOhm m hot.
    foil = 0.0152 if segment['kind'].startswith('In') else 0.035
    nominal[net] += 0.000018 * run / (foil * width)
    copper[net] += 0.000020 * run / (foil * 0.8 * width * 0.8)


def path(net):
    return copper[net] + 0.002 * vias[net]  # allow 2 milliohm/barrel


def pf(net):
    # 50 ohm FR4, 6 ps/mm -> 0.12 pF/mm. Allow 50% plus 0.5 pF/via.
    return 0.18 * length[net] + 0.5 * vias[net]


def dist(a, b):
    return math.dist(pos[a], pos[b])


def value(ref):
    return PARTS[ref].item.value


def r(i, corner=0):
    nominal, tolerance = value(f'R{i}').split()
    # 0402WGF, RC0402FR, RTT02: tolerance in BOM. Allow 200 ppm/K
    # and 0.2% drift. Programming codes checked separately at 25 C.
    tol = float(tolerance.rstrip('%')) / 100 + 25 * 0.0002 + 0.002
    return float(nominal[:-1]) * {'R': 1, 'k': 1000, 'M': 1e6}[nominal[-1]] * (1 + corner * tol)


SAMSUNG = 'CL10A106MA8NRNC'
# Samsung SEM CL10A106MA8NRN DC Bias characteristics, 25 C,
# 1 kHz 1 Vrms, retained fractions, typical. Nonuniform voltage steps.
BIAS = [(0, 1), (0.5, 0.9929), (1, 0.9635), (2, 0.8446), (3.15, 0.6804), (4, 0.5736), (5, 0.4715), (6.3, 0.3729)]


def cap(i, corner=0):
    number, _, dielectric, *tolerance = value(f'C{i}').split()
    c = float(number[:-2]) * {'pF': 1e-6, 'nF': 0.001, 'uF': 1}[number[-2:]]
    # J C0G: 5%, 30 ppm/K. K X5R/X7R: 10%, 15% (EIA-198).
    # Screening allowances where vendor curves have no lower bound:
    # 5 decades after reflow at 2%/decade; retain 45% under bias for
    # high density parts, 80% for 100/220 nF. Verify actual lots.
    if dielectric == 'C0G':
        tol = float(tolerance[0][:-1]) / 100 if tolerance else 0.05
        return c * (1 + corner * (tol + 30e-6 * 25))
    bias = 0.45 if c >= 1 else 0.8
    if PARTS[f'C{i}'].item.mpn == SAMSUNG:
        # 5.5V worst 43%, 4.77V 49%, 3.3V 66%. Allow 10%
        # relative loss beyond the typical DC-bias curves below.
        bias = 0.90 * (0.42 if i == 1 else 0.65 if 'V3' in caps[i] else 0.48)
    # Samsung CL10A106M, M = +/-20% (CL series ordering code).
    tol = 0.20 if PARTS[f'C{i}'].item.mpn.startswith('CL10A106M') else 0.10
    return c * {-1: (1 - tol) * 0.85 * 0.90 * bias, 0: 1, 1: (1 + tol) * 1.15}[corner]


caps = {int(ref[1:]): set(p.nets.values()) for ref, p in PARTS.items() if ref.startswith('C')}


def bulk(net, corner=-1):
    # UBX-19033353 T2 lists 4.7 uF on both VCC and VCCH.
    # Count once for minimum, twice at startup if separate.
    internal = {-1: 4.7 * 0.30, 0: 4.7, 1: 2 * 4.7 * 1.265} if net == 'V3' else {}
    return internal.get(corner, 0) + sum(cap(i, corner) for i, nets in caps.items() if nets == {net, 'GND'})


HIGHLIGHTS = ('COM oscillator', 'SCS pulse', 'available gap', 'full frames', 'pack all on full',
              'battery V3 load step', 'battery step vs early POF', 'late POF to MCU', 'CV high', 'fast charge',
              '5.5V charging all', '5.5V charging driven', '5.5V cutoff all', 'driven keys', 'pack surge at BAT', 'usable nominal', 'min usable runtime',
              'TX range', 'RX qualified', 'steady gauge', 'SDA 400',
              'battery headroom model', 'trip incl drift', 'DISP 10-90%', 'U3 reverse', 'V3 if U15', 'IR_RX excess',
              'BAT surge sensitivity', 'LCD SI vs', 'LCD CLK vs', 'LCD SCS vs', 'LCD DISP vs', 'LCD COM vs',
              'R16 powered over', 'B visible proxy 85%', 'VINDPM near CV')


class Report:
    def __init__(self):
        self.failed = []
        self.count = 0
        self.needs = []
        self.summary = '--summary' in sys.argv
        self.rows = []
        print('GPIO | 4413_417: linear below 0.4V at 5/0.5mA high/standard drive, 1uA leakage allowance')
        print('W1 | 0..45 C | FAIL negative margin, HW needs hardware, info sensitivity')
        if self.summary:
            print('Selected margins. All checks and current budgets: python3 hardware/analysis.py')
        print(
            'ID     check                                    result       limit       margin unit   source / assumptions'
        )

    def row(self, req, name, result, relation, limit, unit, src, diagnostic=None):
        margin = (result - limit) * (1 if relation == '>=' else -1)
        if abs(margin) < 1e-10:
            margin = 0
        if diagnostic is None:
            self.count += 1
        bad = margin < 0 or not math.isfinite(margin)
        if bad and diagnostic is None:
            self.failed.append(name)
        status = diagnostic or ('FAIL' if bad else 'ok')
        line = (f'{req:6} {name:35} {result:10.5g} {relation}{limit:9.5g} {margin:+11.4g} {unit:6} '
                f'{status:>4} {src.rstrip()}')
        if not self.summary:
            print(line)
        self.rows.append((req, name, relation, unit, status, margin / (abs(limit) or 1), line))

    def need(self, req, name, src):
        self.needs.append(name)
        self.row(req, name, 0, '>=', 1, 'proof', src, 'HW')

    def detail(self, line):
        if not self.summary:
            print(line)

    def finish(self):
        if self.summary:
            # Worst fractional headroom per board requirement and unit,
            # plus design points and every negative or missing bound.
            worst = {}
            for req, name, op, unit, status, ratio, line in self.rows:
                if status == 'ok' and unit != 'proof' and not req.startswith('P'):
                    key = (req, unit)
                    worst[key] = min(worst.get(key, (math.inf, '')), (ratio, line))
            selected = {line for _, line in worst.values()}
            for req, name, op, unit, status, ratio, line in self.rows:
                if status in ('FAIL', 'HW') or line in selected or name.startswith(HIGHLIGHTS):
                    print(line)
        print(f'{len(self.needs)} needs-hardware (HW), excluded from calculated margins')
        print(f'{len(self.failed)} failed of {self.count} checks')
        return int(bool(self.failed))

    def info(self, req, name, result, relation, limit, unit, src):
        self.row(req, name, result, relation, limit, unit, src, 'info')

    def lo(self, req, name, result, limit, unit, src):
        self.row(req, name, result, '>=', limit, unit, src)

    def hi(self, req, name, result, limit, unit, src):
        self.row(req, name, result, '<=', limit, unit, src)

    def bounds(self, req, name, low, high, minimum, maximum, unit, src):
        self.lo(req, name + ' min', low, minimum, unit, src)
        self.hi(req, name + ' max', high, maximum, unit, src)

    def proof(self, req, name, supported, src):
        self.lo(req, name, int(supported), 1, 'proof', src)


# References shared by multiple budgets. Numbers in checks use these tables
# unless marked as firmware choices, design targets or stated allowances.
PACK = 'PKCELL QA.S.0228 Forms 1-2'
AH, MIN_AH, FULL = 105, 95, 4.2  # mAh, mAh, V. 1C = 105 mA.
BQ = 'SLUSF65B pp5-8, T6-1'
LDO = 'DS9080-07 pp4-6'
SWITCH = 'SLVSEZ8A §§6.5-6.6'
LCD = 'LD-26X06A pp10-15'
MCU = 'UBX-19033353 T1,6,7,10'
GPIO = '4413_417 GPIO electrical'
GAUGE = '19-6171 p2'
TMP = 'SBOS904A pp4-5, T7-1/2'
BUF, GATE = 'SCES381O pp4-6', 'DS32199 pp3-4'
DETECT = 'SLVSES2J pp8-9'
TRIP_MIN, TRIP_MAX = 2.64*0.98, 2.64*1.02
RELEASE = TRIP_MAX*1.015
HOLD = {'DISP': 67, 'COM': 68, 'SCS': 69, 'SI': 70, 'SCLK': 71}
COMP = 'SLVSE13J §§5.1-5.8'
FET = 'DS31783 p2'
ACC, BAR, MAG = 'DocID029682 T5', 'DocID030890 T4', 'DocID030621 T5,11'
ALS, MIC, RX = 'Vishay 84968 pp2-3', 'DS-000357 T1-7', 'Vishay 82748 pp1-2'
WHITE = 'CUW Y3SH.B2 pp3-5,8-10'
IR, RGB = 'Vishay 84209 pp1-4', 'DSAO6897 pp1-2'
CAT = 'CAT4002A/D T1-5'
PIEZO = 'VPPT-BUZJ083-D p2'
USB = 'USB Type-C R2 §4, USB2 §7.2'
# USB2 §7.2.1 4.75 V source, allow 0.5 ohm cable at default current.
SOURCE_MIN, CABLE = 4.75, 0.5
VBUS_MIN, VBUS_MAX = SOURCE_MIN - CABLE * 0.5, 5.5
# 4413_417 GPIO: triode model below the 0.4 V test point. 0.1 uA x10 leakage.
R_HIGH, R_STD = 0.4 / 0.005, 0.4 / 0.0005
V3 = int(re.fullmatch(r'RT9080-(\d+)', value('U3'))[1]) / 10
# DS9080-07 DC, line, load at 25 C. Add 0.5% for temperature and low Vin.
ERROR = 0.02 + 0.0035 + 0.01 + 0.005
LOW, HIGH = V3 * (1 - ERROR), V3 * (1 + ERROR)
SYS_MAX = 4.5 * 1.02  # BQ §5.5
CUTOFF = int(re.search(r'CUTOFF_MV: u16 = ([\d_]+)', (HERE.parent / 'firmware/bsp/src/battery.rs').read_text())[1]) / 1000
IR_DUTY = 0.25  # kernel carrier limit
SPARE = 1.25  # B7
# UBX-19033353 Table 2, standard drive only at <10 kHz.
SLOW = {f'P0.{n:02}' for n in [2, 3, 9, 10, 28, 29, 30, 31]} | {
    f'P1.{n:02}' for n in [1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15]
}
PINS = {pin['net']: pin['pin'] for pin in MODULE if pin['net'] != '-'}


def drive(net):
    return 0.5 if PINS[net] in SLOW else 5


def inventory(out):
    # Never silently carry an IC's limits over to an unlike replacement.
    devices = dict(
        Y1='32.768 kHz 9 pF', U1='BMD-340', U2='BQ25185', U3='RT9080-30', U4='TMP390A2', U5='MAX17048',
        U6='SN74LVC2G17', U7='TLV7031', U8='LIS2DW12', U9='LPS22HH', U10='LIS2MDL', U11='VEML3328',
        U12='VSOP38338', MK1='T3902', BZ1='PKMCS0909E4000', D8='TEMD5110X01', D9='CUW Y3SH.B2',
        D10='CUW Y3SH.B2', D11='VSMY14940', D12='APHF1608',
    )
    for prefix, group, part in [
        ('D', (1, 2, 3), 'TPD1E05U06'),
        ('D', (4, 5, 6, 7, 13, 14), 'BAT54X'),
        ('Q', range(2, 9), 'DMG1012T'),
    ]:
        devices.update({prefix + str(i): part for i in group})
    devices.update(U14='SN74LVC2G17', U15='LM66100', U18='TLV809EA26')
    devices.update({f'U{i}': '74LVC1G08' for i in (16, 17, 19, 20, 21)})
    devices['U13'] = 'CAT4002A'
    changed = [ref for ref, expected in devices.items() if ref not in PARTS or value(ref) != expected]
    missing = sorted(set(nets()) - set(length))
    out.proof('B7', 'routed net coverage', not missing, 'routes.csv ' + ','.join(missing))
    out.proof(
        'B7',
        'finite placements and traces',
        all(math.isfinite(v) for xy in pos.values() for v in xy)
        and all(math.isfinite(v) and v > 0 for v in copper.values()),
        'placement.csv / routes.csv',
    )
    model = {
        'R3': 'ILIM', 'R4': 'ISET', 'R9': 'SETA', 'R10': 'SETB', 'R11': 'TEMP_OK', 'R14': 'EN', 'R21': 'SCS_AC',
        'R22': 'LCD_DISP', 'R25': 'VOSC', 'R26': 'OSC_P', 'R27': 'OSC_P', 'R28': 'LCD_COM', 'R29': 'OSC_N',
        'R30': 'SDA', 'R31': 'SCL', 'R32': 'SDA', 'R33': 'SCL', 'U14': 'MIC_CK', 'R35': 'MIC_D', 'MK1': 'MIC_EN',
        'R54': 'SCS_R', 'R65': 'TEMP_OK', **{f'R{i}': net for net, i in HOLD.items()}, 'R43': 'IR_GATE', 'C32': 'IR_GATE', 'R56': 'CHG_OK', 'R58': 'CHG_OK', 'R47': 'WHITE_SET', 'R60': 'WHITE_BAT', 'R57': 'EN_SW', 'R59': 'C3_R', 'R40': 'IR_VS',
        'R41': 'IR_RX', 'R49': 'IRLED_A', 'C16': 'SCS_AC', 'C18': 'VOSC', 'C19': 'OSC_N',
        'C26': 'BZ_A', 'C27': 'IR_VS',
    }
    if 'COM_SENSE' in nets():
        model['R53'] = 'COM_SENSE'
    wrong = [ref for ref, net in model.items() if ref not in PARTS or net not in PARTS[ref].nets.values()]
    out.proof('B7', 'modeled signal paths', not wrong, 'circuit.py ' + ','.join(wrong))
    out.proof('B7', 'device limits applicable', not changed, 'circuit.py ' + ','.join(changed))
    out.proof('B7', 'placed parts covered',
        set(PARTS) == set(pos) and all(ref in devices or ref.startswith(('C', 'R', 'SW', 'J', 'Y')) for ref in pos),
        'placement.csv / circuit.py')
