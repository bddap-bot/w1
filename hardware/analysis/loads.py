"""Sleep ledger, light and sound. Range/life checks include B7 reserve."""

import math

from . import (
    ACC,
    AH,
    ALS,
    BAR,
    BQ,
    BUF,
    CAT,
    COMP,
    FET,
    GAUGE,
    HIGH,
    IR,
    IR_DUTY,
    LCD,
    LDO,
    MAG,
    MCU,
    MIC,
    MIN_AH,
    PACK,
    PIEZO,
    RGB,
    RX,
    SPARE,
    SYS_MAX,
    V3,
    WHITE,
    cap,
    length,
    r,
)
from .display import FRAME, SENSE
from .power import CPU, PZT_NF, RON, SWITCH_MIC, TONE, led, white_ma

WINDOW = 0.5  # specified stress case, no lens
FILM, POLYESTER = 0.80, 0.85  # case acceptance targets D8..11 and D12/U11
TEN_MIN = 10 / 60


def sleep(out, fractions):
    usable, typical, alternative = fractions
    # All units uA. 25 C. Inputs driven to rails, no USB/debug, no
    # held key. Disable internal STAT pulls except when sampling.
    # Budget leakage explicitly when data sheets omit typical values.
    ledger = [
        ('U1 system on full RAM + LFXO', 2.35 + 0.23, MCU + ' T12'),
        ('U2 battery', 4, BQ),
        ('U3 + EN R14', 2 + 0.1, LDO),
        ('U4/Q6 R1-5 R8-13 R56 USB dead', 0, 'circuit.py no feed'),
        ('U5 hibernate, reset enabled', 4, GAUGE),
        ('U6 ICC', 0.08, BUF + ' Fig 5-1 upper graph scale, rail inputs'),
        ('U6 select ramp', 500 * FRAME / 60, BUF + ' delta ICC during transfers'),
        ('U14 unpowered', 0, 'all MIC pins low, no bias'),
        ('U13 shutdown', 1, CAT + ' max'),
        ('U7 quiescent', 0.335, COMP),
        ('R26..28 worst divider', V3 * 1e6 / (r(26) + 1 / (1 / r(27) + 1 / r(28))), 'circuit.py'),
        ('R29/C19 and panel COM', 65 * V3 * (cap(19) / 3 + 0.00005), LCD + ' CVf, 50 pF'),
        ('R22 DISP held high', V3 * 1e6 / r(22), 'circuit.py'),
        ('U8 power down', 0.05, ACC),
        ('U9 power down', 0.9, BAR),
        ('U10 power down', 1.5, MAG),
        ('U11 shutdown', 0.8, ALS),
        ('MK1 off/stopped clock', 0 if SWITCH_MIC else 12, MIC),
        ('J3 hold + 1 frame/minute', (12 + (50 - 12) / 60) / V3, LCD + ' T6-4'),
        ('U1 minute draw + 10 ms compute', CPU * 1000 * (FRAME + 0.010) / 60, MCU),
        ('R53 COM sense', 0.1 if SENSE else 0, 'allow 0.1 input leakage'),
        ('R21/23/24 serial active', sum(V3 * 1e6 / r(i) for i in (21, 23, 24)) * FRAME / 60, 'circuit.py'),
        ('U12 off/D8/BZ1 R37..41', 0.1, 'both bridge pins and IR_EN low, allow 0.1'),
        ('D4..7 D13/14 leakage', 0.6, 'allow 0.1 each at low bias; D7 at 0 V'),
        ('Q2..5 off drains/R43..52', 0.4, FET + ' 100 nA each, gates grounded'),
        ('Q7 USB_N pull', 0.1, FET + ' off drain'),
        ('R6/7 STAT and R15 RESET', 0.3, 'allow 0.1 per input, STAT pulls off'),
        ('R18..20 open switches', 0.3, 'allow 0.1 per pull'),
        ('U5 SCL/SDA low detection', 0.4, GAUGE + ' Note 5, always present'),
        ('R30..35 bus, motion, mic', 1, 'allow 0.1 per other I2C pad, IRQ low, CLK stopped'),
        ('PCM + MLCC/board leakage', 4, 'allow PCM 3, insulation 1'),
        ('cell self discharge', AH * 1000 * 0.03 / (30 * 24), 'allow 3%/month at 25 C'),
    ]
    print('T3 25 C average in uA')
    for label, current, src in ledger:
        print(f'  {label:36} {current:7.3f}  {src}')
    total = sum(i for _, i, _ in ledger)
    out.info(
        'T3',
        'wake interval incl COM waits',
        100,
        '>=',
        FRAME * 1000,
        'ms',
        'sleep between bursts, use measured phase',
    )
    out.info(
        'T3',
        'max extra awake per min',
        60 * (AH * typical * 1000 / (60 * 24 * SPARE) - total) / CPU,
        '>=',
        0,
        'ms',
        MCU + ' extra CPU time only',
    )
    out.hi('T3', 'average current', total, AH * typical * 1000 / (60 * 24 * SPARE), 'uA', PACK + ' typ curve')
    out.lo('T3', 'typ usable runtime', AH * typical * 1000 / total / 24, 60 * SPARE, 'days', PACK + ' BU-409 T2')
    out.info(
        'T3',
        'steeper capacity sensitivity',
        AH * alternative * 1000 / total / 24,
        '>=',
        60 * SPARE,
        'days',
        'BU-808 T4 text, same allowances',
    )
    for label, charge in [('rated', AH), ('minimum', MIN_AH), ('min usable', MIN_AH * usable)]:
        out.info('T3', label + ' runtime', charge * 1000 / total / 24, '>=', 60 * SPARE, 'days', PACK + ' +25%')


def light(out, floor, low, usable):
    # CUW Y3SH.B2 lowest GF bin 3.26 cd typical @20 mA. Use
    # constant 20 mA Vf (conservative below that current), linear
    # optical scaling, 60 mV cold and 15% hot/soak intensity loss.
    # Differential drain drop shared by both branches.
    for name, vf in [('cold typ', 2.85 + 0.060), ('high bin', 3 + 0.060)]:
        out.lo('IO11', name + ' sink headroom', floor - vf, 0.050 * 2, 'V', CAT + ' 2x typical dropout')
        amps = 2 * (white_ma() if name == 'cold typ' else white_ma(-1)) * 0.001
        if floor - vf < 0.100:
            amps = 0  # no lower bound outside regulation
        out.lo(
            'IO11',
            name + ' white current',
            amps * 1000,
            5 * SPARE * 0.25 * 20 / (WINDOW * 3.26 * 0.85),
            'mA',
            WHITE + ' 50% window, 15% soak loss',
        )
        for trans in (WINDOW, FILM):
            lux = amps / 0.020 * 3.26 * trans / 0.5**2
            label = f'{name} {trans:.0%}'
            out.lo('IO11', label + ' initial', lux, 5 * SPARE, 'lx', WHITE + ' 50 cm')
            out.lo('IO11', label + ' after 10 min', lux * 0.85, 5 * SPARE, 'lx', WHITE + ' held above cutoff')
    q = (sum(led(SYS_MAX)[i] for i in (47, 48)) + 1) * TEN_MIN
    out.lo(
        'IO11',
        '10 min from 10% usable',
        0.10 * MIN_AH * usable,
        q * SPARE,
        'mAh',
        PACK + ' white + 1mA, reserve above cutoff',
    )
    out.info(
        'IO11', 'minimum usable at start', 100 * q * SPARE / (MIN_AH * usable), '<=', 100, '%', PACK + ' above cutoff'
    )
    out.info('IO11', 'at cutoff remaining time', 0, '>=', 10, 'min', 'no discharge budget below loaded floor')

    # Vishay 84209 figs 3,6,7: conservatively retain 70% of linear
    # scaling. TSOP38238 NEC threshold, peak carrier, 50% duty.
    # AC-coupled Q2 gate. Solve the periodic high-pass recurrence
    # at the end of the high interval. A long burst is harder than
    # a single pulse. DS31783 p2 Ciss doubled, IGSS at 4.5V.
    duty = IR_DUTY
    period = 1e6 / 38000
    gate = 2 * 60.67e-6
    tau = r(43, -1) * (cap(32, -1) + gate)
    retain = math.expm1(-(1 - duty) * period / tau) / math.expm1(-period / tau) * math.exp(-duty * period / tau)
    factor = retain * cap(32, -1) / (cap(32, -1) + gate)
    leak = 1e-6 * r(43, 1)
    for name, swing in [('specified', low - 0.8), ('80 ohm model', low - 2 * 80 * (HIGH / r(43, -1) + 1e-6))]:
        out.lo('IO13', 'Q2 gate ' + name, swing * factor - leak, 1.8, 'V', FET + ' / ' + MCU + f' {duty:.0%} duty')
    out.hi('E6', 'IR gate negative excursion', HIGH + leak, 6, 'V', FET)
    out.hi(
        'E6',
        'IR stuck to Vth',
        r(43, 1) * (cap(32, 1) + gate) * math.log(HIGH / (0.5 - leak)) / 1000 if leak < 0.5 else math.inf,
        1000,
        'ms',
        FET + ' 1s screen, LED checked even at DC',
    )
    ir_ma = 1000 * max(0, low - 1.6) / (r(49, 1) + RON)
    intensity = 0.7 * 90 * ir_ma / 70 * duty / 0.5  # linear duty penalty, requires Vgs >=1.8
    specified_gate = (low - 0.8) * factor - leak
    for trans in (WINDOW, FILM):
        reach = math.sqrt(intensity * trans / 0.25)
        out.info('IO13', f'TX if Vgs >=1.8 {trans:.0%}', reach, '>=', 3 * SPARE, 'm', IR + ' / 82491 p2')
        out.lo(
            'IO13',
            f'TX qualified range {trans:.0%}',
            reach if specified_gate >= 1.8 else 0,
            3 * SPARE,
            'm',
            IR + ' no Rds credit below 1.8V',
        )
    out.info(
        'IO13', 'conditional TX at 3 m', intensity * WINDOW / 3**2, '>=', 0.25 * SPARE**2, 'mW/m2', IR + ' / 82491 p2'
    )
    # Ordinary TSAL6200, 100 mA peak. VEMD2023SLX01 reverse
    # light current 7 uA at 10 W/m2, allow 20% for bias/spectrum.
    # 0.23 mm2 x mW/m2 = nW. 10 uA typical at 10 W/m2,
    # responsivity already incorporates the size of D8.
    for trans in (WINDOW, FILM):
        typ = 72 * trans
        minimum = math.sqrt(40 * trans * 0.7 * 0.8 / 10)
        out.row(
            'IO13',
            f'RX min derated range {trans:.0%}',
            minimum,
            '>=',
            SPARE,
            'm',
            RX + ' / 81010, 83493',
            diagnostic=trans != FILM,
        )
        out.lo('IO13', f'38 kHz RX range {trans:.0%}', math.sqrt(typ / 10), SPARE, 'm', RX + ' / 81010 p2')
        out.lo(
            'IO13',
            f'D8 typical power {trans:.0%}',
            typ * 0.23,
            10 * 0.23 * SPARE**2,
            'nW',
            '81010 p2, 83493 T2, U12 at 100uA DC',
        )
        out.lo('IO13', f'U12 typical {trans:.0%} vs 3x', typ * 1, 3 * 10, 'nA', RX + ' 100uA background')
        out.info(
            'IO13', f'U12 min light {trans:.0%}', 40 * trans * 0.7, '>=', 10, 'nA', RX + ' 81010 / 83493 at test bias'
        )
        out.info(
            'IO13',
            f'U12 derated {trans:.0%}',
            40 * trans * 0.7 * 0.8,
            '>=',
            10,
            'nA',
            RX + ' allow 20% spectrum/bias',
        )
    received = 40 * WINDOW / 1**2
    out.info(
        'IO13',
        'D8 min incident power 1 m',
        received * 0.23,
        '>=',
        10 * SPARE**2 / (0.7 * 0.8) * 0.23,
        'nW',
        'Vishay 81010 p2 / 83493 pp1-2',
    )
    photo = received * 0.7 * 0.8
    for name, threshold in [('dark', 0.8), ('100uA background', 10)]:
        out.info('IO13', 'U12 min ' + name, photo, '>=', SPARE**2 * threshold, 'nA', RX + ' 38 kHz')
    out.info('IO13', 'D8 recommended area', 0.23, '>=', 2.3, 'mm2', RX + f' PHOTO {length["PHOTO"]:.2f} mm')
    # Visibility proxy: 1 mcd at window per colour, not a specified
    # contrast. Kingbright typical axes and Vf, +0.1 V for cold.
    for name, i, vf, axis in [('R', 50, 1.8, 15), ('G', 51, 2.65, 90), ('B', 52, 2.65, 10)]:
        ma = 1000 * max(0, floor - vf - 0.1) / (r(i, 1) + RON)
        for trans in (WINDOW, POLYESTER):
            out.info(
                'IO12',
                f'{name} visible proxy {trans:.0%}',
                axis * ma / 2 * trans,
                '>=',
                SPARE,
                'mcd',
                RGB + ' 1mcd proxy',
            )
    out.proof('IO12', 'front contrast', False, 'need ambient and aperture attenuation')
    # Friis at upper band edge, allow 2 dB per antenna and 20 dB
    # additional body/indoor loss. Assume symmetric phone at 0 dBm.
    rx = -4 - 20 - 20 * math.log10(4 * math.pi * 5 * SPARE * 2480e6 / 299792458)
    out.lo('IO3', 'BLE both ways at 6.25 m', rx, -96, 'dBm', MCU + ' symmetric phone, 24dB budget')
    out.lo('IO8', 'dark floor resolution', 1, 4 * 0.003 / POLYESTER * SPARE, 'lx', ALS + ' 3 dark counts +1, 400ms')
    out.lo(
        'IO8',
        'range at minimum gain',
        65535 * 0.003 * 8 * 4 * 8 * 3 / POLYESTER,
        1e5 * SPARE,
        'lx',
        ALS + ' 85% film 50ms x0.5 DG1 SENS1, 100klx proxy',
    )
    # IEC 62471 table 6.1, unobstructed 200 mm. No concentrating
    # optics. IR >850 nm: corneal limit controls per Vishay 81935 p6.
    # Small RGB source: bound weighted blue by ALL electrical watts
    # into Lambertian hemisphere, factor two for axial concentration.
    currents = led(SYS_MAX)
    out.hi(
        'W5', 'IR exempt screen', 0.090 * (currents[49] / 70) * 2 / 0.2**2, 100, 'W/m2', IR + ' x2, Vishay 81935 p6'
    )
    out.hi('W5', 'RGB angular diameter', math.hypot(1.6, 0.8) / 200, 0.011, 'rad', RGB + ' IEC 62471 T6.1')
    out.hi(
        'W5',
        'RGB small source RG0/1',
        2 * SYS_MAX * sum(currents[i] for i in (50, 51, 52)) * 0.001 / (math.pi * 0.2**2),
        1,
        'W/m2',
        'IEC 62471 T6.1, model only',
    )
    out.hi('IO11', 'U13 sink current', max(currents[47], currents[48]), 40, 'mA', CAT)
    out.lo('IO11', 'EN low for full scale reset', 6, 5, 'ms', CAT + ' then steady high, no PWM')
    out.hi('W5', 'white exempt each', max(currents[47], currents[48]), 40, 'mA', WHITE + ' Notes IEC exempt')
    out.proof('W5', 'finished optical risk group', False, 'need assembly radiance incl both whites and window')


def sound(out, low):
    # At the fundamental, complex voltage divider with the parallel
    # bleed and both drivers. Scale the maker's square-wave measurement.
    omega = 2 * math.pi * TONE
    z = 1 / (1 / r(39, -1) + 1j * omega * PZT_NF * 1.5e-9)
    series = r(37, 1) + r(38, 1) + 2 * 80 + 1 / (1j * omega * cap(26, -1) * 1e-6)
    peak = low * abs(z / (series + z))
    out.hi('E6', 'BZ1 worst reversal', 2 * HIGH, 12.5, 'Vpk', PIEZO)
    out.hi('E6', 'BZ1 steady DC', 0, 0, 'V', 'C26 blocks, R39 discharges')
    out.lo(
        'IO10',
        '4 kHz bridge at 10 cm',
        65 + 20 * math.log10(peak / 1.5) - 10,
        55 + 20 * math.log10(SPARE),
        'dBA',
        PIEZO + f' {peak:.2f} Vpk, allow 10 dB case',
    )
