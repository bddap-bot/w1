"""Clock, status, bus and fault-current checks."""

import math
from itertools import product

from circuit import MODULE, PARTS, nets
from . import (
    ALS,
    BQ,
    BUF,
    CAT,
    FET,
    GAUGE,
    GPIO,
    HIGH,
    IR,
    MCU,
    MIC,
    RGB,
    RX,
    SYS_MAX,
    VBUS_MAX,
    WHITE,
    cap,
    nominal,
    path,
    pf,
    r,
    value,
    vias,
)
from .display import R_HIGH, R_STD
from .power import DRIVER, IR_MA, MIC_DROP, MIC_MA, RON, SWITCH_MIC, led, ma

BAT54 = 'CJ BAT54X p1'
XTAL = 'Epson Q13FC13500003 p1 / UBX T11'


def crystal(out):
    # Q13FC13500003. BMD-340 Cpin >=4 pF. Allow 2 pF extra at each
    # pad, plus route. Sweep the two legs independently.
    target = float(value('Y1').split()[2])
    loads = []
    for a, b in product((-1, 1), repeat=2):
        x = cap(11, a) * 1e6 + 5 + a + pf('XL2')
        y = cap(12, b) * 1e6 + 5 + b + pf('XL1')
        loads.append(x * y / (x + y))
    out.bounds('T2', 'crystal load', min(loads), max(loads), 0, 12.5, 'pF', XTAL)
    out.hi('T2', 'series resistance', 70, 100, 'kohm', XTAL)
    out.hi('T2', 'shunt capacitance', 1 * 1.5, 2, 'pF', XTAL + ' C0 typ +50%')
    # Parallel-resonance pulling from C1=3.4 fF and C0=1 pF.
    # Allow +30% motional, -30% shunt for worst sensitivity.
    pull = max(abs(1 / (c + 0.7) - 1 / (target + 0.7)) for c in loads) * 0.0034 * 1.3 / 2 * 1e6
    raw = 20 + pull + 3 + 0.04 * 5**2  # first year, turnover 20..30 C
    out.info('T2', f'pull vs {target:g}pF', pull, '<=', 2e6 / 86400, 'ppm', XTAL)
    out.info('T2', 'raw at 25 C', raw * 0.0864, '<=', 2, 's/day', XTAL + ' first year')
    out.hi('T2', '0..45 C BLE', raw + 0.04 * 30**2, 500, 'ppm', XTAL)
    # Proposed trim against 1 ppm reference at 25 C. Allow +/-2
    # ticks over 100 s, 1 ppm quantisation, 3 ppm first year ageing.
    residual = 1 + 2e6 / (32768 * 100) + 0.5 + 3
    out.hi('T2', 'trimmed at 25 C', residual * 0.0864, 2, 's/day', XTAL + ' 100s trim, retain across resets')


def signals(out, low):
    # Report voltage at pack connector during discharge and charge.
    error = 20 + 0.625 + 105 * (path('BAT') + 0.10)  # 19-6171 p2, half LSB + return/lead allowance
    out.hi('IO14', 'steady gauge 16x average', error, 50, 'mV', GAUGE + ' 100 mohm harness/return')
    out.info(
        'IO14',
        'nominal copper estimate',
        20 + 0.625 + 105 * (nominal['BAT'] + 0.002 * vias['BAT'] + 0.1),
        '<=',
        50,
        'mV',
        GAUGE + ' 35/17.5 um Cu',
    )
    out.hi(
        'IO14',
        'quiet sample after steady 5mA',
        20 + 0.625 + 5 * (path('BAT') + 0.10),
        50,
        'mV',
        GAUGE + ' wake, wait 16 x 250ms (+3.5%), hibernate interval 45s',
    )
    for i in (6, 7):
        vol = 0.4 + (HIGH - 0.4) * r(i, 1) / (11000 + r(i, 1))
        out.hi('IO14', f'R{i} STAT low', vol, 0.3 * low, 'V', BQ + ' T6-2 charging H/L only with BAT')
        out.lo('IO14', f'R{i} STAT high', low - (16000 + r(i, 1)) * 1e-6, 0.7 * low, 'V', BQ)
    for line, series, pull in [('SDA', 30, 32), ('SCL', 31, 33)]:
        # 60 pF MAX17048, 10 pF per remaining device (UM10204
        # Fast mode), route on both sides of the series resistor.
        count = sum(p.startswith('U') for p in nets()[line])
        bus = 60 + 10 * count + pf(line) + pf(line + '_MCU')
        src = f'19-6171 p3, UM10204 T10 {bus:.1f}pF'
        rise = math.log(7 / 3) * (r(pull, 1) + r(series, 1)) * bus * 0.001
        out.hi('B7', line + ' 400 kHz rise', rise, 300, 'ns', src)
        out.hi('B7', line + ' 100 kHz rise', rise, 1000, 'ns', src)
        out.hi('B7', line + ' sink current', ma(HIGH, pull), 3, 'mA', src)
        current = HIGH / (r(pull, -1) + r(series, 1) + R_HIGH)
        out.hi('B7', line + ' VOL high drive model', current * (R_HIGH + r(series, 1)), 0.4, 'V', ALS)
        out.hi('B7', line + ' VOL guaranteed', 0.4 + current * r(series, 1), 0.4, 'V', ALS + ' / ' + GPIO)
        out.lo('B7', line + ' high', low - 6e-6 * r(pull, 1), 0.8 * low, 'V', 'DocID029682 T5, 1uA per input')
    # nRF52840 PDMCLKCTRL 1280K, RATIO 80, standard mode.
    clk = 32 / 25
    out.bounds('IO9', 'PDM clock', clk, clk, 1, 3.3, 'MHz', MIC + ' 4413_417 PDM')
    out.bounds('IO9', 'PDM duty', 12 / 25 * 100, 13 / 25 * 100, 40, 60, '%', MIC)
    out.lo('IO9', 'sample rate', clk * 1000 / 80, 16, 'kHz', MIC)
    out.hi(
        'IO9',
        'clock edge',
        math.log(9) * (R_HIGH + r(36, 1)) * (pf('MIC_CK') + 15) * 0.001,
        25,
        'ns',
        MIC + ' 15pF pin',
    )
    out.lo('IO9', 'clock high', low - 0.4, 0.65 * low, 'V', MIC)
    out.hi('IO9', 'clock low', 0.4, 0.35 * (low - MIC_DROP), 'V', MIC)
    out.lo('IO9', 'DATA high', 0.7 * (low - MIC_DROP), 0.7 * low, 'V', MIC + ' / ' + MCU)
    out.hi('IO9', 'DATA low', 0.3 * low, 0.3 * low, 'V', MIC + ' / ' + MCU)
    out.hi(
        'IO9',
        'DATA settling',
        50 + math.log(9) * (r(35, 1) + R_STD) * (pf('MIC_DATA') + 10) * 0.001,
        1000 * 0.48 / clk,
        'ns',
        MIC + ' T6, 10pF pin',
    )
    out.hi('IO9', 'CLK above MK1 supply', MIC_DROP, 0.3, 'V', MIC)
    out.lo('IO9', 'startup discard', 25, 20, 'ms', MIC + ' modes of operation')
    if SWITCH_MIC:
        out.hi('E6', 'CLK high with MK1 off', HIGH, 0.3, 'V', MIC)
        out.hi('E6', 'DATA high with MK1 off', HIGH, 0.3, 'V', MIC)
    out.lo(
        'IO13',
        'U12 OUT high',
        low - 0.4 - IR_MA * r(40, 1) / 1000 - 0.25 - 1e-6 * (r(41, 1) + 33000),
        0.7 * low,
        'V',
        RX + ' allow 1uA leakage',
    )
    out.hi(
        'IO13',
        'U12 OUT settling',
        math.log(9) * (r(41, 1) + 33000 * 1.5) * (pf('IR_RX') + 10) * 1e-6,
        1e6 / 38000,
        'us',
        RX + ' one carrier cycle, 10pF pin',
    )
    for i in (16, 17):
        for state, rail in [('powered', low), ('off', 0)]:
            # Worst possible injection (ideal short to rail), then
            # bound forward drop at the next higher sheet test current.
            inj = ma(3.3 - rail, i)
            vf = (0.32 if inj <= 1 else 0.40) + 0.05
            out.hi('E4', f'R{i} {state} probe current', inj, 200, 'mA', BAT54 + ' DC')
            out.hi('E4', f'R{i} {state} over rail', min(3.3 - rail, vf), 0.3, 'V', BAT54 + ' +50mV cold vs ' + MCU)
        out.hi(
            'B9',
            f'R{i} SWD settling 1MHz',
            math.log(9) * r(i, 1) * (10 + 10 + 50) * 0.001,
            500,
            'ns',
            BAT54 + ' 10p+10p pin+50p cable',
        )
    out.hi(
        'E4',
        'off SWD possible backfeed',
        sum(ma(3.3, i) for i in (16, 17)),
        0,
        'mA',
        'no rail sink guaranteed, disconnect probe before off',
    )


def stress(out, low):
    # Continuous fault power in each actual resistor, not a pulse
    # rating. BZ series pair is DC blocked. At high frequency allow
    # full supply across pair. C26 bleeder sees bridge reversal.
    currents = led(SYS_MAX)
    for i, limit, src in [
        (47, 40, WHITE),
        (48, 40, WHITE),
        (49, 70, IR),
        (50, 30, RGB),
        (51, 20, RGB),
        (52, 20, RGB),
    ]:
        out.hi('E6', f'D{ {47: 9, 48: 10, 49: 11}.get(i, 12) } channel {i} continuous', currents[i], limit, 'mA', src)
    out.hi('E6', 'D11 junction', 45 + 390 * HIGH * currents[49] / 1000, 100, 'C', IR)
    out.hi('E6', 'D9/10 junction', 45 + 64 * SYS_MAX * max(currents[47], currents[48]) / 1000, 105, 'C', WHITE)
    for i, limit in [(50, 75), (51, 82), (52, 80)]:
        out.hi('E6', f'R{i} RGB die', SYS_MAX * currents[i], limit, 'mW', RGB)
    for q, current in enumerate(
        [
            currents[47] + currents[48],
            currents[49],
            currents[50],
            currents[51],
            currents[52],
            ma(VBUS_MAX, 12),
            HIGH / 11,
        ],
        1,
    ):
        if f'Q{q}' not in PARTS:
            continue
        out.hi('E6', f'Q{q} drain on', current, 450, 'mA', FET + ' at 85 C')
        out.hi('E6', f'Q{q} Vgs', HIGH if q <= 5 else VBUS_MAX, 6, 'V', FET)
        out.hi('E6', f'Q{q} Vds', VBUS_MAX, 20, 'V', FET)
        # Include linear operation at half rail (maximum power transfer).
        out.hi(
            'E6',
            f'Q{q} power',
            max(current**2 * RON / 1000, VBUS_MAX * current / 4),
            140,
            'mW',
            FET + ' half 25 C rating',
        )
    if DRIVER:
        watts = ((SYS_MAX - 2.4) * (currents[47] + currents[48]) + 0.75 * SYS_MAX) / 1000
        out.hi('E6', 'U13 junction', 45 + watts * 400, 125, 'C', CAT + ' allow 400 K/W')
    for ref, part in PARTS.items():
        if not ref.startswith('R'):
            continue
        i = int(ref[1:])
        voltage = HIGH
        if i in (1, 2, 8, 9, 10, 11, 12, 13):
            voltage = VBUS_MAX
        elif i in (3, 4, 5, 14):
            voltage = SYS_MAX
        elif i in (16, 17):
            voltage = 3.3
        elif i in (37, 38):
            voltage = HIGH * r(i, 1) / (r(37, -1) + r(38, -1))
        elif i == 39:
            voltage = 2 * HIGH
        elif i in currents:
            voltage = currents[i] * r(i, -1) / 1000
        elif i == 40:
            voltage = r(i, 1) * IR_MA / 1000
        elif i == 54:
            voltage = 0.63
        elif i == 36 and not SWITCH_MIC:
            voltage = 0  # DC to powered CMOS input
        power = voltage**2 * 1000 / r(i, -1)
        out.hi('E6', f'{ref} {part.item.value}', power, 62.5, 'mW', part.item.maker + ' 0402 1/16 W')
    # UBX-19033353 T2,10. No absolute GPIO current table. Compare
    # to characterized drive, flag unbounded push-pull conflicts.
    slow = {f'P0.{n:02}' for n in [2, 3, 9, 10, 28, 29, 30, 31]} | {
        f'P1.{n:02}' for n in [1, 2, 3, 4, 5, 6, 7, 10, 11, 12, 13, 14, 15]
    }
    faults = {
        'STAT1': 6,
        'STAT2': 7,
        'KEY1': 18,
        'KEY2': 19,
        'KEY3': 20,
        'SDA_MCU': 30,
        'SCL_MCU': 31,
        'MOTION_INT': 34,
        'MIC_DATA': 35,
        'IR_RX': 41,
    }
    if 'R55' in PARTS:
        faults['USB_N'] = 55
    if 'R53' in PARTS:
        faults['COM_SENSE'] = 53
    for pin in MODULE:
        net = pin['net']
        if net == '-' or pin['mode'] in ('power', 'crystal', 'debug'):
            continue
        limit = 0.5 if pin['pin'] in slow else 5
        if net in faults:
            current = ma(HIGH, faults[net])
        elif net == 'USB_N':
            out.proof('E6', 'USB_N direct short via Q7', False, GPIO + ' no short limit')
            continue
        elif net == 'IR_EN':
            current = IR_MA
        elif net == 'MIC_EN':
            current = MIC_MA
        else:
            pulls = [
                int(ref[1:])
                for ref, p in PARTS.items()
                if ref.startswith('R') and net in p.nets.values() and set(p.nets.values()) & {'GND', 'V3'}
            ]
            current = sum(ma(HIGH, i) for i in pulls)
        out.hi('E6', pin['pin'] + ' ' + net + ' DC demand', current, limit, 'mA', GPIO + ' UBX T2')
    out.hi('E6', 'U12 OUT when IR_EN low', HIGH, 0.3, 'V', RX + ' IR_RX driven high through R41')
    out.hi('E6', 'U12 sink contention', ma(HIGH, 41), 5, 'mA', RX)
    out.hi('E6', 'U2 STAT contention', max(ma(HIGH, i) for i in (6, 7)), 20, 'mA', BQ)
    out.hi('E6', 'U5 SDA contention', ma(HIGH, 30), 20, 'mA', GAUGE)
    out.hi('E6', 'U6 output continuous', ma(HIGH, 25), 50, 'mA', BUF)
    out.lo('E6', 'gate high drive', low - 0.4, 1.8, 'V', FET)
    out.hi('E6', 'gate low forced', 0.4, 0.5, 'V', FET + ' Vth at 250uA')
