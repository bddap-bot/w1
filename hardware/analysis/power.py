"""Supply envelopes, current paths, charge control and heat."""

import math

from circuit import PARTS
from . import (
    ACC,
    BIAS,
    SAMSUNG,
    AH,
    ALS,
    BAR,
    BQ,
    BUF,
    CAT,
    COMP,
    CUTOFF,
    FET,
    FULL,
    GAUGE,
    HIGH,
    IR,
    IR_DUTY,
    LCD,
    LDO,
    LOW,
    MAG,
    MCU,
    MIC,
    MIN_AH,
    PACK,
    RX,
    SYS_MAX,
    TMP,
    USB,
    V3,
    VBUS_MAX,
    VBUS_MIN,
    bulk,
    cap,
    caps,
    dist,
    drive,
    path,
    pf,
    r,
    value,
)

# SLUSF65B table 6-1. Min and max actual ILIM from §5.5.
HOT = {1620: 36, 1870: 38, 2150: 40, 2490: 42, 2870: 44, 3320: 46}[r(9)]  # SBOS904A T7-1
VSET, ILIM, ILIM_MAX = {
    18000: (4.2, 450, 498),
    24000: (4.2, 80, 98),
    100000: (4.1, 995, 1100),
    130000: (4.1, 450, 498),
    9100: (4.05, 450, 498),
}[r(3)]
CV_MIN, CV_MAX = VSET * 0.995, VSET * 1.005
BAT_PEAK = 1.1 * CV_MAX  # allow 10% when U2 cycles without battery
SYS_PEAK = 4.5 * 1.06  # SLUSF65B §6.3.7.4
# §5.5 ICHG_ACC encompasses KISET spread (285..315 A ohm).
CC_MIN, CC_MAX = 300e3 * 0.90 / r(4, 1), 300e3 * 1.10 / r(4, -1)
TERM_MIN, TERM_MAX = 0.1 * CC_MIN * 0.80, 0.1 * CC_MAX * 1.2  # extend -15/+10% at 150 mA
PRE_MIN, PRE_MAX = 0.2 * CC_MIN * 0.9, 0.2 * CC_MAX * 1.1
# DS31783 p2. 1.8 V Rds(max), +50% hot.
RON = 0.7 * 1.5
# Allow one full BQ path R even at lighter currents, +50% low V, hot.
BAT_R = path('BAT') + path('SYS') + 0.14 * 1.5 + 0.10  # allow harness/return
USB_R = path('VBUS') + path('SYS') + 0.47 * 1.5 + 0.05
CPU = 3.3  # UBX T1 DCDC mA, 64 MHz flash
RADIO = 4.8  # UBX T1, firmware cap 0 dBm
SWITCH_MIC = 'MIC_EN' in PARTS['MK1'].nets.values()
IR_STD = drive('IR_EN') == 0.5
IR_DROP = 0.4  # UBX T10
MIC_DROP = 0.4 if SWITCH_MIC else 0
IR_MA, MIC_MA = 0.45 * 1.25, 0.5 * 1.5  # 82748 p2 and DS-000357 T2 with supply allowance


def white_ma(corner=0):
    # CAT4002A/D p3, VRSET +/-5%, allow +/-5% mirror ratio
    # (typical current accuracy 1%), +/-5% channel matching.
    return 125 * (0.60 + 0.03 * corner) * 1000 / r(47, -corner) * (1 + 0.05 * corner) ** 2


PZT_NF = 9  # Murata Piezoelectric Sound Components, SMD table PKMCS0909E4000
TONE = 4000  # VPPT-BUZJ083-D p2


def ma(volts, i):
    return 1000 * max(0, volts) / r(i, -1)


def led(sys):
    # Upper current screen. Allow lower knees at small I and high T
    # than 20 mA white Vf min 2.70, IR typ 1.5 at 70 mA, RGB typ
    # 1.8/2.65 at 2 mA. Ignore FET drop here.
    white = {i: white_ma(1) for i in (47, 48)}
    return {**white, 49: ma(HIGH - 1, 49), 50: ma(sys - 1.4, 50), 51: ma(sys - 2.1, 51), 52: ma(sys - 2.1, 52)}


def all_on(out):
    # Budget sustained DC or maximum average switching. Simultaneous
    # edge charge is additional (step below). No GPIO contention here.
    loads = {
        'U1 CPU + TX': ((CPU + RADIO) * 1.5, MCU + ' DCDC +50%'),
        'U1 PDM/SPI/TWI/PWM clocks': (3, 'allow 3 mA beside CPU'),
        'U6/U7 + LCD COM peaks': (2, LCD + ' T6-4 130 uW @1 Hz, allow 2 mA'),
        'U8': (0.09 * 2, ACC + ' x2'),
        'U9': (0.012 * 200 * 1.5, BAR + ' 1 Hz scaled to 200 Hz +50%'),
        'U10': (1.13 * 1.5, MAG + ' 100 Hz cancel +50%'),
        'U11': (1, ALS),
        'U12': (IR_MA, RX + ' +25% at 3 V'),
        'MK1': (MIC_MA, MIC + ' standard +50% supply'),
        'U14 switching': (0.010 + HIGH * 1.28 * 0.08, BUF + ' ICC + 80pF on clock, 1.28MHz'),
        'D11 continuous': (led(0)[49], IR + ' allow 1 V'),
        'gate PWM': (0.737e-6 * (38000 + 4 * 9000) * 2, FET + ' 737 pC x2, 38 kHz IR, 9 kHz others'),
        'BZ1 bridge': (4 * HIGH * PZT_NF * 1.5e-6 * TONE, '4CVf, Murata 9 nF +50%'),
        'SDA/SCL, gates, LCD, RESET': (
            sum(ma(HIGH, i) for i in (15, 21, 22, 23, 24, 32, 33, 43, 44, 45, 46)),
            'circuit.py pulls',
        ),
        'keys/USB/STAT pulls': (6 * HIGH / 11, MCU + ' 11k min'),
    }
    total = sum(x for x, _ in loads.values())
    print('V3 simultaneous loads in mA (0..45 C)')
    for name, (load, src) in loads.items():
        print(f'  {name:31} {load:7.3f}  {src}')
    out.hi('E3', 'V3 continuous', total, 600, 'mA', LDO)
    return total


def supply(out, load):
    # Include linear regulator, gauge and charger. 1 mA extra covers
    # EN, LDO ground current at load, leakage and status.
    def draw(sys):
        return load + 0.5 * 1.5 + sum(v for i, v in led(sys).items() if i != 49) + 1 + 0.040 + 0.005

    for name, volts in [('cutoff', CUTOFF), ('full', CV_MAX)]:
        out.hi('E3', 'pack all on ' + name, draw(volts), AH, 'mA', PACK + ' 1C')
    out.bounds('E3', 'U13 supply', CUTOFF - draw(CUTOFF) * BAT_R / 1000, SYS_MAX, 2.4, 5.5, 'V', CAT)
    out.lo('E3', 'U13 EN high', LOW - 0.4, 1.3, 'V', CAT)
    out.hi('E3', 'U13 EN low', 0.4, 0.4, 'V', CAT)
    usb_load = draw(SYS_MAX)
    # U2 input IQ 1 mA, allow 1 mA for thermostat, dividers and gates.
    for name, extra in [
        ('absent (BAT cycles)', CC_MAX),
        ('short/tripped', 7 * 1.5),
        ('precharge', PRE_MAX),
        ('fast', CC_MAX),
    ]:
        current = usb_load + extra + 2
        out.hi('E3', 'USB ' + name, current, ILIM, 'mA', BQ + ' trickle typ +50%')
        out.hi('E2', 'USB ' + name + ' legacy', current, 100, 'mA', USB + ' unconfigured unit load')
        out.hi('E2', 'USB ' + name + ' default', current, 500, 'mA', USB + ' 500 mA source')
    out.info('E2', 'hardware ILIM vs 500 mA', ILIM_MAX, '<=', 500, 'mA', BQ + ' startup exposure')
    vin = VBUS_MIN - (usb_load + 2 + CC_MAX) * USB_R / 1000
    at_pin = VBUS_MIN - (usb_load + 2 + CC_MAX) * path('VBUS') / 1000
    out.lo('E2', 'VINDPM near CV', at_pin, CV_MAX + 0.33 * 1.25, 'V', BQ + ' tracking +25%, termination inhibited')
    out.lo('E2', 'exit sleep near CV', at_pin, CV_MAX + 0.262, 'V', BQ + ' conservative after path')
    out.lo('E5', 'flat VINDPM', at_pin, 3.6 + 0.15, 'V', BQ + ' §6.3.1 allow 150 mV')
    out.lo('E2', 'DPPM near CV', vin, CV_MAX + 0.1 * 1.5, 'V', BQ + ' allow +50%')
    out.bounds('E3', 'U2 IN', at_pin, VBUS_MAX, 3.6, 5.5, 'V', BQ)
    out.bounds('E3', 'U2 BAT (pack)', CUTOFF, CV_MAX, 2.2, 4.6, 'V', BQ)
    out.bounds('E3', 'U5 BAT (pack)', CUTOFF, CV_MAX, 2.5, 4.5, 'V', GAUGE)
    out.lo('E5', 'U5 absent/tripped', 0, 2.5, 'V', GAUGE + ' require bus release')
    out.lo('E3', 'U2 battery UVLO', CUTOFF - draw(CUTOFF) * BAT_R / 1000, 3 + 0.15, 'V', BQ + ' allow 150 mV')
    # DS9080-07 has only a 600 mA max dropout spec. Also report a
    # resistive estimate, keeping the 2% definition and 25% hot allowance.
    dropout = 0.53 * 1.25 * load / 600 + 0.02 * V3

    # I*t/C, allow 10 us open loop, ESR 50 mOhm. Charge IR_VS
    # and VOSC simultaneously from empty, plus piezo reversal and gates.
    def switched(i, ohms):
        c = cap(i, 1)
        return HIGH * c * (1 - math.exp(-10 / (ohms * c)))

    q_edge = switched(27, r(40, -1)) + switched(18, r(25, -1))
    if SWITCH_MIC:
        q_edge += switched(25, 1)  # full charge, no guaranteed minimum driver R
    q_edge += (cap(17, 1) + 0.002 * 1.5 * PZT_NF) * HIGH + 5 * 0.001474
    vstep = (load * 0.010 + q_edge) / bulk('V3') + load * 0.05 / 1000
    sstep = usb_load * (0.010 / bulk('SYS') + 0.05 / 1000)
    floor = CUTOFF - draw(CUTOFF) * BAT_R / 1000
    rails = {
        'battery': floor,
        'USB absent': min(vin, 4.5 * 0.98),
        'USB flat': min(vin, 3.8 - 0.2),
    }  # VMINSYS typ minus 200 mV
    worst = HIGH
    for name, sys in rails.items():
        out.bounds('E3', name + ' U3 SYS', sys, SYS_MAX, 1.2, 5.5, 'V', LDO)
        out.lo('B7', name + ' headroom spec', sys - HIGH, 0.53, 'V', LDO + ' 600 mA, 25 C')
        out.lo('E3', name + ' headroom model', sys - HIGH, dropout, 'V', LDO + ' scaled +25%')
        out.lo('E3', name + ' SYS step', sys - sstep, HIGH + dropout, 'V', '10 us, 50 mOhm')
        static = min(LOW, sys - dropout) - load * path('V3') / 1000
        out.lo('E3', name + ' static V3', static, 2.7, 'V', LCD)
        step = min(static, sys - sstep - dropout - load * path('V3') / 1000) - vstep
        worst = min(worst, step)
        out.lo('E3', name + ' V3 load step', step, 2.7, 'V', f'10 us, 50 mOhm + {q_edge:.2f} uC simultaneous edges')
    low = min(LOW, min(rails.values()) - dropout) - load * path('V3') / 1000
    peak = HIGH + load * (0.010 / bulk('V3') + 0.05 / 1000)
    out.hi('E3', 'V3 release overshoot', peak, 3.3, 'V', LCD + ' 10 us')
    for name, minimum, maximum, src, drop in [
        ('U1', 1.75, 3.6, MCU, 0),
        ('J3', 2.7, 3.3, LCD, 0),
        ('U6', 1.65, 5.5, BUF, 0),
        ('U7', 1.6, 6.5, COMP, 0.1 + 0.005 * r(25, 1) / 1000),
        ('U8', 1.62, 3.6, ACC, 0),
        ('U9', 1.7, 3.6, BAR, 0),
        ('U10', 1.71, 3.6, MAG, 0),
        ('U11', 2.6, 3.6, ALS, 0),
        ('U14', 1.65, 5.5, BUF, MIC_DROP),
        ('MK1', 1.65, 3.63, MIC, MIC_DROP),
        ('U12', 2.5, 5.5, RX, IR_DROP + IR_MA * r(40, 1) / 1000),
    ]:
        out.bounds('E3', name + ' supply', low - drop, HIGH, minimum, maximum, 'V', src)
        out.lo('E3', name + ' at step', worst - drop, minimum, 'V', src + ' 10 us screen')
    # Resistive interpolation at U12's <1mA, cf. high drive at 5mA.
    driver = 800 if IR_STD else 80
    out.lo('E3', 'IR_VS drive model', low - IR_MA * (driver + r(40, 1)) / 1000, 2.5, 'V', RX + f' GPIO {driver} ohm')
    out.hi('E3', 'IR_EN step demand', ma(HIGH, 40), 0.5 if IR_STD else 5, 'mA', MCU + ' C27 empty, ideal drive')
    out.hi('E3', 'IR_EN settling', 5 * (r(40, 1) + driver) * cap(27, 1), 10000, 'us', RX + ' allow 10ms before use')
    # Startup from a tripped protector. USB-only, all the rail
    # capacitances initially at zero, no credit for the cell.
    out.hi('E5', 'U2 startup VINDPM', 3.6 + 0.15, at_pin, 'V', BQ + ' 150mV allowance')
    out.info(
        'E5', 'BAT to trickle exit', bulk('BAT', 1) * 2 / (7 * 0.5), '<=', 100, 'ms', BQ + ' 50% trickle, open PCM'
    )
    out.hi('E5', 'BAT without cell at U5', BAT_PEAK, 4.5, 'V', GAUGE + ' OVP screen, ignore reading')
    # Delay until EN may first be high, and available source charge.
    delay = -r(14, -1) * cap(6, -1) * math.log1p(-0.4 / SYS_MAX) / 1000
    rise = bulk('SYS', 1) * 1.6 / (min(ILIM, 100) - 2 - 7 * 1.5)
    out.lo('E5', 'EN delay vs SYS rise to 1.6', delay, rise, 'ms', LDO + ' EN 0.4..0.9')
    out.hi('E5', 'tripped SYS short detect', rise, 5, 'ms', BQ + ' §6.3.7.5')

    def ramp(charge, remaining):
        return charge / remaining if remaining > 0 else math.inf

    # R14/C6 does not slow SYS itself. Include input capacitance
    # seen on pack insertion and the worst startup load on the LDO.
    for net, v in [('SYS', SYS_MAX), ('BAT', FULL)]:
        out.info(
            'E5', net + ' insertion over 1 ms', bulk(net, 1) * v, '<=', AH, 'mA', PACK + ' compare continuous only'
        )
    out.hi('E5', 'U3 startup vs I limit', bulk('V3', 1) * HIGH / 0.1 + load, 610, 'mA', LDO + ' 100us trial ramp')
    for source, available in [('battery', AH), ('ILIM', ILIM - 12.5), ('USB unit', 100 - 12.5)]:
        # Screen a 100 us ramp. No guaranteed minimum slew duration.
        charge = bulk('V3', 1) * HIGH
        out.hi(
            'E5',
            source + ' V3 startup 100us',
            charge / 0.1 + load,
            available,
            'mA',
            f'{LDO} need >= {ramp(charge, available - load):.3f} ms at full load',
        )
    out.hi(
        'E5',
        'U1 rise current limited',
        ramp(bulk('V3', 1) * 1.7, 100 - load - 2 - 10.5),
        60,
        'ms',
        MCU + ' ideal 100mA limit, flat',
    )
    out.proof('E5', 'recovery independent of BAT', False, 'BQ §6.1.1 path yes, U5/bus + ramp unqualified')
    out.hi(
        'E5',
        'recovery V3 discharge',
        160 * bulk('V3', 1) * math.log(HIGH / 0.3) / 1000,
        100,
        'ms',
        LDO + ' SW4 held, 2x 80 ohm',
    )
    out.lo('E5', 'EN re-enable headroom', floor - 0.000001 * r(14, 1), 0.9, 'V', LDO + ' allow 1uA')
    capacitors(out, peak)
    return floor, low, usb_load, draw(CV_MAX)


def capacitors(out, peak):
    volts = {
        'VBUS': VBUS_MAX,
        'SYS': SYS_PEAK,
        'BAT': BAT_PEAK,
        'EN': SYS_PEAK,
        'VT': VBUS_MAX,
        'CHG_OK': VBUS_MAX,
        **dict.fromkeys(('V3', 'XL1', 'XL2', 'DISP', 'VOSC', 'OSC_N', 'MAG_C1', 'IR_VS', 'MIC_EN'), peak),
    }
    for i, nets in caps.items():
        rating = float(value(f'C{i}').split()[1][:-1])
        if nets == {'BZ_A', 'BZ_C'}:
            applied = 2 * peak  # reversal
        elif nets == {'SCS_R', 'SCS_AC'}:
            applied = peak + 1  # clamp undershoot
        elif nets == {'IR_TX', 'IR_GATE'}:
            applied = peak
        elif 'GND' in nets:
            applied = volts.get(next(iter(nets - {'GND'})), math.inf)
        else:
            applied = math.inf
        out.hi(
            'B7', f'C{i} {value(f"C{i}")}', applied, 0.8 * rating, 'V', f'BOM, effective >= {cap(i, -1):.4g} uF model'
        )
    out.lo('B7', 'SYS nominal', bulk('SYS', 0), 10, 'uF', 'SLUSF65B T4-1')
    out.hi('B7', 'SYS maximum', bulk('SYS', 1), 100, 'uF', 'SLUSF65B §7.2')
    # Integrate C(V)dV up to 5 V by trapezoids, including VT and
    # ignoring the isolating resistance on C5. Fixed capacitance is
    # an upper screen if a different input MLCC has no published plot.
    curve = {
        SAMSUNG: BIAS[:-1],
        # Yageo CC0603KRX5R8BB475 p2 DC voltage bias graph,
        # retained fraction at whole volts, read to ~2 percentage points.
        'CC0603KRX5R8BB475': list(enumerate([1, 0.94, 0.87, 0.79, 0.66, 0.55])),
    }.get(PARTS['C1'].item.mpn, [(0, 1), (5, 1)])
    integral = sum((b - a) * (x + y) / 2 for (a, x), (b, y) in zip(curve, curve[1:]))
    out.info(
        'E2',
        'VBUS attach typical',
        cap(1) * integral + 5 * bulk('VT', 0),
        '<=',
        50,
        'uC',
        USB + ' 10uF equivalent, ' + PARTS['C1'].item.mpn + ' DC bias',
    )
    out.hi(
        'E2',
        'VBUS attach upper screen',
        cap(1, 1) * integral * 1.05 + 5 * bulk('VT', 1),
        50,
        'uC',
        USB + ' tolerance, temperature, 5% integral allowance',
    )
    out.hi(
        'E2', 'attach without bias credit', 5 * (bulk('VBUS', 1) + bulk('VT', 1)), 50, 'uC', USB + ' full tolerance'
    )
    for net in ('VBUS', 'SYS', 'BAT', 'V3'):
        out.lo('B7', net + ' effective', bulk(net), 1, 'uF', LDO if net == 'V3' else 'SLUSF65B §7.2')
    for i, nominal, src in [
        (5, 0.1, TMP),
        (9, 0.1, GAUGE),
        (10, 0.1, MCU),
        (13, 1, LCD),
        (14, 1, LCD),
        (15, 0.1, BUF),
        (18, 0.1, COMP),
        (20, 0.1, ACC),
        (21, 0.1, BAR),
        (22, 0.1, MAG),
        (23, 0.22, MAG),
        (24, 0.1, ALS),
        (25, 0.1, MIC),
        (27, 0.1, RX),
        (30, 1, CAT),
    ]:
        out.info(
            'B7',
            f'C{i} effective vs nominal',
            cap(i, -1),
            '>=',
            nominal,
            'uF',
            src + ' no guaranteed effective minimum',
        )
        if i != 18:  # C18 filtered oscillator, checked by delay and collapse
            out.lo('B7', f'C{i} local nominal', cap(i), nominal, 'uF', src + ' bypass screen')
    for i, ic in [(8, 8), (29, 10), (25, 14)]:
        out.info(
            'B7',
            f'C{i} to U{ic} centers',
            dist(f'C{i}', f'U{ic}'),
            '<=',
            5,
            'mm',
            'placement.csv local bypass screen',
        )
    out.lo('B7', 'panel shared bypass', cap(13, -1) + cap(14, -1), 1, 'uF', LCD + ' T6-4 shared supply, Fig 9-1')
    out.lo('B7', 'C18 VOSC droop reserve', cap(18, -1), 0.00005 * HIGH / 0.1, 'uF', COMP + ' 50pF step, 100mV screen')
    out.lo('B7', 'C23 LIS2MDL reservoir', cap(23, -1), 0.22, 'uF', MAG + ' application circuit, effective screen')
    out.info('B7', 'C27 vs optional filter', cap(27), '>=', 0.22, 'uF', RX + ' p1')
    out.hi('B7', 'C23 path ESR', path('MAG_C1') + 0.05, 0.2, 'ohm', 'DocID030621 §5, 50mohm MLCC allowance')
    out.proof('B7', 'bias and ESR envelopes confirmed', False, LDO + ' need curves incl parallel ESR >=1mohm')
    out.lo('B7', 'U8 bulk incl shared', bulk('V3'), 10, 'uF', 'DocID029682 §5')
    out.lo('B7', 'U10 bulk incl shared', bulk('V3'), 10, 'uF', 'DocID030621 §5')


def off_delay_ms():
    # TMP390 VOL(max) to DMG1012T Vth(min), ignoring gate leakage.
    return r(56, 1) * bulk('CHG_OK', 1) * math.log((VBUS_MAX - 0.4) / (0.5 - 0.4)) / 1000


def heat(out, load, usb_load, fault):
    # Sealed 49.44 x 36.5 x 10.42 mm design envelope, no strap or wrist sink.
    # Isothermal shell, all electrical input becomes heat except cell
    # storage. Allow 4 W/m2/K still-air convection + linearized radiation
    # at 30 C (emissivity 0.85), and 25% for occlusion/nonuniformity.
    area = 2 * (49.44 * 36.5 + 10.42 * (49.44 + 36.5)) * 1e-6
    theta = 1.25 / (area * (4 + 4 * 0.85 * 5.670374419e-8 * 303.15**3))
    # Lowest possible full-current transition 2.9 V, not a short.
    # Allow 1 ohm cell resistance including protection, 2mA auxiliary.
    charge = (VBUS_MAX - 2.9) * CC_MAX / 1000 + (CC_MAX / 1000) ** 2 + VBUS_MAX * 0.002
    stuck = VBUS_MAX * (usb_load + 2) / 1000
    combined = stuck + charge - VBUS_MAX * 0.002
    contention = VBUS_MAX * fault / 1000
    # Stuck IR_TX goes dark through C32. Compare periodic pulses
    # separately. Keep the sustained full-current bound for faults.
    infrared = VBUS_MAX * led(0)[49] / 1000
    for name, watts in [
        ('pins static after C32', stuck - infrared),
        ('kernel IR', stuck - (1 - IR_DUTY) * infrared),
        ('kernel IR + charge', combined - (1 - IR_DUTY) * infrared),
        ('charging idle', charge),
        ('all stuck USB', stuck),
        ('charge + stuck', combined),
        ('GPIO contention USB', stuck + contention),
        ('charge + contention', combined + contention),
        ('battery 1C', CV_MAX * AH / 1000),
    ]:
        out.hi(
            'W5',
            name + ' skin',
            30 + theta * watts,
            43,
            'C',
            f'{watts:.3f} W, sealed {theta:.2f} K/W, need <= {13 / watts:.1f} K/W',
        )
    # Alternative exposed area with 20 mm strap in place. Avoid
    # counting gross-area occlusion allowance twice.
    strap_theta = theta * area / 1.25 / (46.7e-4)
    out.hi(
        'W5',
        'strap kernel IR + charge',
        30 + strap_theta * (combined - (1 - IR_DUTY) * infrared),
        43,
        'C',
        f'case 46.7cm2 exposed, {strap_theta:.2f} K/W, isothermal',
    )
    # W1 case study, 1 mm finite volumes, U13 at (12.2,17.4),
    # h=4+5.37, 35 C wrist through webbing (20 W/m2/K), 3 mm air
    # beside it. Upper brackets (W, hottest rear/rim C) at 30 C.
    # Charge persists in this screen if Q6 fails to inhibit.
    steady = [
        (0.405, 40.73),
        (0.445, 41.40),
        (0.524, 42.72),
        (0.620, 44.42),
        (0.699, 45.74),
        (0.762, 48.66),
        (0.937, 51.66),
    ]
    kernel = stuck - (1 - IR_DUTY) * infrared
    for name, watts in [
        ('static', stuck - infrared),
        ('30% IR', kernel),
        ('full IR', stuck),
        ('conflicts', stuck + contention),
        ('30% IR + charge', kernel + combined - stuck),
        ('full IR + charge', combined),
        ('all + charge', combined + contention),
    ]:
        upper = next(((w, t) for w, t in steady if watts <= w), None)
        if upper is None:
            out.proof('W5', name + ' inside case model', False, f'{watts:.4f}W beyond thermal sweep')
        else:
            w, t = upper
            out.hi('W5', name + ' rear/rim', t, 43, 'C', f'W1 worn mesh {watts:.4f} W rounded up to {w} W')
    out.hi('W5', '30% IR insulated stripe', 30 + 42.36 * kernel, 43, 'C', 'W1 0.75mm mesh at 445mW, adiabatic strap')
    # Conditional 600 s transient from 35 C with 41.5 C U4 cutoff.
    # Model already includes 1 s delay. For extra delay allow all heat
    # to enter just 5 J/K of case and pack (5 g, 1 J/g/K), no cooling.
    # Do not take credit for these peaks without a finite cutoff.
    delay = 0.75 + off_delay_ms() / 1000
    for label, w, trip, peak, delta in [
        ('30% IR', 0.620, 40, 40.96, 6.05),
        ('full IR', 0.699, 33, 42.16, 6.11),
        ('conflicts', 0.937, 28, 47.82, 6.20),
    ]:
        out.info(
            'W5',
            label + ' cutoff peak',
            peak + w * max(0, delay - 1) / 5,
            '<=',
            43,
            'C',
            f'W1 worn mesh {w} W, trips {trip}s at 41.5C, cell {41.5 - delta:.2f}C, delay {delay:.2f}s',
        )
    # Additional local rise from JEDEC theta JA. Check both charge foldback
    # and survival at 45 C. Reaching foldback invalidates charge timing.
    u2 = charge + (VBUS_MAX - 3.6) * usb_load / 1000
    u3 = (SYS_MAX - LOW) * load / 1000
    out.hi('E2', 'U2 junction charging idle', 25 + (theta + 68.3) * charge, 100, 'C', BQ)
    out.hi('E3', 'U2 junction combined', 45 + theta * combined + 68.3 * u2, 125, 'C', BQ)
    out.hi('E3', 'U3 junction combined', 45 + theta * combined + 230.6 * u3, 125, 'C', LDO)
    out.hi('E6', 'U3 dissipation at 45 C', u3, (125 - 45) / 230.6, 'W', LDO)
    shell = 45 + theta * (combined + contention)
    fault_u2 = u2 + (VBUS_MAX - 3.6) * fault / 1000
    fault_u3 = u3 + (SYS_MAX - LOW) * fault / 1000
    out.hi('E6', 'U2 junction with contention', shell + 68.3 * fault_u2, 125, 'C', BQ)
    out.hi('E6', 'U3 junction with contention', shell + 230.6 * fault_u3, 125, 'C', LDO)
    out.hi('E6', 'U3 power with contention', fault_u3, (125 - shell) / 230.6, 'W', LDO)
    return charge * theta, fault_u2


def thermostat(out, rise, charger_w):
    # TMP390A2 T7-1/2. Codes are nominal at 25 C, not continuous
    # interpolations. ±1% and 100 ppm/K required for decoding.
    hot = HOT
    cold, hyst = {21500: (0, 5), 18700: (5, 5), 16200: (10, 5), 14000: (15, 5), 511000: (5, 10), 590000: (10, 10)}[
        r(10)
    ]
    for i in (9, 10):
        out.hi(
            'E1',
            f'R{i} programming tolerance',
            float(value(f'R{i}').split()[1][:-1]),
            1,
            '%',
            TMP + ' require <=100 ppm/K, <=0.2% drift',
        )
        # Uni-Royal thick film 0402, performance table p3 (>10 ohm).
        tcr = 100 if PARTS[f'R{i}'].item.mpn.startswith('0402WGF') else 200
        out.hi('E1', f'R{i} TCR', tcr, 100, 'ppm/K', TMP + ' Uni-Royal WG p3')
        out.hi('E1', f'R{i} SET capacitance', pf('SETA' if i == 9 else 'SETB') + 10, 50, 'pF', TMP + ' 10pF pad')
    out.proof('E1', 'SET resistors life drift <=0.2%', False, TMP + ' require supplier qualification')
    vt = VBUS_MIN - r(8, 1) * (0.000250 * 1.5 + VBUS_MAX / r(11, -1))
    out.bounds('E1', 'U4 VT startup', vt, VBUS_MAX, 1.62, 5.5, 'V', TMP + ' peak x1.5')
    # Divide including leakage, two 0.1 uA open drains + 1 uA gate.
    rail = VBUS_MIN
    off = (rail / r(12, 1) - 2e-6) / (1 / r(12, 1) + 1 / r(13, -1))  # allow CE + Q6 2u
    gate = vt - 1.2e-6 * r(11, 1) - 1e-6 * r(56, 1)
    out.lo('E1', 'Q6 enable Vgs', gate, 1.8, 'V', TMP + ' ' + FET)
    out.lo('E1', 'Q7 USB sense Vgs', vt, 1.8, 'V', FET)
    out.hi('E1', 'CE charging low', VBUS_MAX * RON / r(12, -1), 0.4, 'V', BQ)
    out.lo('E1', 'CE inhibit high', off, 1.3, 'V', BQ + ' CE high leaves SYS alive')
    out.hi('E1', 'U4 VDD sink load drop', VBUS_MAX - vt, VBUS_MIN - 1.62, 'V', TMP)
    out.hi('E1', 'TEMP_OK pull-down', ma(VBUS_MAX, 11), 3, 'mA', TMP)
    out.hi('E1', 'Q6 off threshold screen', 0.4, 0.5, 'V', FET + ' Vth at 250 uA')
    out.lo(
        'E1',
        'tolerable Q6 sink @0.4V',
        1000 * ((rail - 1.3) / r(12, 1) - 1.3 / r(13, -1)),
        0.25,
        'mA',
        FET + ' no subthreshold bound at actual gate low',
    )
    # First plug with discharged cap. Also test residual charge at hot
    # replug. U4 POR output state unspecified for reset interval.
    cg = bulk('CHG_OK')
    # On a falling output, R56 limits the output sink but also delays
    # inhibition. Show the optimistic no-leakage trajectory and check
    # whether the data sheet permits crossing Vth in the first place.
    discharge = off_delay_ms()
    out.hi('E1', 'U4 sink incl C28', ma(VBUS_MAX, 11) + ma(VBUS_MAX, 56), 3, 'mA', TMP)
    final_gate = 0.4 + 1e-6 * r(56, 1)
    out.hi('E1', 'Q6 gate off with leakage', final_gate, 0.5, 'V', FET + ' IGSS ceiling, ' + TMP)
    out.info(
        'E1',
        'Q6 discharge VOL=0',
        r(56, 1) * bulk('CHG_OK', 1) * math.log(VBUS_MAX / 0.5) / 1000,
        '<=',
        700,
        'ms',
        TMP + ' ideal switch',
    )
    out.hi(
        'E1',
        'Q6 off delay ignoring leakage',
        discharge,
        1000 * (45 - hot - 1.5 - 2 - 0.75),
        'ms',
        TMP + ' remaining at 1 C/s, VOL=0.4V',
    )
    charging_r = r(11, -1) + r(56, -1)
    start = -charging_r * cg * math.log1p(-0.5 / (VBUS_MAX + charging_r * 1.2e-6)) / 1000
    out.lo('E1', 'CHG_OK earliest enable', start, 1.5 * (10 + 0.65), 'ms', TMP + ' reset + conversion x1.5')
    out.hi('E1', 'gate delay vs sample period', discharge, 500, 'ms', TMP + ' typical cadence')
    out.hi(
        'E1',
        'hot replug gate residual',
        VBUS_MAX * math.exp(-1000 / (r(56, 1) * bulk('CHG_OK', 1))),
        0.5,
        'V',
        '1 ms unplug, even if TEMP_OK grounded',
    )
    out.bounds('E1', 'U2 TS fixed', 36.5e-6 * r(5, -1), 39.5e-6 * r(5, 1), 0.145, 0.7775, 'V', BQ)
    # Trip error ±1.5 C 0..70. Independent reset error for hysteresis.
    out.bounds('E1', 'cold/hot trip at sensor', cold - 1.5, hot + 1.5, 0, 45, 'C', TMP)
    out.info('E1', 'cold trip upper', cold + 1.5, '<=', 25, 'C', TMP)
    out.info('E1', 'hot trip lower', hot - 1.5, '>=', 25, 'C', TMP)
    out.hi('E1', 'cold restart latest', cold + hyst + 1.5, 25, 'C', TMP + ' allow same reset error')
    out.lo('E1', 'cold restart earliest', cold + hyst - 1.5, 0, 'C', TMP)
    out.hi('E1', 'hot restart latest', hot - hyst + 1.5, 45, 'C', TMP)
    out.lo('E1', 'hot restart earliest', hot - hyst - 1.5, 25, 'C', TMP + ' allow same reset error')
    out.lo('E1', 'reset hysteresis min', hyst - 3, 0, 'C', TMP + ' independent trip and reset')
    # Worst sensor bias during one conversion, plus local heat spread.
    # Thin-sheet radial conduction to a 20 mm radius in 35 um combined
    # planes, k=380 W/m/K. Allow cell lag 2 C and 1 C/s for 0.75 s.
    self_heat = 230 * (VBUS_MAX * 135e-6 * 1.5 + 0.4 * VBUS_MAX / r(11, -1))
    gap = dist('U2', 'U4')
    spread = max(0, math.log(20 / gap)) / (2 * math.pi * 380 * 35e-6)
    # With allowable leakage the threshold may never be crossed.
    # Keep the conditional no-leakage result for fault diagnosis.
    out.info(
        'E1', 'hot cell ignoring leakage', hot + 1.5 + 2 + 0.75 + discharge / 1000, '<=', 45, 'C', TMP + ' 1C/s ramp'
    )
    out.proof('E1', 'finite cell cutoff delay', final_gate < 0.5, FET + ' steady gate must be below Vth min')
    if final_gate < 0.5:
        lag = 0.75 + r(56, 1) * bulk('CHG_OK', 1) * math.log((VBUS_MAX - final_gate) / (0.5 - final_gate)) * 1e-6
    else:
        lag = math.inf
    bias = self_heat + spread * charger_w
    out.info(
        'E1',
        'cold cell ignoring leakage',
        cold - 1.5 - 2 - 0.75 - discharge / 1000 - bias,
        '>=',
        0,
        'C',
        TMP + ' 1C/s ramp',
    )
    out.info(
        'E1',
        'cold with worn mesh offset',
        cold - 1.5 - 6.20 - self_heat - 0.75 - discharge / 1000,
        '>=',
        0,
        'C',
        'sensitivity only, 6.20K measured in hot model',
    )
    out.lo(
        'E1',
        'cold bound with leakage',
        cold - 1.5 - 2 - lag - bias,
        0,
        'C',
        f'{TMP} self {self_heat:.2f} C, U2 {gap:.1f} mm, allow lag',
    )
    out.hi('E1', 'hot bound with leakage', hot + 1.5 + 2 + lag, 45, 'C', TMP + ' 2 C + 0.75 s at 1 C/s')
    out.hi(
        'E2',
        'sensor charging at 25',
        25 + rise + self_heat + spread * (VBUS_MAX - 2.9) * CC_MAX / 1000,
        hot - 1.5,
        'C',
        TMP + ' case + U2 spread, else pauses',
    )


def charging(out):
    for i in (1, 2):
        out.bounds('E2', f'CC{i} Rd', r(i, -1), r(i, 1), 5100 * 0.8, 5100 * 1.2, 'ohm', USB)
    out.hi(
        'E1', 'R3 VSET tolerance', float(value('R3').split()[1][:-1]), 1, '%', BQ + ' nominal programming resistor'
    )
    out.lo('E1', 'R4 vs ISET short', r(4, -1), 264, 'ohm', BQ)
    out.proof(
        'E1', 'PCM trip and release limits', False, PACK + ' PCM fitted, require over/under-voltage and short specs'
    )
    out.hi('E1', 'CV high', CV_MAX, FULL, 'V', BQ + ' ' + PACK)
    out.bounds('E1', 'fast charge', CC_MIN, CC_MAX, 40, AH, 'mA', BQ + ' 10% spec region to 1C')
    out.hi('E1', 'precharge', PRE_MAX, AH, 'mA', BQ)
    out.hi('E1', 'trickle', 7 * 1.5, AH, 'mA', BQ + ' +50%')
    out.bounds('E1', 'termination', TERM_MIN, TERM_MAX, 0, PRE_MAX, 'mA', BQ)
    out.info('E2', 'termination vs capacity test', TERM_MAX, '<=', 0.01 * AH, 'mA', PACK + ' earlier is safe')
    # No LP401230 capacity vs voltage graph. Use generic BU-409 table 2
    # saturated 80/90/100% at 4.0/4.1/4.2 V. Allow 3 points for early
    # termination and 10 for unused tail above 3.0 V at proposed cutoff.
    out.info(
        'E2',
        'saturated nominal before losses',
        AH * (1 - (FULL - VSET)),
        '>=',
        0.9 * AH,
        'mAh',
        PACK + ' BU-409 T2 generic',
    )
    full_fraction = min(1, 1 - (FULL - CV_MIN)) - 0.03
    usable = full_fraction - 0.10
    out.lo(
        'E2',
        'saturated with early termination',
        100 * full_fraction,
        90,
        '%',
        f'BU-409 T2 at {CV_MIN:.4f} V minus 3 points',
    )
    out.lo(
        'B7',
        'usable nominal pack',
        AH * (1 - (FULL - VSET) - 0.03 - 0.10),
        0.8 * AH,
        'mAh',
        PACK + ' BU-409 T2 less 3+10 points',
    )
    out.lo(
        'B7', 'usable minimum pack', MIN_AH * usable, 0.8 * AH, 'mAh', f'BU-409 T2, reserve 10 points at {CUTOFF} V'
    )
    out.proof('E2', 'cell capacity curve available', False, PACK + ' only specifies 4.2 to 3.0 V')
    # Conditional time budget at 25 C, no DPM or thermal pauses.
    # Allocate 5% precharge, 70% CC, then exponential CV decay to
    # Iterm across 15%. Log mean is the average exponential current.
    pre = 0.05 * AH / PRE_MIN
    cv = 0.15 * AH * math.log(CC_MIN / TERM_MIN) / (CC_MIN - TERM_MIN)
    t90 = pre + 0.70 * AH / CC_MIN + cv
    out.hi('E2', 'precharge duration', pre, 0.25 * 6, 'h', BQ + ' allocate 5%')
    out.hi('E2', 'time if 90% reachable', t90, 4, 'h', f'{BQ} 5/70/15 points, CV {cv:.2f} h')
    out.hi(
        'E2',
        'no taper profile bound',
        pre + 0.7 * AH / CC_MIN + 0.15 * AH / TERM_MIN,
        4,
        'h',
        '15 points at termination floor, pauses excluded',
    )
    out.hi('E2', 'fast safety timer', t90, 6, 'h', BQ + ' no pauses')
    # BU-808 text preceding table 4 gives another rule of thumb
    # (10 points per 70mV), useful to expose life sensitivity.
    return usable, 1 - (FULL - VSET) - 0.03 - 0.10, 1 - (FULL - VSET) * 0.10 / 0.070 - 0.03 - 0.10
