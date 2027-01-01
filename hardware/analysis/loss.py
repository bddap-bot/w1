"""ESD entry points, partial power, absolute and reverse limits."""

import math

from board import pad_positions
from circuit import PARTS
from . import BQ, BUF, CAT, COMP, GAUGE, HIGH, LCD, LDO, MCU, MIC, RX, TMP, V3, VBUS_MAX, bulk, cap, pf, r
from .display import CLEAR, SENSE
from .interfaces import BAT54
from .power import BAT_PEAK, CV_MAX, SWITCH_MIC, SYS_PEAK, led, ma

TVS = 'SLVSBO7O §§5.3-4,7.4'
RB = 'RB521S30 T5,7'


def esd(out):
    pads = {(ref, pad): (x, y) for ref, pad, x, y, _ in pad_positions()}
    for ref in ('D1', 'D2', 'D3'):
        net = PARTS[ref].nets['1']
        gap = min(
            math.dist(pads[ref, '1'], pads['J1', pin]) for pin, signal in PARTS['J1'].nets.items() if signal == net
        )
        name = ref + ' ' + net
        out.lo('W4', name + ' air', 15, 8, 'kV', TVS)
        out.lo('W4', name + ' contact', 12, 4, 'kV', TVS)
        out.hi('W4', name + ' pad separation', gap, 2, 'mm', TVS + ' as close as possible, 2mm screen')
        if net.startswith('CC'):
            out.hi('W4', name + ' Rd transient voltage', 14 * 1.5, 50, 'V', TVS + ' 5A TLP x1.5, WG 0402')
    out.proof(
        'W4',
        'shell and returns grounded',
        all(PARTS['J1'].nets[p] == 'GND' for p in ('SH', 'A12', 'B12')),
        'circuit.py',
    )
    for ref in ('SW1', 'SW2', 'SW3', 'SW4', 'J2'):
        signal = PARTS[ref].nets['1']
        clamped = any(signal in PARTS[d].nets.values() for d in ('D1', 'D2', 'D3'))
        out.proof('W4', ref + ' ' + signal + ' if reachable', clamped, 'requires sealed spark barrier')
    # IEC 61000-4-2 150pF generator. Bulk charge sharing and initial
    # clamp voltage are separate regimes. Never use Q/C alone for ns.
    dv = 150e-6 * 8000 / bulk('VBUS')
    out.hi('W4', 'VBUS after redistribution', VBUS_MAX + dv, 25, 'V', BQ + ' C1 Q/C')
    out.lo('W4', 'VBUS unplugged negative', -dv, -0.3, 'V', BQ + ' C1 Q/C without diode')
    out.bounds('W4', 'U2 initial TLP screen', -7 * 1.5, 14 * 1.5, -0.3, 25, 'V', TVS + ' 5A x1.5, verify IEC')
    out.hi(
        'W4',
        'VT filtered 100ns',
        VBUS_MAX + 21 * (1 - math.exp(-0.1 / (r(8, -1) * cap(5, -1)))),
        6,
        'V',
        TMP + ' rectangular 21 V pulse',
    )
    out.proof('W4', 'IEC installed residual', False, 'TLP does not bound IEC peaks/trace inductance')


def collapse(out, current):
    # When sources disconnect: no SWD or external expansion drive.
    # Reverse D4 current cannot exceed residual SYS load absent
    # a hard short. Check the optional internal SYS pull-down separately.
    sys = HIGH - 0.3
    idle = ma(sys, 14) + 0.1  # EN grounded + 100 uA residual allowance
    # Evaluate at onset of reverse overstress, not at 4.59 V.
    # Red conducts below 2 V. White can conduct at 2.8 V too.
    typ = idle + ma(sys - 1.8, 50) + sum(ma(sys - 2.65, i) for i in (51, 52))
    worst = idle + sum(i for n, i in led(sys).items() if n != 49)
    typ += 0.75  # driver enabled, assume both white channels dark
    worst += 0.75
    guard = bulk('V3') * (2.8 - 2.7) * 1000 / current
    out.lo('E4', 'POF 2.8 to panel min', guard, 10, 'us', MCU + ' allow 10us IRQ, no threshold error')
    out.info(
        'E4',
        'POF earliest reverse vs IRQ',
        bulk('SYS') * 0.3 * 1000 / worst,
        '>=',
        10,
        'us',
        LDO + ' SYS already near V3',
    )
    # Even with mismatched parallel diodes, at twice the single
    # test current the pair cannot need more voltage if both meet
    # the same Vf ceiling. Each must survive all the current.
    count = sum(p.item.value == 'RB521S30' and p.nets == PARTS['D4'].nets for p in PARTS.values())
    curve = [(0.1, 0.13, 0.19), (1, 0.19, 0.25), (10, 0.255, 0.30), (100, 0.355, 0.41), (200, 0.42, 0.50)]
    for mode, load in [
        ('off', idle),
        ('RGB typ', typ),
        ('LED tails', worst),
        ('SYS pulldown', worst + sys / 20 * 1000),
    ]:
        out.hi('E4', 'D4 ' + mode, load, 200, 'mA', RB + ' ' + BQ)
        load /= count
        out.hi('E4', 'D4/14 per branch ' + mode, load, 10, 'mA', RB + ' at 300mV, 25C')
        previous = curve[0]
        vf = vmax = math.inf
        for point in curve[1:]:
            x, y, _ = previous
            if load <= point[0]:
                vf = y + (point[1] - y) * math.log(max(x, load) / x) / math.log(point[0] / x)
                vmax = point[2]
                break
            previous = point
        out.info('E4', 'D4 typical ' + mode, vf, '<=', 0.3, 'V', RB + ' log(I) interpolation 25C')
        out.hi('E4', 'U3 reverse ' + mode, vmax + 0.05, 0.3, 'V', RB + ' next test +50mV cold, ' + LDO)
    out.hi('E4', 'D4 reverse blocking', SYS_PEAK, 30, 'V', RB)
    # Bounds for every independently powered pin family. Same-rail
    # I/O tracks the local rail unless a storage or external source
    # below can keep driving. Passive R networks stay between endpoints.
    ovp = SYS_PEAK  # SLUSF65B §6.3.7.4
    for pins, peak, rating, src in [
        ('U1 VCC/HV, GPIO same rail', HIGH, 3.9, MCU),
        ('U2 IN', VBUS_MAX, 25, BQ),
        ('U2 SYS', ovp, 5.5, BQ),
        ('U2 BAT', CV_MAX, 5.5, BQ),
        ('U2 STAT1/2', HIGH, 5.5, BQ),
        ('U2 TS/ILIM/ISET', ovp, 5.5, BQ),
        ('U2 CE', VBUS_MAX * r(13, 1) / (r(12, -1) + r(13, 1)), 5.5, BQ),
        ('U3 IN/EN/OUT', ovp, 6.5, LDO),
        ('U3 IN minus OUT', ovp, 6.5, LDO),
        ('U1 SWD no probe, AUX open', HIGH, 3.9, MCU),
        ('U4 TEMP_OK/SETA/B', VBUS_MAX, 6, TMP),
        ('U8 MOTION_IRQ via R34', HIGH, 4.8, 'DocID029682 T10'),
        ('U4 VDD/outputs', VBUS_MAX, 6, TMP),
        ('U5 CELL', BAT_PEAK, 12, GAUGE),
        ('U5 VDD/CTG/QSTRT', BAT_PEAK, 6, GAUGE),
        ('U5 SCL/SDA with BAT=0', HIGH, 6, GAUGE),
        ('U6 VCC/inputs', HIGH, 6.5, BUF),
        ('U6 outputs off', HIGH, 6.5, BUF),
        ('U7 VCC and inputs', HIGH, 7, COMP),
        ('U8..10 supplies', HIGH, 4.8, 'ST T10/8/9'),
        ('U11 supply', HIGH, 4, '84968 p2'),
        ('MK1 supply and data', HIGH, 3.63, MIC),
        ('U12 VS', HIGH, 6, RX),
        ('J3 supplies/EXTMODE', HIGH, 3.6, LCD),
    ]:
        out.hi('E4', pins, peak, rating, 'V', src)
    # U12 pin 7 specifies input current, no voltage limit. D8
    # connected only to U12 and ground. Test a 100 W/m2 background.
    out.hi('E4', 'U12 PHOTO ambient', 14 * 100 / 10 * 1.25, 400, 'uA', RX + ' 83493 p2, 100W/m2 at 950nm +25%')
    out.hi('E4', 'U13 EN/VIN/LED/RSET', ovp, 6, 'V', CAT)
    if SENSE:
        out.hi('E4', 'U7 OUT via COM_SENSE', HIGH, 0.3, 'V', COMP + ' sense driven with DISP low')
    if SWITCH_MIC:
        out.hi('E4', 'MIC_EN retained', HIGH, 0.3, 'V', MCU + ' C25, high-Z shutdown')
    out.hi('E4', 'U1 gates Q2..5', HIGH, 6, 'V', 'DS31783 p2, drains isolated')
    out.hi('E4', 'U1 BUZZ A/B retained', HIGH, 0.3, 'V', MCU + ' C26 held, pads high-Z')
    out.hi('E4', 'Q6/7 gate after VBUS loss', VBUS_MAX, 6, 'V', 'DS31783 p2')
    out.hi('E4', 'D5/6 reverse, probe low', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'U2 BAT absent, BAT OVP', BAT_PEAK, 5.5, 'V', BQ + ' allow 10%')
    out.hi('E4', 'U4 outputs after VT loss', VBUS_MAX, 6, 'V', TMP + ' C28 retained')
    slew = current / (bulk('V3') * 1000)  # V/us
    # Propagate fastest modeled collapse through R*C lag. No guarantee
    # of rail tracking at the panel (zero positive tolerance).
    for label, net, res, extra, limit, src in [
        ('LCD SI', 'LCD_SI', r(24, 1), 20, 0, LCD),
        ('LCD CLK', 'LCD_SCLK', r(23, 1), 20, 0, LCD),
        ('LCD SCS', 'SCS', 37.5, 20, 0, LCD),
        ('LCD DISP', 'DISP', 37.5, cap(17, 1) * 1e6 + 20, 0, LCD),
        ('EXTCOMIN via VOSC', 'VOSC', r(25, 1), cap(18, 1) * 1e6, 0, LCD),
        ('U1/U8..11 SDA', 'SDA', r(32, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1/U8..11 SCL', 'SCL', r(33, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1 MOTION_INT', 'MOTION_INT', r(34, 1), 10, 0.3, MCU),
        ('U1 STAT1', 'STAT1', 16000 + r(6, 1), 10, 0.3, MCU),
        ('U1 STAT2', 'STAT2', 16000 + r(7, 1), 10, 0.3, MCU),
        ('U1 USB_N', 'USB_N', 16000 + r(55, 1), 10, 0.3, MCU),
        ('U1 RESET', 'RESET', r(15, 1), 10, 0.3, MCU),
        ('MK1 CLK', 'MIC_CK', 75, 15, 0.3, MIC),
        ('U1 IR_RX via C27', 'IR_VS', r(40, 1), cap(27, 1) * 1e6, 0.3, RX),
        ('U6 DISP into U1', 'LCD_DISP', r(22, 1), 4, 0.3, MCU),
    ]:
        lag = min(HIGH, slew * res * (pf(net) + extra) * 1e-6)
        out.hi('E4', label + ' lag', lag, limit, 'V', src + ' RC slew screen')
    out.hi('E4', 'D7 negative excursion', 0.40 + 0.05, 0.5, 'V', BAT54 + ' 10mA cold / U6')
    out.hi('E4', 'D7 maximum drive', ma(HIGH, 54), 10, 'mA', BAT54 + ' R54 limits clamp')
    discharge = slew * cap(27, 1) * 1000
    out.hi('E4', 'D13 tracking current', discharge, 200, 'mA', BAT54 + ' C27 dV/dt')
    out.hi(
        'E4',
        'D13 retained IR_VS',
        (0.24 if discharge <= 0.1 else 0.32 if discharge <= 1 else 0.4) + 0.05,
        0.3,
        'V',
        BAT54 + ' next test +50mV',
    )
    out.hi('E4', 'U14 VCC/CLK/Ioff', HIGH, 5.5, 'V', BUF)
    out.hi('E4', 'Q2 negative gate pulse', HIGH, 6, 'V', 'DS31783 p2 C32')
    # After a stuck high C16 stores the full swing. A high-Z
    # source pad floats up when R21 holds the other plate near GND.
    stored = HIGH - 5e-6 * r(21, 1)
    out.hi('E4', 'C16 into U1 high-Z', stored, 0.3, 'V', MCU + ' drive low before collapse')
    out.hi('E4', 'R54 retained discharge', ma(HIGH, 54), 5, 'mA', MCU)
    out.hi('E4', 'IR_TX retained via C32', HIGH, 0.3, 'V', MCU + ' held high then high-Z')

    out.hi(
        'E4',
        'U4 SET after VT loss',
        0.000050 * max(r(9, 1), r(10, 1)) * VBUS_MAX / (r(8, -1) * cap(5, -1)),
        0.3,
        'V',
        TMP + ' 50pF',
    )
    out.hi('E4', 'U7 stored C19 into inputs', HIGH, 7, 'V', COMP)
    out.hi('E4', 'D13 reverse when IR off', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'D7 reverse', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'U1 MIC_DATA retained', HIGH, 0.3, 'V', MCU + ' C25 if MIC_EN floats')
    out.hi('E4', 'U12 retained IR_OUT', HIGH, 0.3, 'V', MCU + ' IR_EN high-Z during collapse')
    hold = bulk('V3') * (V3 - 1.7) * 1000 / current
    out.info('E4', 'hold to MCU minimum', hold, '>=', 100, 'us', MCU + ' 100us design write window')
    out.info(
        'E4',
        'hold to LCD minimum',
        bulk('V3') * (V3 - 2.7) * 1000 / current,
        '>=',
        CLEAR + 30,
        'us',
        LCD + ' abrupt loss, controlled off earlier',
    )
    out.proof('E4', 'persistent write integrity', False, 'requires protected boot and atomic credential update test')
