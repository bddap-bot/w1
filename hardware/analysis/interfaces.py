"""Clock, status, bus and fault-current checks."""

import math
import re
from itertools import product

from circuit import MODULE, PARTS, nets
from . import (
    ACC, AH, ALS, BQ, BUF, CAT, FET, GAUGE, GPIO, PINS, drive, HIGH, IR, LCD, LDO, MCU, R_HIGH, MIC, RGB, RX, SYS_MAX, VBUS_MAX, WHITE, cap,
    nominal, path, pf, r, value, vias)
from .power import CV_MAX, KEYS, PULL_K, adapter, IR_DROP, IR_MA, MIC_DROP, MIC_MA, RON, led, ma

BAT54 = 'CJ BAT54X p1'
XTAL = 'Epson Q13FC13500003 p1 / UBX T11'
SWITCH = 'EVQP7/P3/9P7 p1'
CONTACT, INSULATION = 0.5, 100e6  # ohm, apply 100 V insulation test as ohmic
PULL_MAX = 16000  # UBX-19033353 p19 T10, adapter.rs PULLED_UP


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
    # U8 push-pull INT1 during the wake test. Double the 0.2 V
    # output loss at 4 mA (T5, 25 C) for supply and temperature.
    irq = 0.4 + r(34, 1) * 1e-6
    out.lo('B7', 'MOTION_INT high', low - irq, 0.7 * low, 'V', ACC + ' x2, 1uA vs ' + MCU)
    out.hi('B7', 'MOTION_INT low', irq, 0.3 * low, 'V', ACC + ' x2, 1uA vs ' + MCU)
    out.lo('B7', 'RESET released', low - r(15, 1) * 1e-6, 0.7 * low, 'V', MCU + ' R15 only, 1uA')
    en = (SYS_MAX / r(14, -1) + 1e-6) * (CONTACT + path('EN') + 0.1)
    out.hi('B7', 'SW4 EN pressed low', en, 0.4, 'V', LDO + ' 1uA, 0.1 ohm return, ' + SWITCH)
    # Report voltage at pack connector during discharge and charge.
    error = 20 + 0.625 + 105 * (path('BAT') + 0.10)  # 19-6171 p2, half LSB + return/lead allowance
    out.info('IO14', 'maximum current at 50mV', (50 - 20 - 0.625) / (path('BAT') + 0.10), '>=', 105, 'mA',
        GAUGE + ' incl lead')
    out.hi('IO14', 'steady gauge 16x average', error, 50, 'mV', GAUGE + ' 100 mohm harness/return')
    out.info('IO14', 'nominal copper estimate', 20 + 0.625 + 105 * (nominal['BAT'] + 0.002 * vias['BAT'] + 0.1),
        '<=', 50, 'mV', GAUGE + ' 35/17.5 um Cu')
    out.hi('IO14', 'quiet sample after steady 5mA', 20 + 0.625 + 5 * (path('BAT') + 0.10), 50, 'mV',
        GAUGE + ' wake, wait 16 x 250ms (+3.5%), hibernate interval 45s')
    for i in (6, 7):
        vol = 0.4 + (HIGH - 0.4) * r(i, 1) / (PULL_K * 1000 + r(i, 1))
        out.hi('IO14', f'R{i} STAT low', vol, 0.3 * low, 'V', BQ + ' T6-2 charging H/L only with BAT')
        out.lo('IO14', f'R{i} STAT high', low - (PULL_MAX + r(i, 1)) * 1e-6, 0.7 * low, 'V', BQ)
    out.hi('IO14', 'USB_N asserted', (HIGH * (r(55, 1) + RON) / (PULL_K * 1000 + r(55, 1) + RON)), 0.3 * low, 'V',
        FET + ' 11k pull')
    out.lo('IO14', 'USB_N released', low - (PULL_MAX + r(55, 1)) * 1e-6, 0.7 * low, 'V', FET + ' allow 1uA drain')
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
        out.lo('B7', line + ' high', low - 6e-6 * r(pull, 1), 0.8 * low, 'V', 'DocID029682 T5, 1uA per input')
    # nRF52840 PDMCLKCTRL 1280K, RATIO 80, standard mode.
    clk = 32 / 25
    out.bounds('IO9', 'PDM clock', clk, clk, 1, 3.3, 'MHz', MIC + ' 4413_417 PDM')
    out.bounds('IO9', 'PDM duty', 12 / 25 * 100, 13 / 25 * 100, 40, 60, '%', MIC)
    out.lo('IO9', 'sample rate', clk * 1000 / 80, 16, 'kHz', MIC)
    out.hi('IO9', 'clock edge', math.log(9) * (0.6 / 0.008) * (pf('MIC_CK') + 15) * 0.001, 25, 'ns',
        MIC + ' 15pF pin')
    rail = low - MIC_DROP
    out.lo('IO9', 'U14 CLK in high', low - 0.4, 2.0 + 0.1, 'V', BUF + ' 3V +100mV allowance')
    out.hi('IO9', 'U14 CLK in low', 0.4, 0.4, 'V', BUF + ' VT- min at 2.3V')
    out.lo('IO9', 'clock high', rail - 0.1, 0.65 * rail, 'V', BUF + ' / ' + MIC)
    out.hi('IO9', 'clock low', 0.1, 0.35 * rail, 'V', BUF + ' / ' + MIC)
    # MK1 VOH/VOL specified at 0.5 mA. Also estimate loss at
    # 1 uA load via a secant resistance. MK1 and U1 do not share VDD.
    leakage = 1e-6 * (r(35, 1) + 0.3 * HIGH / 0.0005)
    out.lo('IO9', 'DATA high leakage model', rail - leakage, 0.7 * low, 'V', MIC + ' 1uA')
    out.hi('IO9', 'DATA low leakage model', leakage, 0.3 * low, 'V', MIC + ' 1uA')
    out.hi('IO9', 'DATA settling',
        50 + 15 + math.log(9) * (r(35, 1) + 0.3 * HIGH / 0.0005) * (pf('MIC_DATA') + 10) * 0.001,
        1000 * 0.48 / clk, 'ns', MIC + ' T6, 10pF pin + 15ns clock buffer, secant driver')
    out.hi('IO9', 'CLK above MK1 supply', 0, 0.3, 'V', MIC)
    out.lo('IO9', 'startup discard', 25, 20, 'ms', MIC + ' modes of operation')
    out.hi('E6', 'U14 CLK high with MK1 off', HIGH, 5.5, 'V', BUF + ' Ioff')
    out.lo('IO13', 'U12 OUT high', low - IR_DROP - IR_MA * r(40, 1) / 1000 - 0.25 - 1e-6 * (r(41, 1) + 33000),
        0.7 * low, 'V', RX + ' allow 1uA leakage')
    out.hi('IO13', 'U12 OUT low', 0.1 + 1e-6 * r(41, 1), 0.3 * low, 'V', RX + ' 1uA')
    out.lo('IO13', 'OUT high leakage budget',
        1e6 * (0.3 * low - IR_DROP - IR_MA * r(40, 1) / 1000 - 0.25) / (r(41, 1) + 49500), 1, 'uA', RX + ' 1uA screen')
    out.hi('IO13', 'U12 OUT settling', math.log(9) * (r(41, 1) + 33000 * 1.5) * (pf('IR_RX') + 10) * 1e-6,
        (10 - 6) * 1e6 / 38000, 'us', RX + ' min demodulated 10-cycle burst less 6 cycles, 10pF pin')
    for i in (16, 17):
        for state, rail in [('powered', low), ('off', 0)]:
            # Worst possible injection (ideal short to rail). Its drop is
            # read between the sheet's maxima on a log current scale.
            inj = ma(3.3 - rail, i)
            vf = 0.24 + 0.08 * max(0, math.log10(inj / 0.1)) + 0.05
            out.hi('E4', f'R{i} {state} probe current', inj, 200, 'mA', BAT54 + ' DC')
            if rail:
                out.hi('E4', f'R{i} powered over rail', min(3.3 - rail, vf), 0.3, 'V', BAT54 + ' +50mV cold vs ' + MCU)
            else:
                out.info('E4', f'R{i} off over rail', vf, '<=', 0.3, 'V', BAT54 + ' prohibit unpowered probe')
        # The processor's own pull fights the probe: up on SWDIO, down on SWCLK. Both are screened at 30%.
        out.hi('B9', f'R{i} SWD level lost to pull', r(i, 1) / (r(i, 1) + 1000 * PULL_K), 0.3, 'V3', MCU + ' 11k pull')
        out.hi('B9', f'R{i} SWD settling 250kHz', math.log(9) * r(i, 1) * (10 + 10 + 50) * 0.001, 2000, 'ns',
            BAT54 + ' 10p+10p pin+50p cable')
    out.info('E4', 'off SWD possible backfeed', sum(ma(3.3, i) for i in (16, 17)), '<=', 0, 'mA',
        'no rail sink guaranteed, disconnect probe before off')


def stress(out, low):
    # Continuous fault power in each actual resistor, not a pulse
    # rating. BZ series pair is DC blocked. At high frequency allow
    # full supply across pair. C26 bleeder sees bridge reversal.
    currents = led(SYS_MAX)
    for i, limit, src in [
        (47, 40, WHITE), (48, 40, WHITE), (49, 70, IR), (50, 30, RGB), (51, 20, RGB), (52, 20, RGB),
    ]:
        out.hi('E6', f'D{ {47: 9, 48: 10, 49: 11}.get(i, 12) } channel {i} continuous', currents[i], limit, 'mA', src)
    out.hi('E6', 'D11 junction', 45 + 390 * HIGH * currents[49] / 1000, 100, 'C', IR)
    out.hi('E6', 'D9/10 junction', 45 + 64 * SYS_MAX * max(currents[47], currents[48]) / 1000, 105, 'C', WHITE)
    for i, limit in [(50, 75), (51, 82), (52, 80)]:
        out.hi('E6', f'R{i} RGB die', SYS_MAX * currents[i], limit, 'mW', RGB)
    for q, current in enumerate(
        [
            currents[49],
            currents[50],
            currents[51],
            currents[52],
            ma(VBUS_MAX, 12),
            ma(HIGH, 55),
            0.63 * 1000 / r(60, -1),
        ],
        2,
    ):
        out.hi('E6', f'Q{q} drain on', current, 450, 'mA', FET + ' at 85 C')
        out.hi('E6', f'Q{q} Vgs', HIGH if q <= 5 else VBUS_MAX, 6, 'V', FET)
        out.hi('E6', f'Q{q} Vds', VBUS_MAX, 20, 'V', FET)
        # Include linear operation at half rail (maximum power transfer).
        out.hi('E6', f'Q{q} power', max(current**2 * RON / 1000, VBUS_MAX * current / 4), 140, 'mW',
            FET + ' half 25 C rating')
    battery = led(CV_MAX)
    watts = max((v - 2.4) * (i[47] + i[48]) + 0.75 * v for v, i in ((SYS_MAX, currents), (CV_MAX, battery))) / 1000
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
        elif i in (47, 60):
            voltage = 0.63
        elif i == 57:
            voltage = SYS_MAX * r(57, 1) / r(14, -1)
        elif i == 59:
            voltage = 0  # in series with C3, carries only its charge
        elif i in (30, 31):
            # A pin stuck high against a sensor holding the bus low. High drive
            # sinks at most 14 mA at 0.4 V, and its resistance only rises above that.
            voltage = HIGH * r(i, -1) / (r(i, -1) + 0.4 / 0.014)
        elif i in currents:
            voltage = currents[i] * r(i, -1) / 1000
        elif i == 40:
            voltage = r(i, 1) * IR_MA / 1000
        elif i in (56, 58, 65):
            voltage = VBUS_MAX
        power = voltage**2 * 1000 / r(i, -1)
        out.hi('E6', f'{ref} {part.item.value}', power, 62.5, 'mW', part.item.maker + ' 0402 1/16 W')
    # UBX-19033353 T2,10. No absolute GPIO current table. Compare
    # to characterized drive, flag unbounded push-pull conflicts.
    # Allow a pressed key against a driven pin. Kernel owns I2C,
    # IR_RX, MIC_DATA and COM_SENSE (inputs only).
    faults = {**KEYS, 'STAT1': 6, 'STAT2': 7, 'MOTION_INT': 34, 'USB_N': 55}
    transient = 0
    for pin in MODULE:
        net = pin['net']
        if net == '-' or pin['mode'] in ('power', 'crystal', 'debug'):
            continue
        limit = drive(net)
        if net in faults:
            current = ma(HIGH, faults[net])
            transient += current
        elif net in ('SDA_MCU', 'SCL_MCU'):
            current = ma(HIGH, 32 if net == 'SDA_MCU' else 33)
        elif net == 'FLASH':
            current = HIGH / 100  # CAT T2, internal 200k allow -50%
        elif net in ('BUZZ_A', 'BUZZ_B'):
            current = 0  # after C26 charges, report reversal below
        elif net == 'IR_EN':
            current = IR_MA
        elif net == 'MIC_EN':
            current = MIC_MA + 0.010 + HIGH * 1.28 * 0.08
        else:
            pulls = [
                int(ref[1:])
                for ref, p in PARTS.items()
                if ref.startswith('R') and net in p.nets.values() and set(p.nets.values()) & {'GND', 'V3'}
            ]
            current = sum(ma(HIGH, i) for i in pulls)
        if net in faults and current > limit:
            out.need('E6', pin['pin'] + ' ' + net + ' contention',
                f'{GPIO} {current:.2f}mA vs {limit:g}mA drive test, no damage threshold')
        else:
            out.hi('E6', pin['pin'] + ' ' + net + ' DC demand', current, limit, 'mA', GPIO + ' UBX T2')
    out.info('E6', 'BUZZ bridge reversal pulse', 2 * HIGH * 1000 / (r(37, -1) + r(38, -1)), '<=', 5, 'mA',
        GPIO + ' pulse only, confirm edge current')
    out.hi('E6', 'U8 interrupt contention', ma(HIGH, 34), 0.5, 'mA', 'DocID029682 T5, load screen')
    out.hi('E6', 'U2 STAT contention', max(ma(HIGH, i) for i in (6, 7)), 20, 'mA', BQ)
    out.hi('E6', 'U6 output continuous', ma(HIGH, 25), 50, 'mA', BUF)
    out.lo('E6', 'gate high drive', low - 0.4, 1.8, 'V', FET)
    out.hi('E6', 'gate low forced', 0.4, 0.5, 'V', FET + ' Vth at 250uA')
    for line, freq in [
        ('IR_TX', 38000), ('MIC_CLK', 1280000), ('MIC_DATA', 1280000), ('LCD_SCLK', 500000), ('LCD_SI', 500000),
        ('SDA_MCU', 100000), ('SCL_MCU', 100000), ('FLASH', 9000), ('RGB_R', 9000), ('RGB_G', 9000),
        ('RGB_B', 9000),
    ]:
        out.hi('E6', PINS[line] + ' ' + line + ' pin rate', freq, 9999 if drive(line) == 0.5 else 8000000, 'Hz',
            MCU + ' UBX T2, 8MHz fast pad design ceiling')

    return transient


def buttons(out):
    # U1's pull and thresholds track the same VDD. Evaluate both logic
    # margins at the panel floor (also checked during E3 steps). The
    # absolute margin is smallest there for a valid divider. Leakage
    # sources current when pressed and sinks it when released.
    vdd, leakage = 2.7, 1e-6  # LD-26X06A pp10-11, GPIO allowance
    pull = PULL_K * 1000
    vil, vih = 0.3 * vdd, 0.7 * vdd  # UBX-19033353 T10
    src = f'UBX-19033353 T10, {SWITCH}, {LCD} floor, 1uA'
    inputs = {p['net'] for p in MODULE if p['mode'] == 'active_low'}
    # Check membership in the firmware list used by restore_pins.
    rust = adapter.read_text() if adapter.exists() else ''
    pins = re.search(r'^\s*(?:pub(?:\(crate\))?\s+)?const\s+PULLED_UP\s*:[^=]+=\s*\[([^]]*)\]',
                     re.sub(r'//.*|/\*[\s\S]*?\*/', '', rust), re.M)
    pulled = {name.strip() for name in pins[1].split(',')} if pins else set()
    usable = set()
    for net, i in KEYS.items():
        sw, node = 'SW' + net[-1], net + '_SW'
        wired = (net in inputs & pulled and value(sw) == 'EVQP7J01P'
                 and set(PARTS[sw].nets.values()) == {node, 'GND'}
                 and set(PARTS[f'R{i}'].nets.values()) == {net, node})
        out.proof('B7', net + ' active low path', wired, f'pins.csv, circuit.py R{i} {sw}, adapter.rs PULLED_UP')
        down = r(i, 1) + path(net) + path(node) + CONTACT + 0.1  # allow 100 mohm return
        pressed = (vdd + leakage * pull) * down / (pull + down)
        # Omitting the series resistor maximizes open-contact leakage.
        released = (vdd - leakage * PULL_MAX) / (1 + PULL_MAX / INSULATION)
        out.hi('B7', net + ' pressed low', pressed, vil, 'V', src + f' R{i} max, 11k up, 0.1 ohm return')
        out.lo('B7', net + ' released high', released, vih, 'V', src + ' 16k up, 100Mohm open')
        out.lo('B7', net + ' contact current', 1000 * (vdd - leakage * PULL_MAX) / (PULL_MAX + down),
            0.010, 'mA', SWITCH + ' 16k up, 1uA')
        if wired and pressed <= vil and released >= vih:
            usable.add(net)
    return usable


def platform(out):
    # Hardware prerequisites only. No throughput, isolation or crash
    # recovery claims about software from the presence of peripherals.
    src = 'UBX-19033353 p5, T1-2'
    antennas = sum(p['pin'] in ('P0.09', 'P0.10') and p['net'] != '-' for p in MODULE)
    out.info('IO4', 'NFC pins connected', antennas, '>=', 2, 'pins', src + ' omitted, no loop to qualify at 10mm')
    out.lo(
        'P1', 'minimum link goodput', 1e6 * 0.05, 256 * 1024 * 8 / 60, 'bit/s', src + ' assume 5% payload on 1M PHY'
    )
    out.lo('P2', 'app RAM after system', 256 - 128, 128, 'KiB', src + ' reserve 128KiB for system')
    out.lo('P3', 'two 256KiB images', 1024 - 2 * 256, 512, 'KiB', src + ' 512KiB available to system incl metadata')
    out.proof('P4', 'hardware shutdown path',
        set(PARTS['SW4'].nets.values()) == {'EN_SW', 'GND'}
        and set(PARTS['R57'].nets.values()) == {'EN', 'EN_SW'} and not {'EN', 'EN_SW'} & set(PINS),
        'circuit.py SW4 through R57, independent of U1, see E5')
    for req in ('P5', 'P6'):
        out.proof(req, 'on-chip random generator', value('U1') == 'BMD-340',
            src + ' check generation and erasure in firmware')
    keys = buttons(out)
    out.proof('P7', 'default app I/O', 'KEY1' in keys and {'LCD_SCLK', 'LCD_SI', 'LCD_SCS', 'FLASH'} <= PINS.keys(),
        src + ' clock.rs Key::One, see B7 key levels, T1, T3 and IO11')
