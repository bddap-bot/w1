"""ESD entry points, partial power, absolute and reverse limits."""

import math

from board import pad_outlines
from circuit import PARTS
from . import BQ, BUF, CAT, COMP, GAUGE, HIGH, LCD, LDO, MCU, MIC, R_HIGH, RX, SWITCH, TMP, V3, VBUS_MAX, bulk, cap, pf, r
from .display import CLEAR, PANEL, PANEL_R
from .interfaces import BAT54, PULL_MAX
from .power import KEYS, BAT_PEAK, CV_MAX, POF_EARLY, POF_LATE, POF_SRC, SYS_PEAK, led, ma, white_ma

TVS = 'SLVSBO7O §§5.3-4,7.4'


def esd(out):
    pads = {tuple(name.split('.')): centre for name, _, side, centre, _ in pad_outlines() if side}
    for ref in ('D1', 'D2', 'D3'):
        net = PARTS[ref].nets['1']
        gap = min(
            math.dist(pads[ref, '1'], pads['J1', pin]) for pin, signal in PARTS['J1'].nets.items() if signal == net
        )
        name = ref + ' ' + net
        out.lo('W4', name + ' air', 15, 8, 'kV', TVS)
        out.lo('W4', name + ' contact', 12, 4, 'kV', TVS)
        out.hi('W4', name + ' pad separation', gap, 2, 'mm', TVS + ' as close as possible, 2mm screen')
    out.proof('W4', 'shell and returns grounded', all(PARTS['J1'].nets[p] == 'GND' for p in ('SH', 'A12', 'B12')),
        'circuit.py')
    # W4 assumes the case spark barrier around switches and pack.
    # Check protection by inspection at each exposed USB conductor.
    out.proof('W4', 'USB exposed signal coverage',
        set(PARTS['J1'].nets.values()) - {'GND'} == {PARTS[d].nets['1'] for d in ('D1', 'D2', 'D3')},
        TVS + ' SW1..4 and J2 sealed')
    # IEC 61000-4-2 150pF generator. Bulk charge sharing and initial
    # clamp voltage are separate regimes. Never use Q/C alone for ns.
    dv = 150e-6 * 8000 / bulk('VBUS')
    out.hi('W4', 'VBUS after redistribution', VBUS_MAX + dv, 25, 'V', BQ + ' C1 Q/C')
    out.need('W4', 'IEC installed residual', BQ + ' verify U2 IN -0.3..25V incl first ns and negative polarity')


def collapse(out, current):
    # When sources disconnect: no SWD or external expansion drive.
    # CUW Y3SH.B2 pp4,10,12: shift 20mA knee to the lowest
    # bin and allow 60mV hot loss. Screen the low-current tail by
    # a 0.30V secant to zero, ignoring sink headroom for upper load.
    def tails(sys):
        white = min(white_ma(1), max(0, 20 * (1 + (sys - 2.64) / 0.30)))
        return 0.75 + 2 * white + sum(i for n, i in led(sys).items() if n in (50, 51, 52))

    steady = current
    idle = ma(HIGH, 14) + 0.1
    # Allow the V3 reservoir to carry all the SYS loads from the
    # outset until PPI clears the enables.
    current += idle + tails(HIGH)
    # A late warning minimizes the time available to shed loads.
    source = f'{POF_SRC} -5% trip {POF_LATE:.3f}V, HFCLK running'
    guard = bulk('V3') * max(0, POF_LATE - 2.7) * 1000 / current
    out.info('E4', 'late POF to panel min', guard, '>=', 50, 'us', source + ' controlled stop must precede POF')
    out.lo('E4', 'late POF to MCU minimum', bulk('V3') * (POF_LATE - 1.75) * 1000 / current, 50, 'us',
        source + ' vs ' + MCU + ' incl detection and PPI')
    # SYS dies first when every light is on. U3 and U15 may conduct backwards
    # and let V3 feed the lights, so their load stays in `current`. U15 opens at
    # the latest 80 mV below V3, 2 us typical later. Allow three times that.
    fall = (idle + tails(HIGH)) / (1000 * bulk('SYS'))  # V/us
    out.hi('E4', 'U3 reverse when U15 opens', 0.080 + 6 * fall, 0.3, 'V', f'{SWITCH} 6us at {fall * 1000:.1f}mV/us vs {LDO}')
    out.lo('E4', 'U15 turn-off time available', (0.3 - 0.080) / fall, 2 * 2, 'us', SWITCH + ' 2us typical, no maximum given')
    # While U15 stays open only U3's own draw pulls LDO_IN down, and D4 stops it.
    out.hi('E4', 'U3 reverse held by D4', 0.24, 0.3, 'V', BAT54 + ' at 0.1 mA vs ' + LDO)
    out.need('E4', 'reverse voltage at U3', SWITCH + ' scope LDO_IN against V3')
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
        ('U6/16/17 VCC and inputs', HIGH, 6.5, BUF),
        ('U6/16/17 outputs off', HIGH, 6.5, BUF),
        ('U15 IN/OUT', ovp, 5.5, SWITCH),
        ('U15 CE', HIGH, 5.5, SWITCH),
        ('U7 VCC and inputs', HIGH, 7, COMP),
        ('U8..10 supplies', HIGH, 4.8, 'ST T10/8/9'),
        ('U11 supply', HIGH, 4, '84968 p2'),
        ('MK1 supply and data', HIGH, 3.63, MIC),
        ('U12 VS', HIGH, 6, RX),
        ('J3 supplies/EXTMODE', HIGH, 3.6, LCD),
    ]:
        out.hi('E4', pins, peak, rating, 'V', src)
    # U12 works up to 400 uA of steady photocurrent. Above that D8 stops at its
    # own 0.35 V, so bright sun deafens the receiver and harms nothing.
    out.hi('E4', 'U12 PHOTO ambient', 55 * 20 / 10 * 1.25, 400, 'uA', RX + ' 84658 p2, 20W/m2 at 950nm +25%')
    out.hi('E4', 'U13 EN/VIN/LED/RSET', ovp, 6, 'V', CAT)
    out.hi('E4', 'U1 gates Q2..5', HIGH, 6, 'V', 'DS31783 p2, drains isolated')
    out.hi('E4', 'Q6/7 gate after VBUS loss', VBUS_MAX, 6, 'V', 'DS31783 p2')
    out.hi('E4', 'D5/6 reverse, probe low', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'U2 BAT absent, BAT OVP', BAT_PEAK, 5.5, 'V', BQ + ' allow 10%')
    out.hi('E4', 'U4 outputs after VT loss', VBUS_MAX, 6, 'V', TMP + ' C28 retained')
    slew = current / (bulk('V3') * 1000)  # V/us
    # DISP also gates COM. SCS, SI and SCLK hold picofarads, which U16's and
    # U6's pull-downs empty as soon as the processor resets.
    out.lo('E4', 'late POF, DISP and COM low to 1.65V', bulk('V3') * (POF_LATE - 1.65) * 1000 / current, 50 + 30, 'us',
           LCD + ' T6 and 50us detection, all loads left on')
    # COM follows once VOSC has run down below U17's input threshold. By then
    # the lights no longer load V3.
    decay = r(25, 1) * cap(18, 1) * math.log(POF_EARLY / (0.3 * 1.65))
    out.lo('E4', 'loads shed to 1.65V, then COM low', bulk('V3') * (POF_LATE - 1.65) * 1000 / steady, 50 + decay, 'us',
           LCD + ' T5, VIL 0.3 VCC, V3 logic load')
    out.need('E4', 'LCD input rail tracking', LCD + ' T5 high <= VDD, scope all five inputs incl buffers below 1.65V')
    # LD-26X06A T5 caps the panel's inputs at its supply, with no allowance.
    # A switched-on driver lags a falling supply by its own RC, which no circuit
    # can bring to zero. 1 mV counts as level. Sharp's own circuit, 0.1 uF on
    # DISP, lags by more.
    for net in PANEL:
        lag = slew * PANEL_R * (pf(net) + 20 + (cap(17, 1) * 1e6 if net == 'DISP' else 0)) * 1e-6
        out.hi('E4', f'LCD {net} vs VDD', lag, 0.001, 'V', LCD + ' T5, U6/16/17 on the panel supply')
    out.info('E4', "Sharp's own DISP circuit vs VDD", slew * PANEL_R * 0.1, '<=', 0, 'V', LCD + ' Fig 9-1 for comparison')
    # Propagate fastest modeled collapse through R*C lag.
    for label, net, res, extra, limit, src in [
        ('U1 LCD_SI', 'LCD_SI', r(24, 1), 4, 0.3, MCU),
        ('U1 LCD_SCLK', 'LCD_SCLK', r(23, 1), 4, 0.3, MCU),
        ('U1/U8..11 SDA', 'SDA', r(32, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1/U8..11 SCL', 'SCL', r(33, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1 MOTION_INT', 'MOTION_INT', r(34, 1), 10, 0.3, MCU),
        ('U1 STAT1', 'STAT1', PULL_MAX + r(6, 1), 10, 0.3, MCU),
        ('U1 STAT2', 'STAT2', PULL_MAX + r(7, 1), 10, 0.3, MCU),
        ('U1 USB_N', 'USB_N', PULL_MAX + r(55, 1), 10, 0.3, MCU),
        ('U1 RESET', 'RESET', r(15, 1), 10, 0.3, MCU),
        ('MK1 CLK', 'MIC_CK', 75, 15, 0.3, MIC),
        ('U1 IR_EN via C27', 'IR_VS', R_HIGH + r(40, 1), cap(27, 1) * 1e6, 0.3, RX),
        ('U6/17 DISP into U1', 'LCD_DISP', r(22, 1), 8, 0.3, MCU),
    ]:
        lag = min(HIGH, slew * res * (pf(net) + extra) * 1e-6)
        out.hi('E4', label + ' lag', lag, limit, 'V', src + ' RC conduction screen')
    for net, i in KEYS.items():
        # Open switch, pull still enabled. Lump both tracks and allow
        # 10 pF each for the pad and switch beyond the series resistor.
        lag = slew * (PULL_MAX + r(i, 1)) * (pf(net) + pf(net + '_SW') + 20) * 1e-6
        out.hi('E4', net + ' lag', lag, 0.3, 'V', MCU + ' 16k pull, 20pF pad/switch, RC screen')
    out.hi('E4', 'D7 negative excursion', 0.40 + 0.05, 0.5, 'V', BAT54 + ' 10mA cold / U6')
    out.hi('E4', 'D7 maximum drive', ma(HIGH, 54), 10, 'mA', BAT54 + ' R54 limits clamp')
    discharge = slew * cap(27, 1) * 1000
    out.hi('E4', 'D13 tracking current', discharge, 200, 'mA', BAT54 + ' C27 dV/dt')
    clamp = (0.24 if discharge <= 0.1 else 0.32 if discharge <= 1 else 0.4) + 0.05
    out.hi('E4', 'IR_RX excess via R41', 1e6 * max(0, clamp - 0.3) / r(41, -1), 1, 'uA',
        BAT54 + ' next test +50mV, U1 clamp at V3+0.3V, 1uA allowance')
    out.hi('E4', 'U14 VCC/CLK/Ioff', HIGH, 5.5, 'V', BUF)
    out.hi('E4', 'Q2 negative gate pulse', HIGH, 6, 'V', 'DS31783 p2 C32')
    # Slew-driven upper bound with intact V3 bulk. Compare with
    # a 100 mA latch-up screen, not an authorized pin voltage.
    for i in (16, 18, 25, 26, 27, 32):
        energy = 0.5 * cap(i, 1) * (HIGH * (2 if i == 26 else 1))**2
        pulse = slew * cap(i, 1) * 1000
        if i == 16:
            pulse = min(pulse, ma(HIGH, 54))
        out.hi('E4', f'C{i} clamp slew', pulse, 100, 'mA', f'allowance only, {energy:.3f}uJ retained')
    out.need('E4', 'retained charge clamp voltages', MCU + ' check high-Z pads, latch-up screen alone insufficient')
    out.hi('E4', 'U4 SET after VT loss', 0.000050 * max(r(9, 1), r(10, 1)) * VBUS_MAX / (r(8, -1) * cap(5, -1)),
        0.3, 'V', TMP + ' 50pF')
    out.hi('E4', 'U7 stored C19 into inputs', HIGH, 7, 'V', COMP)
    out.hi('E4', 'D13 reverse when IR off', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'D7 reverse', HIGH, 21, 'V', BAT54)
    hold = bulk('V3') * (V3 - 1.75) * 1000 / current
    out.info('E4', 'hold to MCU minimum', hold, '>=', 100, 'us', MCU + ' 100us design write window')
    out.info('E4', 'hold to LCD minimum', bulk('V3') * (V3 - 2.7) * 1000 / current, '>=', CLEAR + 30, 'us',
        LCD + ' abrupt loss, controlled off earlier')
    out.need('E4', 'persistent write integrity', 'requires protected boot and atomic credential update test')
