"""Sharp serial link, AC select and independent COM relaxation oscillator."""

import math
from itertools import product

from circuit import MODULE
from . import BUF, COMP, HIGH, LCD, MCU, cap, pf, r

CLOCK = 500_000  # firmware choice, mode 0, LSB first
SETUP, HOLD, GAP = 8, 4, 350  # us at U1
LINES, WIDTH = 128, 128  # LD-26X06A §3
LINE_BITS = 8 + 8 + WIDTH + 16  # §6-5-1
PULSE = SETUP + LINE_BITS * 1e6 / CLOCK + HOLD
SENSE = any(pin['net'] == 'COM_SENSE' for pin in MODULE)
# Keep away from either transition. Timestamp each transition and
# start no new lines within one select plus 20 us of the next one.
GUARD = 100
FRAME = (PULSE + GAP) * LINES / 1e6
CLEAR = SETUP + 16 * 1e6 / CLOCK + HOLD
# UBX T10 and Nordic 4413_417 GPIO. DC models for loads below
# specified current. Do not extend these to hard guarantees.
R_HIGH = 0.4 / 0.005
R_STD = 0.4 / 0.0005


def oscillator(out, low):
    # R26 supplies IN+, R27 returns, R28 gives positive feedback.
    # IN- approaches each output exponentially through R29. Delay
    # continues the ramp past crossing. Evaluate independent signs.
    periods, widths, rates = [], [], []
    for a, b, c, d, e, f, g, h, j, k, m, n, p, q in product((-1, 1), repeat=14):
        ra, rb, rc, rd = r(26, a), r(27, b), r(28, c), r(29, d)
        tau = rd * cap(19, e)  # us
        rail = low - 0.105 if f < 0 else HIGH  # U6 and R25
        # SLVSE13J §5.7 gives 350 mV at 3 mA/5 V only. Carry
        # that entire drop independently each way as an envelope.
        hi = rail - (0.35 if g > 0 else 0)
        lo = 0.35 if h > 0 else 0
        # Bias 2 pA typical: allow 100x. 8 mV offset + 2 mV for
        # CM and supply. Extend 25 C hysteresis range by 25%.
        bias = j * 200e-12
        offset = k * 0.010
        hyst = 0.017 * 1.25 if m > 0 else 0.002 * 0.75
        delta = n * 200e-12 * rd
        delay = 30 if p > 0 else 0  # us, 10x typical slow crossing
        fall_delay = 30 if q > 0 else 0

        def threshold(v):
            return (rail / ra + v / rc + bias) / (1 / ra + 1 / rb + 1 / rc) + offset

        top = threshold(hi) + hyst / 2
        bottom = threshold(lo) - hyst / 2
        high, lower = hi + delta, lo + delta
        if not lower < bottom < top < high:
            out.proof('T1', 'COM starts all corners', False, COMP)
            return
        peak = high - (high - top) * math.exp(-fall_delay / tau)
        trough = lower + (bottom - lower) * math.exp(-delay / tau)
        up = tau * math.log((high - trough) / (high - top)) + fall_delay
        down = tau * math.log((peak - lower) / (bottom - lower)) + delay
        periods.append(up + down)
        widths.extend((up, down))
        # Conditional on predicting edges to within GUARD from a
        # measured cycle. Count full transfers per actual half period.
        lines = sum(max(0, (span - 2 * GUARD) // (PULSE + GAP + 10)) for span in (up, down))
        rates.append(1e6 * lines / ((up + down) * LINES))
    out.bounds(
        'T1',
        'COM oscillator',
        1e6 / max(periods),
        1e6 / min(periods),
        54,
        65,
        'Hz',
        COMP + ' / ' + LCD + ' 16384 corners',
    )
    out.lo('T1', 'EXTCOMIN high', min(widths), 2, 'us', LCD)
    out.hi('T1', 'select shorter than COM high', PULSE, min(widths) - 5, 'us', LCD + ' p19')
    if SENSE:
        delay = math.log(10) * r(53, 1) * (pf('COM_SENSE') + 10) * 1e-6
        out.lo('T1', 'COM guard to SCS', GUARD - delay - 5, 5, 'us', LCD + ' p19, allow IRQ 5us')
        out.lo('T1', 'COM sense high', low - 0.105 - 0.35 - 1e-6 * r(53, 1), 0.7 * low, 'V', MCU + ' allow 1uA')
        out.hi('T1', 'COM sense low', 0.35 + 1e-6 * r(53, 1), 0.3 * low, 'V', MCU)
        out.lo('T1', 'tracked COM frame average', min(rates), 10, 'Hz', LCD + ' guard each measured edge')
        out.info(
            'T1', 'COM sense leakage budget', 1e6 * (0.3 * low - 0.455) / r(53, 1), '>=', 1, 'uA', MCU + ' high level'
        )
        # Use a fixed safe window even on the longest half-cycle.
        per_edge = max(0, int((min(widths) - 2 * GUARD) // (PULSE + GAP + 10)))
        out.lo(
            'T1',
            'phase gated full frames',
            1e6 / (math.ceil(LINES / per_edge) * max(widths)) if per_edge else 0,
            10,
            'Hz',
            LCD + f' first {per_edge} lines/edge, begin +{GUARD}us',
        )
    else:
        out.lo('T1', 'async COM setup to SCS fall', 0, 5, 'us', LCD + ' p19, phase unconstrained')
    out.lo('T1', 'COM hold', 0, 0, 'us', LCD)


def timing(out, low):
    out.lo('T1', 'active area', 23.04**2, 500, 'mm2', 'LD-26X06A §3')
    out.lo('T1', 'short dimension', min(LINES, WIDTH), 128, 'px', 'LD-26X06A §3')
    out.hi('T1', 'clock', CLOCK / 1e6, 1.1, 'MHz', LCD)
    # 50 ns total skew allowance in addition to edge time.
    half = 0.5e9 / CLOCK
    for label, limit in [('SCLK high/low', 404.55), ('SI setup', 227), ('SI hold', 525)]:
        out.lo('T1', label, half - 100, limit, 'ns', LCD + ' 100 ns skew+edge')
    out.lo('T1', 'ideal SI hold', half, 525, 'ns', LCD + ' mode 0')
    out.lo('T1', 'SCS setup', SETUP - 0.1, 6, 'us', LCD)
    out.lo('T1', 'SCS hold', HOLD - 0.1, 2, 'us', LCD)
    out.lo('T1', 'SCS gap', GAP - 0.1, 6, 'us', LCD)
    out.lo('T1', 'SCS clear', CLEAR - 0.1, 22.55, 'us', LCD)
    out.lo('T1', 'SCS line', PULSE - 0.1, 153.45, 'us', LCD)
    out.lo('T1', 'frames incl 10us jitter', 1 / (FRAME + LINES * 10e-6), 10, 'Hz', LCD)
    out.lo('T1', 'full frames', 1 / FRAME, 10, 'Hz', f'{LCD} {FRAME * 1e3:.3f} ms, one line/select')
    out.hi('T1', 'still refresh', 60, 7200, 's', 'LD-26X06A p4')
    for net, i in [('LCD_SCLK', 23), ('LCD_SI', 24)]:
        drop = R_STD * (HIGH / r(i, -1) + 5e-6)  # allow 5 uA panel
        out.hi('T1', net + ' high loss/low model', drop, 0.1, 'V', MCU + ' 800 ohm +5uA')
        out.hi('B7', net + ' specified loss', 0.4, 0.1, 'V', MCU + ' vs ' + LCD)
    out.hi('T1', 'SCS/DISP DC loss', 0.1, 0.1, 'V', BUF + ' 100uA')
    out.hi('T1', 'DISP initial loss', HIGH * 37.5 / r(25, -1), 0.1, 'V', BUF + ' 0.6V/16mA model')
    com_i = HIGH / r(29, -1) + HIGH / r(28, -1) + 5e-6 + (1e-6 if SENSE else 0)
    out.hi(
        'T1',
        'COM DC loss model',
        37.5 * 5e-6 + r(25, 1) * (com_i + 2e-6) + 0.35 / 0.003 * 2 * com_i,
        0.1,
        'V',
        COMP + ' 2x Rout plus U6',
    )
    out.hi('B7', 'COM specified loss chain', 0.1 + 0.35 + r(25, 1) * com_i, 0.1, 'V', COMP + ' + U6')
    for net, resistance in [
        ('LCD_SI', R_HIGH),
        ('LCD_SCLK', R_HIGH),
        ('SCS', 37.5),
        ('DISP', 37.5),
        ('LCD_COM', 0.35 / 0.003 * 2),
    ]:
        # 20 pF connector/panel allowance. U6 source resistance derived
        # from 3 V/16 mA VOH. Include R25's load during the rising edge.
        c = pf(net) + 20 + (cap(17, 1) * 1e6 if net == 'DISP' else 0)
        edge = math.log(9) * resistance * c * 0.001
        out.hi('T1', net + ' 10-90% edge', edge, 50, 'ns', LCD + f' RC {c:.1f} pF')
    # SCES381O p5 at 3 V: VT+ max 2, VT- 0.8..1.3.
    # Guard ratio over rail tolerance by 50 mV. SCS_AC loses at most
    # one D7 clamp drop per cycle, not one per line accumulated.
    vt_plus, vt_minus = 2 * HIGH / 3 + 0.05, 1.3 * HIGH / 3 + 0.05
    clamp = 0.40 + 0.05  # BAT54X 10mA + cold allowance
    recovery = (r(54, 1) + R_HIGH) * cap(16, 1)
    sink = 7e-6 * r(21, 1)  # U6 5uA + D7 2uA
    tau = r(21, -1) * cap(16, -1)
    # Stored charge at the next rising edge: above clamp voltage,
    # decay through R54 and the source, otherwise bounded by Vf
    # (input leakage times R21 must also be below the clamp).
    # Solve the fixed point, independent C extremes in each phase.
    bound = max(clamp, 5e-6 * r(21, 1))
    z = math.exp(-(PULSE + 10) / tau)
    w = math.exp(-GAP / recovery)
    residue = (HIGH + sink - bound) * (1 - z) * w / (1 - z * w)
    loss = r(21, -1) / (r(21, -1) + r(54, 1) + R_HIGH)
    start = (low - bound - residue - 0.05) * loss
    max_pulse = tau * math.log((start + sink) / (vt_minus + sink)) if start > 0 else 0
    out.lo(
        'T1',
        'restart after stalled select',
        1000,
        recovery * math.log((HIGH + sink - bound) / residue),
        'us',
        BUF + ' clamp recovery',
    )
    out.hi(
        'T1',
        'select retrigger residue',
        bound + residue,
        low - 0.05 - vt_plus / loss,
        'V',
        BUF + ' R54 clamp fixed point',
    )
    out.lo('T1', 'SCS_AC high after clamp', start, vt_plus, 'V', BUF + ' BAT54X p1')
    out.hi('T1', 'SCS pulse incl jitter', PULSE + 10, max_pulse, 'us', BUF + ' RC + leakage')
    vt_low = 0.8 * low / 3 - 0.05
    leak = 5e-6 * r(21, 1)
    out.hi('T1', 'SCS_AC released', leak, vt_low, 'V', BUF)
    out.hi(
        'E6',
        'stuck select release',
        (r(21, 1) + r(54, 1) + R_HIGH) * cap(16, 1) * math.log((HIGH - leak) / (vt_low - leak)) / 1000
        if vt_low > leak
        else math.inf,
        1000 / 65,
        'ms',
        LCD + ' one COM period screen',
    )
    out.hi('E4', 'DISP input floating reset', min(HIGH, 5e-6 * r(22, 1)), vt_low, 'V', BUF)
    # LD-26X06A fig 6-1, TLV7031 tON typical 200us x2.
    ready = -r(25, 1) * cap(18, 1) * math.log1p(-1.6 / (low - 0.1)) + 400
    out.info('T1', 'DISP capacitor reference', cap(17), '>=', 0.1, 'uF', 'LD-26X06A Fig 9-1 optional, verify edge')
    out.lo('E4', 'clear then DISP to first draw', 1000, ready + 60, 'us', LCD + ' T3+T4 and ' + COMP)
    out.lo('E4', 'clear then DISP low to off', 1000, 30, 'us', LCD + ' T6')
    print(
        f'FW SPI mode 0 LSB first {CLOCK / 1e3:g} kHz, SCS {PULSE:g} us/line, '
        f'gap >= {GAP} us, setup/hold {SETUP}/{HOLD} us. Clear {CLEAR:g} us before DISP '
        'on and before DISP off. Wait 1 ms after either edge and after a stall.'
    )
