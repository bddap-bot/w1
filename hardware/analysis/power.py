"""Supply envelopes, current paths, charge control and heat."""

import math
import re

from board import HERE
from circuit import PARTS
from . import (
    ACC, BIAS, SAMSUNG, AH, ALS, BAR, BQ, BUF, CABLE, CAT, COMP, CUTOFF, DETECT, FET, FULL, GATE, GAUGE, HIGH, IR, IR_DUTY, LCD, LDO,
    LOW, MAG, MCU, MIC, MIN_AH, PACK, R_HIGH, RELEASE, R_STD, RX, SOURCE_MIN, SWITCH, SYS_MAX, TMP, TRIP_MAX, USB, V3, VBUS_MAX, VBUS_MIN, bulk, cap, caps, dist, drive,
    path, pf, r, value)

# VCC and VCCH tied to V3 select normal mode. Read the firmware
# POFCON write so E3 and E4 always use the same setting. Codes 4..15
# give 1.7..2.8 V. Flag unrecognized firmware and show the V28 screen.
POF_SRC = '4413_417 v1.9 pp84-85,96-97,155'
adapter = HERE.parent / 'firmware/nrf/src/adapter.rs'
codes = re.findall(r'^const POFCON: u32 = (\d+) << 1 \| 1;',
                   adapter.read_text() if adapter.exists() else '', re.M)
POF_KNOWN = len(codes) == 1 and 4 <= int(codes[0]) <= 15
POF = (13 + int(codes[0])) / 10 if POF_KNOWN else 2.8
POF_LATE, POF_EARLY = POF * 0.95, POF * 1.05  # VPOFTOL +/-5%
POF_REARM = POF_EARLY + 0.060  # VPOFHYST 40..60 mV

# SLUSF65B table 6-1. Min and max actual ILIM from §5.5.
HOT = {1400: 34, 1620: 36, 1870: 38, 2150: 40, 2490: 42, 2870: 44, 3320: 46}[r(9)]  # SBOS904A T7-1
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
PACK_R = path('BAT') + 0.10  # allow harness/return
BAT_R = PACK_R + path('SYS') + 0.14 * 1.5
USB_R = path('VBUS') + path('SYS') + 0.47 * 1.5 + 0.05
CPU = 3.3  # UBX T1 DCDC mA, 64 MHz flash
RADIO = 4.8  # UBX T1, firmware cap 0 dBm
SWITCH_MIC = 'MIC_EN' in PARTS['MK1'].nets.values()
IR_STD = drive('IR_EN') == 0.5
IR_MA, MIC_MA = 0.45 * 1.25, 0.5 * 1.5  # 82748 p2 and DS-000357 T2 with supply allowance


IR_DROP = IR_MA * (R_STD if IR_STD else R_HIGH) / 1000
MIC_DROP = (MIC_MA + 0.010 + HIGH * 1.28 * 0.08) * R_HIGH / 1000 if SWITCH_MIC else 0


def white_ma(corner=0, usb=False):
    # CAT4002A/D p3, VRSET +/-5%, allow +/-5% mirror ratio
    # (typical current accuracy 1%), +/-5% channel matching.
    # Q7 holds Q8 off whenever USB is present, whatever USB_N is driven to.
    siemens = 1 / r(47, -corner) + (0 if usb else 1 / r(60, -corner))
    return 125 * (0.60 + 0.03 * corner) * 1000 * siemens * (1 + 0.05 * corner) ** 2


PZT_NF = 9  # Murata Piezoelectric Sound Components, SMD table PKMCS0909E4000
TONE = 4000  # VPPT-BUZJ083-D p2


def ma(volts, i):
    return 1000 * max(0, volts) / r(i, -1)


def led(sys):
    # Upper current screen. Allow lower knees at small I and high T
    # than 20 mA white Vf min 2.70, IR typ 1.5 at 70 mA, RGB typ
    # 1.8/2.65 at 2 mA. Ignore FET drop here.
    # SYS above a full pack means USB.
    white = {i: white_ma(1, sys > CV_MAX) for i in (47, 48)}
    return {**white, 49: ma(HIGH - 1, 49), 50: ma(sys - 1.4, 50), 51: ma(sys - 2.1, 51), 52: ma(sys - 2.1, 52)}


# firmware/nrf adapter PULLED_UP. UBX-19033353 T10, 11 kohm minimum.
PULL_K = 11
KEYS = {'KEY1': 18, 'KEY2': 19, 'KEY3': 20}
INTERNAL = 6 * HIGH / PULL_K


def all_on(out):
    # Budget sustained DC or maximum average switching. Simultaneous
    # edge charge is additional (step below). No GPIO contention here.
    loads = {
        'U1 CPU + TX': ((CPU + RADIO) * 1.5, MCU + ' DCDC +50%'),
        'U1 PDM/SPI/TWI/PWM clocks': (3, 'allow 3 mA beside CPU'),
        'U6/7/16/17 + LCD COM peaks': (2, LCD + ' T6-4 130 uW @1 Hz, allow 2 mA'),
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
        'keys/USB/STAT pulls': (INTERNAL, MCU + ' 11k min'),
    }
    total = sum(x for x, _ in loads.values())
    out.detail('V3 simultaneous loads in mA (0..45 C)')
    for name, (load, src) in loads.items():
        out.detail(f'  {name:31} {load:7.3f}  {src}')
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
        ('absent (BAT cycles)', CC_MAX), ('short/tripped', 7 * 1.5), ('precharge', PRE_MAX), ('fast', CC_MAX),
    ]:
        current = usb_load + extra + 2
        out.hi('E3', 'USB ' + name, current, ILIM, 'mA', BQ + ' trickle typ +50%')
        out.hi('E2', 'USB ' + name + ' default', current, 500, 'mA', USB + ' 500 mA source')
    out.info('E2', 'hardware ILIM vs 500 mA', ILIM_MAX, '<=', 500, 'mA', BQ + ' startup exposure')
    peak_a = (usb_load + 2 + CC_MAX) / 1000
    vin = SOURCE_MIN - peak_a * (CABLE + USB_R)
    at_pin = SOURCE_MIN - peak_a * (CABLE + path('VBUS'))
    out.lo('E2', 'VINDPM near CV', at_pin, CV_MAX + 0.33 * 1.25, 'V',
        BQ + ' tracking +25%, 4.75V less 0.5 ohm cable and trace')
    out.lo('E2', 'exit sleep near CV', at_pin, CV_MAX + 0.262, 'V', BQ + ' conservative after path')
    out.lo('E5', 'flat VINDPM', at_pin, 3.6 + 0.15, 'V', BQ + ' §6.3.1 allow 150 mV')
    out.lo('E2', 'DPPM near CV', vin, CV_MAX + 0.1 * 1.5, 'V', BQ + ' allow +50%')
    out.bounds('E3', 'U2 IN', at_pin, VBUS_MAX, 3.6, 5.5, 'V', BQ)
    out.bounds('E3', 'U2 BAT (pack)', CUTOFF, CV_MAX, 2.2, 4.6, 'V', BQ)
    out.bounds('E3', 'U5 BAT (pack)', CUTOFF, CV_MAX, 2.5, 4.5, 'V', GAUGE)
    out.lo('E3', 'U2 battery UVLO', CUTOFF - draw(CUTOFF) * BAT_R / 1000, 3 + 0.15, 'V', BQ + ' allow 150 mV')
    blocker = 0.140 * load / 1000  # U15 hot at 3.6 V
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
    q_edge += 0.002 * 1.5 * PZT_NF * HIGH + 5 * 0.001474
    vstep = (load * 0.010 + q_edge) / bulk('V3') + load * 0.05 / 1000
    sstep = usb_load * (0.010 / (bulk('SYS') + bulk('LDO_IN')) + 0.05 / 1000)
    floor = CUTOFF - draw(CUTOFF) * BAT_R / 1000
    rails = {name: sys - blocker for name, sys in {
        'battery': floor,
        'USB absent': min(vin, 4.5 * 0.98),
        'USB flat': min(vin, 3.8 - 0.2),  # VMINSYS typ minus 200 mV
    }.items()}
    out.proof('E3', 'enabled POFCON decoded', POF_KNOWN, POF_SRC + ' adapter.rs, fallback 2.8V if unknown')
    # PPI clears FLASH/RGB and stops both waveforms while HFCLK runs.
    # No guaranteed rejection of a short excursion in the POWER table.
    worst = HIGH
    for name, sys in rails.items():
        out.bounds('E3', name + ' U3 input', sys, SYS_MAX, 1.2, 5.5, 'V', LDO)
        out.lo('E3', name + ' headroom model', sys - HIGH, dropout, 'V', LDO + ' scaled +25%')
        out.lo('E3', name + ' SYS step', sys - sstep, 2.7 + dropout, 'V', LDO + ' 10us to panel floor')
        static = min(LOW, sys - dropout) - load * path('V3') / 1000
        out.lo('E3', name + ' static V3', static, 2.7, 'V', LCD)
        step = min(static, sys - sstep - dropout - load * path('V3') / 1000) - vstep
        worst = min(worst, step)
        out.lo('E3', name + ' V3 load step', step, 2.7, 'V', f'10 us, 50 mOhm + {q_edge:.2f} uC simultaneous edges')
        out.lo('E3', name + ' step vs nominal POF', step, POF, 'V', POF_SRC + ' adapter.rs PPI load shed')
        out.lo('E3', name + ' step vs U18 trip', step, TRIP_MAX, 'V', DETECT + ' +2%')
        out.lo('E3', name + ' step vs early POF', step, POF_EARLY, 'V', POF_SRC + ' +5%, no blanking assumed')
    # A dip of SYS below V3 opens U15. V3 then falls until U15 sees 250 mV
    # and closes again. Fig 8 gives 40 us at 3.6 V and 95 at 1.8, so 47
    # here, allow 25% more.
    reclose = floor - 0.250 - load * 0.047 * 1.25 / bulk('V3')
    out.lo('E3', 'V3 if U15 opens near cutoff', reclose, 2.7, 'V', SWITCH + ' no credit for its body diode')
    low = min(LOW, min(rails.values()) - dropout) - load * path('V3') / 1000
    out.lo('E3', 'static V3 vs U18 release', low, RELEASE, 'V', DETECT + ' +2%, 1.5% hysteresis')
    out.lo('E3', 'static V3 vs early POF', low, POF_EARLY, 'V', POF_SRC + ' can fire on enable')
    out.lo('B7', 'static V3 vs POF rearm', low, POF_REARM, 'V', POF_SRC + ' +60mV, full load restored')
    out.need('E3', 'POFWARN pulse response', POF_SRC + ' scope V3, POFWARN, outputs and rearm after shedding')
    peak = HIGH + load * (0.010 / bulk('V3') + 0.05 / 1000)
    out.hi('E3', 'V3 release overshoot', peak, 3.3, 'V', LCD + ' 10 us')
    for name, minimum, maximum, src, drop in [
        ('U1', 1.75, 3.6, MCU, 0), ('J3', 2.7, 3.3, LCD, 0), ('U6', 1.65, 5.5, BUF, 0),
        ('U16/17/19..21', 1.65, 5.5, GATE, 0),
        ('U7', 1.6, 6.5, COMP, 0.1 + 0.005 * r(25, 1) / 1000), ('U8', 1.62, 3.6, ACC, 0),
        ('U9', 1.7, 3.6, BAR, 0), ('U10', 1.71, 3.6, MAG, 0), ('U11', 2.6, 3.6, ALS, 0),
        ('U14', 1.65, 5.5, BUF, MIC_DROP), ('MK1', 1.65, 3.63, MIC, MIC_DROP),
        ('U12', 2.5, 5.5, RX, IR_DROP + IR_MA * r(40, 1) / 1000),
    ]:
        out.bounds('E3', name + ' supply', low - drop, HIGH, minimum, maximum, 'V', src)
        out.lo('E3', name + ' at step', worst - drop, minimum, 'V', src + ' 10 us screen')
    # Resistive interpolation at U12's <1mA, cf. high drive at 5mA.
    driver = 800 if IR_STD else 80
    out.lo('E3', 'IR_VS drive model', low - IR_MA * (driver + r(40, 1)) / 1000, 2.5, 'V', RX + f' GPIO {driver} ohm')
    out.info('E3', 'IR_EN empty C27 pulse', ma(HIGH, 40), '<=', 5, 'mA', MCU + ' initial, check slew')
    out.hi('E3', 'IR_EN settling', 5 * (r(40, 1) + driver) * cap(27, 1), 10000, 'us', RX + ' allow 10ms before use')
    # Startup from a tripped protector. USB-only, all the rail
    # capacitances initially at zero, no credit for the cell.
    out.hi('E5', 'U2 startup VINDPM', 3.6 + 0.15, at_pin, 'V', BQ + ' 150mV allowance')
    out.info(
        'E5', 'BAT to trickle exit', bulk('BAT', 1) * 2 / (7 * 0.5), '<=', 100, 'ms', BQ + ' 50% trickle, open PCM'
    )
    out.need('E5', 'open pack recovery', GAUGE + ' BAT 0..%.3fV, ignore gauge and verify bus release' % BAT_PEAK)
    # Delay until EN may first be high, and available source charge.
    delay = -r(14, -1) * cap(6, -1) * math.log1p(-0.4 / SYS_MAX) / 1000
    rise = bulk('SYS', 1) * 1.6 / (min(ILIM, 500) - 2 - 7 * 1.5)
    out.lo('E5', 'EN delay vs SYS rise to 1.6', delay, rise, 'ms', LDO + ' EN 0.4..0.9')
    out.hi('E5', 'tripped SYS short detect', rise, 5, 'ms', BQ + ' §6.3.7.5')

    # DS9080-07 p5 and fold-back curves. I limit typ +25% for
    # peak droop, 610 mA at 90% for the slower charge estimate.
    # U2 senses BUVLO at BAT, not at SYS. Neither the 60 us deglitch
    # nor the pack protection delay is credited against that drop.
    surge = 1100 * 1.25
    pulse = HIGH * bulk('V3', 1)

    def ramp_ms(available):
        return pulse / (available - load) if available > load else math.inf

    out.hi('E5', 'inrush at typical limit', ramp_ms(1100) * 1000, 1000, 'us',
        LDO + ' 1ms protector assumption, confirm foldback')
    out.hi('E5', 'U1 rise current limited', ramp_ms(min(610, ILIM, 500) - 12.5), 60, 'ms', MCU)
    # Battery FET already on at LDO start. Rising hysteresis does
    # not apply. Battery-only restart at cutoff is separate from USB E5.
    loop = PACK_R
    out.info('E5', 'pack surge at BAT', CUTOFF - 1.1 * loop, '>=', 3, 'V',
        BQ + ' falling, 60us deglitch, ' + LDO + ' 1.1A typ')
    out.info('E5', 'BAT surge sensitivity', CUTOFF - surge * loop / 1000, '>=', 3, 'V',
        BQ + ' falling, +25% current before additional cell sag')
    out.lo('E5', 'pack surge at SYS', CUTOFF - surge * (BAT_R + 0.140) / 1000, 1.2, 'V', LDO + ' min Vin')
    out.lo('E5', 'USB flat surge at SYS', min(3.6, VBUS_MIN - 0.5 * USB_R), 1.6, 'V',
        BQ + ' current-limited source, verify ramp')
    out.hi('E5', 'recovery V3 discharge', 160 * bulk('V3', 1) * math.log(HIGH / 0.3) / 1000, 100, 'ms',
        LDO + ' SW4 held, 2x 80 ohm')
    out.lo('E5', 'EN re-enable headroom', floor - 0.000001 * r(14, 1), 0.9, 'V', LDO + ' allow 1uA')
    capacitors(out, peak)
    return floor, low, usb_load, draw(CV_MAX)


def capacitors(out, peak):
    volts = {
        'VBUS': VBUS_MAX,
        'SYS': SYS_PEAK,
        'LDO_IN': SYS_PEAK,
        'C3_R': SYS_PEAK,
        'BAT': BAT_PEAK,
        'EN': SYS_PEAK,
        'VT': VBUS_MAX,
        'CHG_OK': VBUS_MAX,
        **dict.fromkeys(('V3', 'XL1', 'XL2', 'VOSC', 'OSC_N', 'MAG_C1', 'IR_VS', 'MIC_EN'), peak),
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
    out.info('E2', 'VBUS attach typical', cap(1) * integral + 5 * bulk('VT', 0), '<=', 50, 'uC',
        USB + ' 10uF equivalent, ' + PARTS['C1'].item.mpn + ' DC bias')
    out.hi('E2', 'VBUS attach upper screen', cap(1, 1) * integral * 1.05 + 5 * bulk('VT', 1), 50, 'uC',
        USB + ' tolerance, temperature, 5% integral allowance')
    out.hi(
        'E2', 'attach without bias credit', 5 * (bulk('VBUS', 1) + bulk('VT', 1)), 50, 'uC', USB + ' full tolerance'
    )
    for net in ('VBUS', 'SYS', 'BAT', 'V3'):
        out.lo('B7', net + ' effective', bulk(net), 1, 'uF', LDO if net == 'V3' else 'SLUSF65B §7.2')
    out.lo('B7', 'LDO_IN effective with U15 on', bulk('LDO_IN') + bulk('SYS'), 1, 'uF', LDO)
    for i, nominal, src in [
        (35, 0.1, TMP), (9, 0.1, GAUGE), (10, 0.1, MCU), (13, 1, LCD), (14, 1, LCD), (15, 0.1, BUF),
        (18, 0.1, COMP), (20, 0.1, ACC), (21, 0.1, BAR), (22, 0.1, MAG), (23, 0.22, MAG), (24, 0.1, ALS),
        (25, 0.1, MIC), (31, 0.1, GATE), (33, 0.1, GATE), (36, 0.1, GATE), (27, 0.1, RX), (30, 1, CAT),
    ]:
        out.info('B7', f'C{i} effective vs nominal', cap(i, -1), '>=', nominal, 'uF',
            src + ' no guaranteed effective minimum')
        if i != 18:  # C18 filtered oscillator, checked by delay and collapse
            out.lo('B7', f'C{i} local nominal', cap(i), nominal, 'uF', src + ' bypass screen')
    for i, ic in [(8, 8), (29, 10), (25, 14), (35, 4), (15, 6), (31, 16), (36, 19), (31, 17), (33, 20), (33, 21)]:
        out.info('B7', f'C{i} to U{ic} centers', dist(f'C{i}', f'U{ic}'), '<=', 5, 'mm',
            'placement.csv local bypass screen')
    out.lo('B7', 'C18 VOSC droop reserve', cap(18, -1), 0.00005 * HIGH / 0.1, 'uF', COMP + ' 50pF step, 100mV screen')
    out.info('B7', 'C27 vs optional filter', cap(27), '>=', 0.22, 'uF', RX + ' p1')
    out.hi('B7', 'C23 path ESR', path('MAG_C1') + 0.05, 0.2, 'ohm', 'DocID030621 §5, 50mohm MLCC allowance')
    out.need('B7', 'bias and ESR envelopes', LDO + ' need curves incl parallel ESR >=1mohm')
    out.lo('B7', 'U8 bulk incl shared', bulk('V3'), 10, 'uF', 'DocID029682 §5')
    out.lo('B7', 'U10 bulk incl shared', bulk('V3'), 10, 'uF', 'DocID030621 §5')


# State: milliwatts case/thermal.py is given, and the hottest rear or rim point in
# C it finds on any of its meshes. case/watch.py fails if a mesh runs hotter.
MODELLED = {
    'USB, keys driven high and held': (430, 42.1),
    'pack, everything on, keys driven': (370, 40.9),
    'USB, charging until U4 refuses': (605, 41.1),
}


def off_delay_ms():
    # D14 drops C28 to TMP390 VOL(max) plus 0.24 V (BAT54X at 0.1 mA) through
    # R61, five time constants.
    # R56 and R58 then take it from there to DMG1012T Vth(min), ignoring leakage.
    share = r(58, 1) / (r(58, 1) + r(56, -1))
    tau = 1 / (1 / r(56, 1) + 1 / r(58, 1)) * bulk('CHG_OK', 1) / 1000
    return 5 * r(61, 1) * bulk('CHG_OK', 1) / 1000 + tau * math.log((0.4 + 0.24 - 0.4 * share) / (0.5 - 0.4 * share))


def heat(out, load, usb_load, pack_load, fault):
    # One figure for the worn case, rounded up from case/thermal.py at every sustained load.
    theta = 29.2
    # Replace all_on's six pull-ups with USB_N/STAT conflicts and
    # explicit key states. Held inputs and forced outputs are alternatives.
    # SCL, SDA held low draw through pulls, an opposed ACK is a
    # separate edge fault. The kernel must bound it and IR duty.
    pulls = sum(ma(HIGH, i) for i in (15, 32, 33))
    fight = sum(ma(HIGH, i) for i in (6, 7, 34, 55))
    held = [HIGH / (PULL_K + r(i, -1) / 1000) for i in KEYS.values()]
    forced = sum(ma(HIGH, i) for i in KEYS.values())
    ir = led(0)[49]
    base = load - ir - pulls - INTERNAL
    ledger = {
        'V3 electronics incl radio': base,
        'IR carrier': ir * IR_DUTY,
        'STAT, USB_N, IRQ, bus, RESET': fight + pulls,
        'D9 and D10': 2 * white_ma(1, usb=True),
        'D12': sum(led(SYS_MAX)[i] for i in (50, 51, 52)),
        'U2/3/4/5/13 and leakage': usb_load + 2 - load - sum(v for i, v in led(SYS_MAX).items() if i != 49),
    }
    out.detail('W5 sustained after cutoff, 5.25 V USB, keys open, kernel carrier')
    for label, current in ledger.items():
        out.detail(f'  {label:36} {current:7.3f} mA {current * 5.25:8.3f} mW')
    total = sum(ledger.values())
    out.hi('W5', '5.25V after cutoff', 5.25 * total, 13000 / theta, 'mW', f'{total:.4f} mA, {theta}K/W worn screen')
    for net, current in zip(KEYS, held):
        out.detail(f'  {net} held via R{KEYS[net]} and {PULL_K}k pull  +{current:.4f} mA ({MCU})')
    battery = pack_load - INTERNAL + ma(HIGH, 34) + forced
    out.hi('E6', 'pack held, IR stopped', battery - ir, AH, 'mA', PACK + ' after C32')
    out.hi('E6', 'pack at carrier duty', battery - ir * (1 - IR_DUTY), AH, 'mA', PACK + ' keys driven high and pressed')

    # Lowest full-current transition 2.9 V, 1 ohm cell allowance.
    def charge_loss(v):
        return (v - 2.9) * CC_MAX / 1000 + (CC_MAX / 1000) ** 2

    charge = charge_loss(VBUS_MAX) + VBUS_MAX * 0.002
    driven = VBUS_MAX * (total + forced) / 1000
    held_load = total + sum(held)
    combined = VBUS_MAX * held_load / 1000 + charge_loss(VBUS_MAX)
    for name, watts in [
        ('pins static after C32', driven - VBUS_MAX * ir * IR_DUTY / 1000),
        ('5.25V cutoff all held', 5.25 * held_load / 1000),
        ('5.5V cutoff all held', VBUS_MAX * held_load / 1000),
        ('charging idle', charge),
        ('battery 1C', CV_MAX * AH / 1000),
    ]:
        out.hi('W5', name + ' worn', 30 + theta * watts, 43, 'C',
            f'W1 case {watts:.4f} W, {theta} K/W, need <= {13 / watts:.2f} K/W')
    # case/thermal.py, h=4+5.37, 35 C wrist coupled via webbing
    # at 20 W/m2/K, 3 mm gap beside.
    delay = 0.75 + off_delay_ms() / 1000
    charging = 1000 * (driven + charge_loss(VBUS_MAX))
    for state, load_mw in [
        ('USB, keys driven high and held', 1000 * driven),
        ('pack, everything on, keys driven', CV_MAX * (battery - ir * (1 - IR_DUTY))),
        ('USB, charging until U4 refuses', charging),
    ]:
        modelled, celsius = MODELLED[state]
        if load_mw is charging:
            # Allow additional lag into 5 J/K of case and pack (5 g, 1 J/g/K),
            # on top of the 600 s mesh peak.
            celsius += 0.001 * modelled * max(0, delay - 1) / 5
        out.hi('W5', state + ' load', load_mw, modelled, 'mW', 'the load case/thermal.py was given')
        out.hi('W5', state + ' rear/rim', celsius, 43, 'C', 'case/thermal.py')
    out.info('W5', 'driven keys sensitivity', 30 + theta * driven, '<=', 43, 'C',
        f'W1 worn screen at {driven * 1000:.3f}mW, needs <= {13 / driven:.2f} K/W')
    out.need('W5', 'cutoff on wrist', 'case/thermal.py with 605mW maintained reaches 46.81C, see E1')
    # Additional local rise from JEDEC theta JA. Check both charge foldback
    # and survival at 45 C. Reaching foldback invalidates charge timing.
    u2 = charge + (VBUS_MAX - 3.6) * usb_load / 1000
    u3 = (SYS_MAX - LOW) * load / 1000
    out.hi('E2', 'U2 junction charging idle', 25 + (theta + 68.3) * charge, 100, 'C', BQ)
    out.hi('E3', 'U2 junction combined', 45 + theta * combined + 68.3 * u2, 125, 'C', BQ)
    out.hi('E3', 'U3 junction combined', 45 + theta * combined + 230.6 * u3, 125, 'C', LDO)
    out.hi('E6', 'U3 dissipation at 45 C', u3, (125 - 45) / 230.6, 'W', LDO)
    # Remaining static pin conflicts at full simultaneous load.
    shell = 45 + theta * (VBUS_MAX * (usb_load + 2 + fault) / 1000 + charge_loss(VBUS_MAX))
    fault_u2 = u2 + (VBUS_MAX - 3.6) * fault / 1000
    fault_u3 = u3 + (SYS_MAX - LOW) * fault / 1000
    out.hi('E6', 'U2 junction with contention', shell + 68.3 * fault_u2, 125, 'C', BQ)
    out.hi('E6', 'U3 junction with contention', shell + 230.6 * fault_u3, 125, 'C', LDO)
    out.hi('E6', 'U3 power with contention', fault_u3, (125 - shell) / 230.6, 'W', LDO)
    return charge * theta


def thermostat(out, rise):
    # TMP390A2 T7-1/2. Codes are nominal at 25 C, not continuous
    # interpolations. ±1% and 100 ppm/K required for decoding.
    hot = HOT
    cold, hyst = {21500: (0, 5), 18700: (5, 5), 16200: (10, 5), 14000: (15, 5), 511000: (5, 10), 590000: (10, 10)}[
        r(10)
    ]
    for i in (9, 10):
        out.hi('E1', f'R{i} programming tolerance', float(value(f'R{i}').split()[1][:-1]), 1, '%',
            TMP + ' require <=100 ppm/K, <=0.2% drift')
        # Uni-Royal thick film 0402, performance table p3 (>10 ohm).
        tcr = 100 if PARTS[f'R{i}'].item.mpn.startswith('0402WGF') else 200
        out.hi('E1', f'R{i} TCR', tcr, 100, 'ppm/K', TMP + ' Uni-Royal WG p3')
        out.hi('E1', f'R{i} SET capacitance', pf('SETA' if i == 9 else 'SETB') + 10, 50, 'pF', TMP + ' 10pF pad')
    out.need('E1', 'SET resistors life drift <=0.2%', TMP + ' require supplier qualification')
    # Lowest while U4 refuses charge and pulls TEMP_OK to ground.
    vt = VBUS_MIN * r(11, -1) / (r(11, -1) + r(8, 1))
    # R11 and R65 as U4, R56 and D14 see them, each way round.
    source_r = 1 / (1 / r(65, 1) + 1 / (r(11, 1) + r(8, 1)))
    source_min = r(65, -1) / (r(65, -1) + r(11, 1) + r(8, 1))
    foot = 1 / (1 / r(65, 1) + 1 / (r(56, 1) + r(58, 1)))
    source_max = foot / (foot + r(11, -1) + r(8, -1))
    for volts, what in ((VBUS_MAX, 'highest'), (4.8, 'middling')):
        out.hi('E1', f'TEMP_OK over U4 supply, {what} USB', volts * source_max - min(4.5 * 0.98, volts - 0.35), 0.3, 'V',
            f'{TMP} §6.3 pull-up, {BQ} SYS 4.5 V -2% or 0.35 V under USB, no tracking mode at 4.1 V charge')
    out.bounds('E1', 'U4 on SYS', CUTOFF - 0.5, SYS_PEAK, 1.62, 5.5, 'V', TMP + ' 0.5V path allowance')
    # Divide including leakage, two 0.1 uA open drains + 1 uA gate.
    rail = VBUS_MIN
    off = (rail / r(12, 1) - 2e-6) / (1 / r(12, 1) + 1 / r(13, -1))  # allow CE + Q6 2u
    share = r(58, -1) / (r(58, -1) + r(56, 1) + source_r)
    gate = (VBUS_MIN * source_min - 1.2e-6 * source_r) * share - 1e-6 / (1 / r(58, 1) + 1 / r(56, 1))
    out.lo('E1', 'Q6 enable Vgs', gate, 1.0, 'V', FET + ' Vth max at 250 uA, CE needs the next row')
    out.hi('E1', 'Q6 sink to hold CE low', ma(VBUS_MAX, 12) * 1000 + 1, 250, 'uA', FET)
    out.lo('E1', 'Q7 USB sense Vgs', vt, 1.8, 'V', FET)
    out.hi('E1', 'CE charging low', VBUS_MAX * RON / r(12, -1), 0.4, 'V', BQ)
    out.lo('E1', 'CE inhibit high', off, 1.3, 'V', BQ + ' CE high leaves SYS alive')
    out.hi('E1', 'TEMP_OK pull-down', ma(VBUS_MAX, 11), 3, 'mA', TMP)
    off_gate = 0.4 * r(58, 1) / (r(58, 1) + r(56, -1))
    out.hi('E1', 'Q6 off threshold screen', off_gate, 0.5, 'V', FET + ' Vth at 250 uA')
    sink = 1000 * ((rail - 1.3) / r(12, 1) - 1.3 / r(13, -1))
    out.need('E1', 'Q6 at TEMP_OK low', f'{FET} require Id < {sink*1000:.1f}uA at {off_gate:.2f}V, Vth tested at 250uA')
    # First plug with discharged cap. Also test residual charge at hot
    # replug. U4 POR output state unspecified for reset interval.
    cg = bulk('CHG_OK')
    # IGSS with applied VGS is not a current source charging the
    # gate from ground. Use maximum VOL and check Q6 separately.
    discharge = off_delay_ms()
    top = source_max * r(58, 1) / (r(58, 1) + r(56, -1))
    out.hi('E1', 'U4 sink incl C28', ma(VBUS_MAX, 11) + ma(VBUS_MAX, 56) + ma(VBUS_MAX * top, 61), 3, 'mA', TMP)
    charging_r = 1 / (1 / r(58, -1) + 1 / r(56, -1))
    start = -charging_r * cg * math.log1p(-0.5 / (VBUS_MAX * top + charging_r * 1.2e-6)) / 1000
    out.info('E1', 'CHG_OK earliest enable', start, '>=', 1.5 * (10 + 0.65), 'ms', TMP + ' reset + conversion x1.5')
    # A replug too short to reset U4 keeps its standing refusal. A longer one
    # can leave Q6 on only until the first conversion pulls TEMP_OK low.
    out.hi('E1', 'charge before a refusal after replug', 1.5 * (10 + 0.65) + discharge, 1000, 'ms',
        TMP + ' reset + conversion x1.5, then D14')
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
    # Worn simulation: 6.5 K rise in >=35.2s. Screen faster
    # external changes at 1 K/s. Report the cell gradient separately.
    lag = 0.75 + discharge / 1000
    out.hi('E1', 'Q6 stop delay', discharge, (45 - hot - 1.5 - 0.75) * 1000, 'ms', TMP + ' 1K/s, VOL=0.4')
    out.bounds('E1', 'trip incl drift', cold - 1.5 - lag - self_heat, hot + 1.5 + lag, 0, 45, 'C',
        f'{TMP} 1K/s, self {self_heat:.2f}K, delay {lag:.3f}s')
    out.need('E1', 'pack against U4 through the heat pad',
        'case/thermal.py holds the cell in 0..45C from every history it tries, pad fitted')
    out.hi('E2', 'sensor charging at 25', 25 + rise + self_heat + spread * (VBUS_MAX - 2.9) * CC_MAX / 1000,
        hot - 1.5, 'C', TMP + ' case + U2 spread, else pauses')


def charging(out):
    for i in (1, 2):
        out.bounds('E2', f'CC{i} Rd', r(i, -1), r(i, 1), 5100 * 0.8, 5100 * 1.2, 'ohm', USB)
    out.hi(
        'E1', 'R3 VSET tolerance', float(value('R3').split()[1][:-1]), 1, '%', BQ + ' nominal programming resistor'
    )
    out.lo('E1', 'R4 vs ISET short', r(4, -1), 264, 'ohm', BQ)
    out.need(
        'E1', 'PCM trip and release limits', PACK + ' PCM fitted, require over/under-voltage and short specs'
    )
    out.hi('E1', 'CV high', CV_MAX, FULL, 'V', BQ + ' ' + PACK)
    out.bounds('E1', 'fast charge', CC_MIN, CC_MAX, 40, AH, 'mA', BQ + ' 10% spec region to 1C')
    out.hi('E1', 'precharge', PRE_MAX, AH, 'mA', BQ)
    out.hi('E1', 'trickle', 7 * 1.5, AH, 'mA', BQ + ' +50%')
    out.bounds('E1', 'termination', TERM_MIN, TERM_MAX, 0, PRE_MAX, 'mA', BQ)
    out.info('E2', 'termination vs capacity test', TERM_MAX, '<=', 0.01 * AH, 'mA', PACK + ' earlier is safe')
    # PKCELL only specifies a 4.2..3.0 V cycle. BU-409 T2 estimates
    # saturated 80/90/100% at 4.0/4.1/4.2 V. Keep 3 points for early
    # termination. Reserve the entire 0..5% interval (3.27..3.61 V)
    # on the CDMFC LiPo 1S chart. Allow 100 mV sag at 0.2C.
    # cdmfc.org/archives/jun20/html/lipo_voltage.html
    tail = 0.05
    out.hi('B7', 'cutoff plus 0.2C sag', CUTOFF + 0.10, 3.61, 'V', 'CDMFC LiPo 1S 5% typical proxy')
    saturated = min(1, 1 - (FULL - VSET))
    typical = saturated - 0.03 - tail
    usable = min(1, 1 - (FULL - CV_MIN)) - 0.03 - tail
    out.lo('B7', 'usable nominal pack', AH * typical, 0.8 * AH, 'mAh',
        f'BU-409 T2, CDMFC 1S less 3+{100*tail:.1f} points to {CUTOFF}V, need tail <= {100*(saturated-.83):.1f}%')
    out.info('B7', 'usable minimum pack', MIN_AH * usable, '>=', 0.8 * AH, 'mAh', PACK + ' low CV')
    out.need('E2', 'verify 4.1V capacity and taper', PACK + ' only specifies 4.2 to 3.0 V')
    # Conditional time budget at 25 C, no DPM or thermal pauses.
    # Allocate 5% precharge, 70% CC, then exponential CV decay to
    # Iterm across 15%. Log mean is the average exponential current.
    full = AH * min(1, 1 - (FULL - CV_MAX))  # longest modeled charge
    pre = 0.05 * full / PRE_MIN
    cv = 0.15 * full * math.log(CC_MIN / TERM_MIN) / (CC_MIN - TERM_MIN)
    t90 = pre + 0.70 * full / CC_MIN + cv
    out.hi('E2', 'precharge duration', pre, 0.25 * 6, 'h', BQ + ' allocate 5%')
    out.hi('E2', 'time to 90% of 4.1V full', t90, 4, 'h',
        f'{BQ} {full:.2f}mAh, 5/70/15 points, exponential CV {cv:.2f}h')
    out.hi('E2', 'fast safety timer', t90, 6, 'h', BQ + ' no pauses')
    # BU-808 text preceding table 4 gives another rule of thumb
    # (10 points per 70mV), useful to expose life sensitivity.
    return usable, typical, 1 - (FULL - VSET) * 0.10 / 0.070 - 0.03 - tail
