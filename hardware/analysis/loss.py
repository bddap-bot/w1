"""ESD entry points, partial power, absolute and reverse limits."""

import math

from board import pad_outlines
from circuit import PARTS
from . import BQ, BUF, CAT, CLAMPS, COMP, GAUGE, HIGH, LCD, LDO, MCU, MIC, R_HIGH, RX, TMP, V3, VBUS_MAX, bulk, cap, pf, r
from .display import CLEAR
from .interfaces import BAT54, PULL_MAX
from .power import KEYS, BAT_PEAK, CV_MAX, POF_LATE, POF_SRC, SYS_PEAK, led, ma, white_ma

TVS = 'SLVSBO7O §§5.3-4,7.4'
RB = 'RB521S30 T5,7'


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

    idle = ma(HIGH, 14) + 0.1
    worst = idle + tails(HIGH - 0.3)
    # Allow the V3 reservoir to carry all the SYS loads through
    # the clamps from the outset until PPI clears the enables.
    v3_load = current
    current += idle + tails(HIGH)
    # A late warning minimizes the time available to shed loads.
    source = f'{POF_SRC} -5% trip {POF_LATE:.3f}V, HFCLK running'
    guard = bulk('V3') * max(0, POF_LATE - 2.7) * 1000 / current
    out.info('E4', 'late POF to panel min', guard, '>=', 50, 'us', source + ' controlled stop must precede POF')
    out.lo('E4', 'late POF to MCU minimum', bulk('V3') * (POF_LATE - 1.75) * 1000 / current, 50, 'us',
        source + ' vs ' + MCU + ' incl detection and PPI')
    out.info('E4', 'POF earliest reverse vs PPI', bulk('SYS') * 0.3 * 1000 / worst, '>=', 50, 'us',
        LDO + ' SYS already near V3')
    # At peak V3-SYS both slopes match. Equate (I3+Id)/C3
    # and (Isys-Id)/Csys. I3=0 gives the highest reverse current.
    # Allow either diode to carry all of it for the damage check.
    # If all clamps are absent the orientation check already fails.
    # Continue the remaining estimates with one reference diode.
    count = len(CLAMPS) or 1
    cs = bulk('SYS')
    cv = bulk('V3')
    imax = idle + tails(HIGH)
    large = bulk('V3', 1)
    pair = imax * large / (cs + large)
    out.hi('E4', 'U3 clamp coupled peak', pair, 200, 'mA', RB + ' ' + '/'.join(CLAMPS) + ' min SYS, max V3, one diode takes all')
    # RB521S30 T7. Interpolate in log current between published
    # points, not a guaranteed maximum between test currents.
    curve = [(0.1, 0.13, 0.19), (1, 0.19, 0.25), (10, 0.255, 0.30), (100, 0.355, 0.41), (200, 0.42, 0.50)]

    def vf(load, column):
        for a, b in zip(curve, curve[1:]):
            if load <= b[0]:
                share = math.log(max(load, a[0]) / a[0]) / math.log(b[0] / a[0])
                return a[column] + share * (b[column] - a[column])
        return math.inf

    branch = imax * cv / (cs + cv) / count
    out.hi('E4', 'U3 reverse coupled', vf(branch, 1) * 1.10, 0.3, 'V',
        f'{RB} min bulks, {branch:.3f}mA each, typ +10% vs {LDO}')
    # Invert the same log interpolation at the regulator limit to
    # show the SYS capacitance needed at maximum V3 capacitance.
    a, b = curve[2:4]
    allowed = a[0] * (b[0] / a[0]) ** ((0.3 / 1.10 - a[1]) / (b[1] - a[1]))
    required = large * max(0, imax / (count * allowed) - 1)
    out.info('E4', 'U3 reverse high V3 interpolated', vf(imax * large / (cs + large) / count, 2), '<=', 0.3,
        'V', RB + ' mixed capacitor corners, between max points at 25C')
    out.hi('E4', 'U3 reverse high V3 bulk', vf(pair / count, 1) * 1.10, 0.3, 'V',
        f'{RB} {pair / count:.3f}mA each, typ +10% vs {LDO}, SYS {cs:.3f}uF needs {required:.3f}uF at V3 {large:.3f}uF')
    out.need('E4', 'reverse voltage at U3', RB + ' verify actual bulk ratio, sharing and cold Vf')
    out.hi('E4', 'U3 clamps reverse blocking', SYS_PEAK, 30, 'V', RB)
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
    out.hi('E4', 'U1 gates Q2..5', HIGH, 6, 'V', 'DS31783 p2, drains isolated')
    out.hi('E4', 'Q6/7 gate after VBUS loss', VBUS_MAX, 6, 'V', 'DS31783 p2')
    out.hi('E4', 'D5/6 reverse, probe low', HIGH, 21, 'V', BAT54)
    out.hi('E4', 'U2 BAT absent, BAT OVP', BAT_PEAK, 5.5, 'V', BQ + ' allow 10%')
    out.hi('E4', 'U4 outputs after VT loss', VBUS_MAX, 6, 'V', TMP + ' C28 retained')
    slew = current / (bulk('V3') * 1000)  # V/us
    # With V3 fully loaded the reverse current is smaller. Integrate
    # the VOSC lag for a high DISP from equality at dropout. Use
    # T7 log-linear diode current, min effective bulks, no forward
    # support, 50us to shed loads after the latest falling trip.
    # Keep the full V3 load until U6 reaches 1.65V. DISP
    # sources R25 through 37.5 ohm (SCES381O, 0.6V/16mA).
    tau = (37.5 + r(25, 1)) * (cap(18, 1) + pf('VOSC') * 1e-6)
    dt = 0.05  # us
    decay = math.exp(-dt / tau)
    sys = rail = HIGH
    lag = peak = elapsed = 0
    for _ in range(int(2000 / dt)):
        if rail <= 1.65:
            break
        if rail <= POF_LATE:
            elapsed += dt
        diff = rail - sys
        if diff > curve[-1][1]:
            peak = math.inf
            break
        for a, b in zip(curve, curve[1:]):
            if diff <= b[1]:
                diode = a[0] * (b[0] / a[0]) ** ((diff - a[1]) / (b[1] - a[1]))
                break
        reverse = diode * count if diff > 0 else 0
        sys_load = idle + (tails(sys) if elapsed < 50 else 0)
        sys -= dt * (sys_load - reverse) / (1000 * cs)
        slope = (v3_load + reverse) / (1000 * cv)
        rail -= dt * slope
        lag = lag * decay + slope * tau * (1 - decay)
        peak = max(peak, lag)
    else:
        peak = math.inf
    out.hi('E4', 'EXTCOMIN via VOSC lag', peak, 0.15, 'V', RB + ' 150mV conduction screen only')
    out.info('E4', 'EXTCOMIN R25 discharge', 1e6 * peak / r(25, -1), '<=', 1000, 'uA', COMP + ' 1mA screen')
    out.info('E4', 'EXTCOMIN vs VDD', peak, '<=', 0, 'V', LCD + ' T5 open-circuit RC estimate')
    out.need('E4', 'LCD input rail tracking', LCD + ' T5 high <= VDD, scope all five inputs incl U6 below 1.65V')
    # Propagate fastest modeled collapse through R*C lag. No guarantee
    # of rail tracking at the panel (zero positive tolerance).
    for label, net, res, extra, limit, src in [
        ('LCD SI', 'LCD_SI', r(24, 1), 20, 0, LCD),
        ('LCD CLK', 'LCD_SCLK', r(23, 1), 20, 0, LCD),
        ('LCD SCS', 'SCS', 37.5, 20, 0, LCD),
        ('LCD DISP', 'DISP', 37.5, cap(17, 1) * 1e6 + 20, 0, LCD),
        ('U1/U8..11 SDA', 'SDA', r(32, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1/U8..11 SCL', 'SCL', r(33, 1), 110, 0.3, 'ST T10/8/9 + MCU'),
        ('U1 MOTION_INT', 'MOTION_INT', r(34, 1), 10, 0.3, MCU),
        ('U1 STAT1', 'STAT1', PULL_MAX + r(6, 1), 10, 0.3, MCU),
        ('U1 STAT2', 'STAT2', PULL_MAX + r(7, 1), 10, 0.3, MCU),
        ('U1 USB_N', 'USB_N', PULL_MAX + r(55, 1), 10, 0.3, MCU),
        ('U1 RESET', 'RESET', r(15, 1), 10, 0.3, MCU),
        ('MK1 CLK', 'MIC_CK', 75, 15, 0.3, MIC),
        ('U1 IR_EN via C27', 'IR_VS', R_HIGH + r(40, 1), cap(27, 1) * 1e6, 0.3, RX),
        ('U6 DISP into U1', 'LCD_DISP', r(22, 1), 4, 0.3, MCU),
    ]:
        lag = min(HIGH, slew * res * (pf(net) + extra) * 1e-6)
        if src == LCD:
            out.info('E4', label + ' vs VDD', lag, '<=', limit, 'V', LCD + ' T5 open-circuit RC estimate')
            limit = 0.15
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
