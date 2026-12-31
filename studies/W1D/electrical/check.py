"""Verify the D2 pin plan and generate the schematic and electrical review files."""
import argparse
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict
from itertools import combinations
import json
from math import exp, isclose, log
import sys

from design import HERE, OUT, design
from input_power import ohms, usb_limits
import schematic
import lcd_capture
import rail_capture
import usb_capture
import usb_inrush

sys.path.insert(0, str(HERE.parent))
import rail

BUS = {'MOTION': {'U7': 0x19}, 'SENS': {'U10': 0x1e, 'U11': 0x5c, 'U12': 0x10}}
RESOURCES = {'display': 'SPIM2', 'motion': 'TWIM0', 'sensors': 'TWIM1', 'mic': 'PDM',
             'ir_tx': 'PWM0', 'flashlight': 'PWM1', 'rgb': 'PWM2', 'sounder': 'PWM3'}

# Raytac MDBT50Q-1MV2 rev K, §2.5 pp. 16–19 and §2.1 p. 7 (including D+).
# https://akizukidenshi.com/goodsaffix/MDBT50Q-1MV2.pdf#page=16
# Physical pad order is fixed by the module, independent of the board nets.
# Keep this check independent of pins.csv, which drives both U1 and the BSP.
RAYTAC_PINS = tuple("""
    GND   GND   P1.10 P1.11 P1.12 P1.13 P1.14 P1.15 P0.03 P0.29
    P0.02 P0.31 P0.28 P0.30 GND   P0.27 P0.00 P0.01 P0.26 P0.04
    P0.05 P0.06 P0.07 P0.08 P1.08 P1.09 P0.11 VDD   P0.12 VDDH
    DCCH  VBUS  GND   D-    D+    P0.14 P0.13 P0.16 P0.15 P0.18
    P0.17 P0.19 P0.21 P0.20 P0.23 P0.22 P1.00 P0.24 P0.25 P1.02
    SWDIO P0.09 SWDCLK P0.10 GND  P1.04 P1.06 P1.07 P1.05 P1.03
    P1.01
""".split())


# AEM13920 v2.5 tables 1–3 and 12–16. List physical leads MSB first.
# VINT (28), GND (36) and TH_MON (38) interrupt the source bit order.
STRAPS = {
    'storage': ((24,23,22), 'STO2 STO1 STO0', 'HLH'),
    'load': ((11,10,9), 'LOAD2 LOAD1 LOAD0', 'LLL'),
    'solar': ((31,30,29,27,26), 'S1CFG4 S1CFG3 S1CFG2 S1CFG1 S1CFG0', 'HLHLH'),
    'unused': ((39,37,35,34,33), 'S2CFG4 S2CFG3 S2CFG2 S2CFG1 S2CFG0', 'HHHHH'),
    'modes': ((25,32), 'SRC1_MODE SRC2_MODE', 'HH'),
}


def strap_bits(part, row):
    pins, labels, _ = STRAPS[row]
    assert [part.pins[str(i)] for i in pins] == labels.split(), row
    levels = [part.nets[str(i)] for i in pins]
    assert set(levels) <= {'-', 'GND'}, (row, levels)
    return ''.join('H' if n == '-' else 'L' for n in levels)


def strap_faults(part):
    """Single assembly faults. Report nominal profiles, never physical trip limits."""
    def flip(pin, row):
        bad = deepcopy(part)
        old = bad.nets[str(pin)]
        bad.nets[str(pin)] = 'GND' if old == '-' else '-'
        return strap_bits(bad, row)

    # Only the intended profile and single changes from it.
    profiles = {'HLH': (3., 3.30, 4.13), 'LLH': (3., 3.21, 3.90),
                'HHH': (2.61, 2.70, 3.90), 'HLL': (3.51, 3.60, 3.90)}
    rows = {}
    for pin in STRAPS['storage'][0]:
        bits = flip(pin, 'storage')
        assert profiles[bits][2] <= 3.90
        rows[str(pin)] = dict(bits=bits, thresholds_V=profiles[bits],
                              reference_charge_C=(-40,85) if bits=='HHH' else (0,45))
    assert rows['23']['bits'] == 'HHH'
    assert flip(27, 'solar')[-3:] == 'HHH' and part.nets['1'] == '-'
    buck = {'LLH': .6, 'LHL': .9, 'HLL': 1.5}
    return dict(intended_V=profiles[strap_bits(part, 'storage')], storage_flip=rows,
                load_open_V={str(i):buck[flip(i, 'load')] for i in (9,10,11)},
                open_27='ZMPP selected with pin 1 floating')


def audit(pins, parts):
    module = parts['U1']
    assert module.value == 'MDBT50Q-1MV2'
    assert len(module.pins) == len(pins) == len(RAYTAC_PINS) == 61
    for pad, (row, expected) in enumerate(zip(pins, RAYTAC_PINS, strict=True), 1):
        assert row['pad'] == str(pad)
        actual = row['pin'], module.pins.get(str(pad))
        assert actual == (expected, expected), f'U1.{pad} expects {expected}, CSV and symbol have {actual}'
    gpios = [p for p in pins if p['pin'].startswith('P')]
    assert {p['pin'] for p in gpios} == {f'P{x}.{y:02}' for x, width in [(0, 32), (1, 16)] for y in range(width)}
    used = {p['net']: p['pin'] for p in gpios if p['mode'] != 'nc'}
    assert len(used) == sum(p['mode'] != 'nc' for p in gpios)
    for row in pins:
        pad, mode, net = int(row['pad']), row['mode'], row['net']
        assert (mode == 'nc') == (net == '-')
        assert parts['U1'].nets[str(pad)] == net
        if pad in {*range(3, 15), 50, 52, 54, *range(56, 62)}:
            assert mode in {'nc', 'enable', 'slow', 'active_low', 'wake', 'adc', 'nfc'}, row
            assert net in {'-', 'SENS_EN', 'IR_EN', 'BAT_EN', 'KEY1', 'KEY2', 'KEY3',
                           'MOTION_INT', 'AUX6', 'BAT_SENSE', 'NFC1', 'NFC2'}, row
    assert [used[k] for k in 'XL1 XL2 NFC1 NFC2 RESET BAT_SENSE'.split()] == [
        'P0.00', 'P0.01', 'P0.09', 'P0.10', 'P0.18', 'P0.28']
    nets = defaultdict(list)
    for ref, p in parts.items():
        assert p.pins.keys() == p.nets.keys()
        for pad, name in p.nets.items():
            if name != '-':
                nets[name].append(ref+'.'+pad)
    for name, terms in nets.items():
        assert len(terms) > 1, name
    assert all(len(set(bus.values())) == len(bus) for bus in BUS.values())
    assert len(set(RESOURCES.values())) == len(RESOURCES)
    assert set(parts['U1'].nets.values()).isdisjoint({'STO', 'PV', 'VBUS', 'VIN5', 'SENS', 'IR3', 'VINT'})

    def net(ref, pads, names):
        expected = names.split()
        assert [parts[ref].nets[n] for n in pads.split()] == expected, (ref, pads, names)

    def only(name, terminals):
        assert sorted(nets[name]) == sorted(terminals.split()), (name, nets[name])

    net('U1', '1 2 15 33 55 28 30 31 32 34 35', 'GND GND GND GND GND V3 V3 - GND - -')
    net('U1', '17 18 40 51 52 53 54', 'XL1 XL2 RESET SWDIO NFC1 SWDCLK NFC2')
    # No other load on either leg of the 32.768 kHz recovery and LCD clock.
    only('XL1', 'U1.17 Y1.1 C3.1')
    only('XL2', 'U1.18 Y1.2 C4.1')
    for ref in ('C3', 'C4'):
        net(ref, '2', 'GND')
    for i in range(1,5):
        assert parts[f'SW{i}'].value == 'EVQP7J01P'
    net('SW1', '1 1p 2 2p', 'RESET RESET GND GND')
    net('R1', '1 2', 'RESET V3')
    for i in (1, 2, 3):
        net(f'SW{i+1}', '1 1p 2 2p', f'KEY{i}_SW KEY{i}_SW GND GND')
        net(f'R{45+i}', '1 2', f'KEY{i} KEY{i}_SW')
        net(f'R{i+1}', '1 2', f'KEY{i} V3')
    # Walk the panel in Sharp order, independently of schematic iteration.
    contacts = '10 9 8 7 6 5 4 3 2 1'
    assert [parts['J1'].pins[k] for k in contacts.split()] == (
        'SCLK SI SCS EXTCOMIN DISP VDDA VDD EXTMODE VSS VSSA'.split())
    net('J1', contacts, 'LCD_SCLK LCD_SI LCD_SCS LCD_VCOM DISP V3 V3 V3 GND GND')
    net('U2', '2 3 4 5', 'LCD_DISP GND DISP V3')
    net('C10', '1 2', 'V3 GND')
    # Sharp LD-2023X05 Fig. 10-1 specifies the DISP capacitor return to VSS.
    only('DISP', 'C7.1 U2.4 J1.6')
    net('C7', '2', 'GND')
    assert parts['C7'].value == '560p'
    for ref, value in [('C8','1u VDDA'), ('C9','1u VDD')]:
        net(ref, '1 2', 'V3 GND')
        assert parts[ref].value == value
    only('NFC1','U1.52 L1.1 C5.1')
    only('NFC2','U1.54 L1.2 C6.1')
    assert parts['L1'].value == 'AANI-CH-0029'
    assert BUS['MOTION']['U7'] == 0x19
    for i, signal in [(53, 'SCLK'), (54, 'SI'), (5, 'SCS'), (6, 'DISP'), (7, 'VCOM')]:
        net(f'R{i}', '1 2', f'LCD_{signal} GND')
        assert parts[f'R{i}'].value == '100k'
    for i, name in enumerate('SWDCLK SWDIO GND RESET VTREF GND AUX1 AUX2 AUX3 AUX4 AUX5 AUX6 GND VMON'.split(), 1):
        net(f'TP{i}', '1', name)
    for ref, signal, test_pad in [('R8', 'VTREF', 'TP5'), ('R9', 'VMON', 'TP14')]:
        net(ref, '1 2', f'V3 {signal}')
        only(signal, f'{ref}.2 {test_pad}.1')
        assert parts[ref].value == '1k'

    net('J2', 'A5 B5 A9 B9 A12 B12 SH1 SH2 SH3 SH4', 'CC1 CC2 VBUS VBUS GND GND GND GND GND GND')
    for i in (1, 2):
        net(f'R{9+i}', '1 2', f'CC{i} GND')
        assert parts[f'R{9+i}'].value == '5k1'
        only(f'CC{i}', f'J2.{"AB"[i-1]}5 R{9+i}.1 TVS{i+1}.1')
    for i, rail_name in enumerate(('VBUS', 'CC1', 'CC2'), 1):
        net(f'TVS{i}', '1 2', rail_name+' GND')
        assert parts[f'TVS{i}'].value == 'ESD441DPLR'
    only('VBUS', 'J2.A9 J2.B9 C11.1 TVS1.1 U3.5 R12.1')
    only('UV', 'U3.1 R12.2 R13.1')
    only('OV', 'U3.2 R13.2 R15.1')
    only('ILIM', 'U3.9 R16.1')
    net('R15', '1 2', 'OV GND')
    net('R16', '1 2', 'ILIM GND')
    only('VSAFE', 'U3.6 C43.1 C44.1 U17.4 U17.6')
    only('VLIM', 'U17.1 R17.1')
    only('ISET', 'U17.2 R14.1')
    net('U17', '1 2 3 4 5 6 EP', 'VLIM ISET - VSAFE GND VSAFE GND')
    net('R14', '1 2', 'ISET GND')
    net('C44', '1 2', 'VSAFE GND')
    assert parts['U17'].value == 'TPS2553DRVR-1'
    assert parts['R14'].value == '133k' and parts['C44'].value == '220n'
    only('DVDT', 'U3.7 C12.1')
    only('VIN5', 'R17.2 C13.1 U4.15')
    for i, rail_name in [(11, 'VBUS'), (12, 'DVDT'), (43, 'VSAFE'), (13, 'VIN5')]:
        net(f'C{i}', '1 2', rail_name+' GND')
    net('U3', '1 2 3 4 5 6 7 8 9 10', 'UV OV - - VBUS VSAFE DVDT GND ILIM -')
    assert parts['U3'].value == 'TPS259474LRPWR'
    assert parts['U3'].pins['3'] == 'PG' and parts['U3'].pins['4'] == 'PGTH'
    net('J3', '1 2 3 4', 'GND STO NTC GND')
    assert parts['J3'].value == 'BM04B-SURS-TF(LF)(SN)'
    assert parts['J3'].pins == {'1':'NTC_RET', '2':'POS', '3':'NTC', '4':'NEG'}
    only('NTC', 'J3.3 U4.38 R19.2')
    only('IMAX', 'U4.16 R18.1')
    only('VINT', 'U4.28 C15.1')
    net('PV1', 'POS NEG', 'PV GND')
    only('PV', 'PV1.POS U4.2')
    only('PVBUF', 'U4.3 L2.1 C14.1 C45.1')
    only('PVSW', 'U4.4 L2.2')
    only('TH_REF', 'U4.40 R19.1')
    for ref, val, node in [('C14','4u7','PVBUF'),('C15','10u','VINT'),('C16','47u','STO'),
                           ('C45','2u2 X7R 10V','PVBUF'), ('R18','1k5','IMAX')]:
        assert parts[ref].value == val
        net(ref,'1 2',node+' GND')
    assert parts['U4'].value == '10AEM13920J0001' and parts['L2'].value == '33uH'
    net('U4', '1 5 6 7 8 12 13 14 17 18 19 20 21 36 40 EP',
        '- - GND GND GND - STO - GND - GND GND - GND TH_REF GND')
    for row, (_, _, expected) in STRAPS.items():
        assert strap_bits(parts['U4'], row) == expected, row
    assert parts['U5'].value == 'TPS3840PL33DBVR'  # Active-low push-pull, 3.3 V
    only('DELAY', 'U5.5 C18.1')
    net('U5', '1 2 3 4 5', 'RUN STO GND - DELAY')
    net('U6', '1 2 3 4 5 6 7 8 9 10 EP', 'RUN GND GND GND SET3 V3 LX2 GND LX1 STO GND')
    only('RUN', 'U5.1 U6.1')
    only('SET3', 'U6.5 R20.1')
    only('LX1', 'U6.9 L3.1')
    only('LX2', 'U6.7 L3.2')
    assert parts['U6'].value == 'TPS63900DSKR'
    assert parts['L3'].value == '2u2H'
    for ref, value, node in [('C17','220n','STO'), ('C18','100n','DELAY'),
                             ('R20','13k3','SET3'), ('C19','10u','STO'),
                             ('C20','47u','V3'), ('C21','100u','V3')]:
        assert parts[ref].value == value, ref
        net(ref, '1 2', node+' GND')
    # SOT883B. Q1 source faces the protected cell to block its body diode.
    assert parts['Q1'].value == 'PMZB220VPE'
    net('Q1', '1 2 3', 'BGATE STO MEAS')
    net('Q2', '1 2 3', 'BAT_EN GND BGATE')
    only('STO', 'J3.2 U4.13 C16.1 U5.2 C17.1 U6.10 C19.1 Q1.2 R21.1')
    only('BAT_EN', 'U1.8 Q2.1 R22.1')
    only('BGATE', 'Q1.1 Q2.3 R21.2')
    only('MEAS', 'Q1.3 R23.1')
    assert used['BAT_EN'] == 'P1.15' and pins[7]['mode']=='enable' and pins[12]['mode']=='adc'
    for ref,val in [('R21','100k'), ('R22','100k'), ('R23','30k 0.1%'), ('R24','2k 0.1%'),
                    ('R25','10k'), ('C22','1n')]:
        assert parts[ref].value == val, ref
    net('R24', '2', 'GND')
    net('C22', '2', 'GND')
    only('BAT_DIV', 'R23.2 R24.1 R25.1 C22.1')
    only('BAT_SENSE', 'U1.13 R25.2')
    net('U7', '1 4 6 7 8 11 14', 'V3 MOTION_SCL MOTION_SDA V3 V3 MOTION_IRQ V3')
    net('U8', '1 2 3 4 5 6', 'V3 GND SENS_EN CT1 SENS SENS')
    for i, wire in enumerate(('SDA', 'SCL')):
        net(f'Q{5+i}', '1 2 3', f'SENS {wire}_SW SENS_{wire}')
    only('SENS_SDA', 'U1.38 Q5.3 R49.1')
    only('SENS_SCL', 'U1.36 Q6.3 R50.1')
    only('SDA_SW', 'Q5.2 U10.4 U11.4 U12.2 R51.1')
    only('SCL_SW', 'Q6.2 U10.1 U11.2 U12.3 R52.1')
    for i in (49, 50, 51, 52):
        net(f'R{i}', '2', 'V3' if i <= 50 else 'SENS')
        assert parts[f'R{i}'].value == ('10k 1%' if i <= 50 else '2k2 1%')
    assert parts['U10'].value == 'LIS2MDLTR' and BUS['SENS']['U10'] == 0x1e
    net('U10', '2 3 6 7 8 9 10 11 12', '- SENS GND - GND SENS SENS - -')
    only('MAGREF', 'U10.5 C33.1')
    net('C33', '2', 'GND')
    assert parts['C33'].value == '220n'
    for bypass in ('C31', 'C32', 'C34', 'C35', 'C36'):
        net(bypass, '1 2', 'SENS GND')
        assert parts[bypass].value == '100n'
    # ST LPS22HB table 2. Ground the reserved contact too. SA0 selects 0x5c.
    assert parts['U11'].value == 'LPS22HBTR' and BUS['SENS']['U11'] == 0x5c
    net('U11', '1 3 5 6 7 8 9 10', 'SENS GND GND SENS - GND GND SENS')
    assert parts['U12'].value == 'VEML3328' and BUS['SENS']['U12'] == 0x10
    net('U12', '1 2 3 4', 'GND SDA_SW SCL_SW SENS')
    net('C37', '1 2', 'SENS GND')
    net('M1', '1 2 3 4 5', 'SD_SW GND GND CLK_SW SENS')
    net('U13', '2 3 4 5', 'MIC_CLK GND CLK_SW SENS')
    net('U14', '1 2 3 4 5 6', 'SD_SW GND IR_RAW IR_OUT V3 SD_BUF')
    only('CLK_SW', 'U13.4 M1.4')
    only('SD_SW', 'U14.1 M1.1 R32.1')
    only('IR_RAW', 'U14.3 U16.3 R37.1')
    net('U15', '1 2 3 4 5 6', 'V3 GND IR_EN CT2 IR3 IR3')
    net('U16', '2 3 6 7 8', 'IR_FILT IR_RAW GND PHOTO GND')
    only('PHOTO', 'D1.K U16.7')
    only('IR_FILT', 'U16.2 C42.1 R36.2')
    only('IR3', 'U15.5 U15.6 R36.1')
    for ref,signal in [('C26','CT1'), ('C27','V3'), ('C28','SENS'),
                       ('C38','SENS'), ('C39','V3'), ('C40','CT2'),
                       ('C41','V3'), ('C42','IR_FILT'), ('R37','IR_RAW')]:
        net(ref, '1 2', signal+' GND')
    net('D1', 'K A', 'PHOTO GND')
    net('D4', '1 2 3 4', 'V3 RED_K BLUE_K GREEN_K')
    # Kingbright V.7B pin order differs from RGB order. Check the complete
    # active-low path, including the module pad and the individual resistor.
    assert parts['D4'].value == 'APHF1608LSEEQBDZGKC'
    for pin, color, resistor, module, gpio in [(2, 'RED', 42, 48, 'P0.24'),
                                               (3, 'BLUE', 44, 25, 'P1.08'),
                                               (4, 'GREEN', 43, 47, 'P1.00')]:
        only(color+'_K', f'D4.{pin} R{resistor}.2')
        only('RGB_'+color[0], f'U1.{module} R{resistor}.1')
        assert parts['U1'].pins[str(module)] == gpio
        assert parts[f'R{resistor}'].value == '2k2'
    for i in range(1,7):
        ref = f'Q{i}'
        if i >= 2:
            assert parts[ref].value == 'PMZB290UNE2'
        assert parts[ref].pins == {'1':'G', '2':'S', '3':'D'}
    for i, (ctrl, led) in enumerate([('IR_TX', 'IR'), ('FLASH', 'WHITE')]):
        net(f'Q{3+i}', '1 2 3', f'{ctrl} GND {led}_K')
        net(f'R{38+i}', '1 2', f'V3 {led}_A')
        net(f'R{40+i}', '1 2', ctrl+' GND')
        net(f'D{2+i}', 'A K', f'{led}_A {led}_K')
    assert parts['BZ1'].value == 'SMTB-0940-T-3V-R'
    assert parts['R45'].value == '1k' and used['BUZZ']=='P0.27' and pins[15]['mode']=='pwm'
    only('BUZZ', 'U1.16 R45.1')
    only('PIEZO', 'R45.2 BZ1.1')
    net('BZ1', '1 2', 'PIEZO GND')
    for r, name in [(29, 'SENS_EN'), (35, 'IR_EN'), (22, 'BAT_EN')]:
        net('R'+str(r), '1 2', name+' GND')
    return dict(nets)


def thermal_screen(parts):
    """Static TH_MON / TH_REF sensitivity. Does not model U4 charge enable."""
    # e-peas AEM13920 v2.5 Tables 10, 15 and §6.7. Estimate the HLH pin
    # thresholds on a 256-step scale. Do not use I2C register defaults.
    def reference(c):
        return 10000*exp(3380*(1/(273.15+c)-1/298.15))

    def code(ntc, top):
        return 256*ntc/(ntc+top)

    cold, hot = (code(reference(t), 22000) for t in (0, 45))
    # Analog Technologies ATH10KR55B3950K, pp. 3–5. Zero-power ohms,
    # including the tabulated spread. Require these at the harness.
    curves = {0: (32284,33726), 1: (30650,32019), 5: (25062,26050),
              10: (19733,20411), 25: (9901,10101), 35: (6452,6639),
              39: (5464,5623), 44: (4456,4604), 45: (4274,4433)}
    r19 = ohms(parts['R19'])
    spread = 2  # illustrative code error, not a guaranteed U4 tolerance
    rows = {}
    margins = []
    for t,(low,high) in curves.items():
        # Divider increases with NTC and decreases with R19. Widen R19
        # independently by ±1% total including assembly and ageing.
        a,b = code(low, r19*1.01), code(high, r19*.99)
        assert 0 < a < b < 256
        if t <= 1:
            region, margin = 'cold', a-cold
        elif t >= 44:
            region, margin = 'hot', hot-b
        else:
            region, margin = 'in_range', min(cold-b, a-hot)
        assert margin > spread, (t, margin)
        margins.append(margin)
        rows[str(t)] = dict(harness_ohm=[low,high], ideal_code=[round(a,3), round(b,3)],
                            expected_region=region, distance_codes=round(margin,3))

    # Reject a plausible same-R25 substitution. Check the alternative
    # even at its highest 10 °C resistance with ±1% R25 and beta.
    assert curves[25][0] < reference(25) < curves[25][1]
    other = 10100*exp(3380*1.01*(1/283.15-1/298.15))
    assert other < curves[10][0]
    assert code(reference(0), r19) < cold  # nominal wrong sensor reads too warm
    assert hot-code(curves[44][1], 22000*.99) < spread  # wrong R19 loses margin
    return dict(R19_ohm=r19, estimated_cold_code=round(cold,3), estimated_hot_code=round(hot,3),
                assumed_error_codes=spread, residual_codes=round(min(margins)-spread,3),
                by_temperature_C=rows, alternate_3380_high_at_10C_ohm=round(other))


def ntc_contact_screen(parts):
    """All static J3 subsets. No contact timing, leakage or PMIC response model."""
    # Separate two-terminal devices in the pack. Only the board joins
    # their returns. A missing lead opens its pair in any make/break order.
    j3 = parts['J3']
    groups = dict(both_open=[], pack_only=[], ntc_only=[], both_connected=[])
    for count in range(5):
        for pads in combinations(sorted(j3.pins), count):
            made = {j3.pins[p]: j3.nets[p] for p in pads}
            sense = (made.get('NTC_RET'), made.get('NTC')) == ('GND', 'NTC')
            pack = (made.get('POS'), made.get('NEG')) == ('STO', 'GND')
            group = ('both_open', 'pack_only', 'ntc_only', 'both_connected')[2*sense+pack]
            groups[group].append(''.join(pads) or 'none')
    # Verify open-NTC inhibition with pack power present. Also test
    # charger-only behavior with a valid-looking NTC but no complete pack.
    assert set(groups['pack_only']) == {'24', '124', '234'}
    assert set(groups['ntc_only']) == {'13', '123', '134'}
    assert groups['both_connected'] == ['1234'] and len(groups['both_open']) == 9

    # AEM13920 v2.5 Table 4 and Fig. 12. Bracket an ideal driven TH_REF
    # from ground to its absolute ceiling. An open NTC leaves just R19.
    low, high = -.30, 2.75
    r19, ntc = ohms(parts['R19']), 10000  # nominal pack NTC at 25 °C
    divider = high*ntc/(ntc+r19)
    assert 0 < divider < high and isclose((high-divider)/r19, divider/ntc)
    # Negative control. If tied inside the pack, pins 2+3 alone reference
    # the NTC to STO minus pack voltage. Try empty STO and a 4.2 V pack.
    tied = [(ref*ntc - 4.20*r19)/(ntc+r19) for ref in (0, high)]
    assert '23' in groups['both_open'] and max(tied) < low
    return dict(made_contacts=groups, R19_ohm=r19, ntc_ohm=ntc, abs_limits_V=[low, high],
                driven_TH_REF_V=[0, high], ideal_open_TH_MON_V=[0, high],
                ideal_connected_TH_MON_V=[0, round(divider, 6)],
                tied_return_fault_23_TH_MON_V=[round(v, 6) for v in tied])


def interrupted_rail(output, delays):
    """No output current from U6. Invert the integrated charge for V3."""
    total = rail.ramp_cost(output, rail.TARGET)[0]
    def remaining(drawn):
        if drawn >= total:
            return 0.
        lo, hi = 0., rail.TARGET
        for _ in range(40):
            mid = (lo+hi)/2
            if total-rail.ramp_cost(output, mid)[0] > drawn:
                lo = mid
            else:
                hi = mid
        assert isclose(total-rail.ramp_cost(output, hi)[0], drawn, abs_tol=1e-8)
        return hi

    rows = {}
    for ma in (.1, 1, 2, 5, 10):
        volts = [remaining(1000*ma*s) for s in delays]
        assert rail.TARGET > volts[0] >= volts[1] >= volts[2] >= 0
        rows[str(ma)] = [round(v,4) for v in volts]
    assert rows['1'][0] > rail.LCD_MIN > rows['1'][1] > rows['1'][2] > 1.8
    assert rows['2'][1] > 1.8 > rows['2'][2]
    assert rows['5'][2] == 0 and rows['10'][1] == 0
    spent = total-rail.ramp_cost(output, rail.LCD_MIN)[0]
    assert isclose(remaining(spent), rail.LCD_MIN)
    return dict(delay_ms=[round(s*1000,4) for s in delays], voltage_V_by_mA=rows,
                to_lcd_floor_uC=round(spent,3))


def vint_buffer(parts):
    """VINT at the typical AEM13920 cold-start threshold, see power.md."""
    caps = rail.direct_caps(parts, 'VINT')
    assert caps == {'C15': 10}
    nominal = caps['C15']
    low = nominal*.90*.85*.95
    required = 5/low
    # Approximate DC bias retention from the Murata AC 1 V plot.
    trial = low*.76
    # A separate sensitivity to reduced excitation. The manufacturer's
    # zero-bias AC curve cannot predict the combined response.
    small_signal = trial*.73
    assert .68 < required < .69 and small_signal < 5 < trial
    return dict(minimum_uF=5, min_retention=round(required, 5),
                trial_2V30_uF=round(trial, 3), excitation_stress_uF=round(small_signal, 3),
                needs_combined_measurement=True)


def solar_buffer(parts):
    """AEM13920 Table 10. Check effective extremes, including the upper limit."""
    caps = rail.direct_caps(parts, 'PVBUF')
    assert caps == {'C14': 4.7, 'C45': 2.2}
    nominal = sum(caps.values())
    # Sensitivity only. Murata's temperature test uses half the rated voltage.
    low = nominal*.90*.85
    high = nominal*1.10*1.15
    required = 3.3/low
    assert high < 10 and .62 < required < .63
    # Treat bias, ageing and excitation together as a retained fraction.
    samples = [dict(retention=f, low_uF=round(low*f, 4), hold=low*f < 3.3)
               for f in (1., .90, .75, .60)]
    assert [s['hold'] for s in samples] == [False, False, False, True]
    # Missing either reel loses the lower guard. Doubling C14 instead
    # fails the upper guard at low bias.
    assert max(caps.values())*.9*.85*.90 < 3.3 < low*.75
    assert 2*caps['C14']*1.10*1.15 > 10
    # Single ideal discontinuous boost pulse. The inductor's minimum
    # rating is a stress example, not a forecast of switching current.
    assert parts['L2'].value == '33uH'
    pulses = []
    for vin, sto in [(1.66, 3.), (1.66, 2.4), (.8, 3.)]:
        charge = .5*33*.135**2*(1/vin+1/(sto-vin))
        threshold = charge/(.10*vin)
        pulses.append(dict(source_V=vin, sto_V=sto, charge_uC=round(charge,4),
                           ripple_threshold_uF=round(threshold,4)))
    assert [p['ripple_threshold_uF'] > 3.3 for p in pulses] == [False, True, True]
    return dict(nominal_uF=nominal, required_effective_uF=[3.3, 10], trial_135mA=pulses,
                high_before_bias_uF=round(high, 4), min_retention=round(required, 5),
                sensitivity=samples, needs_bias_and_ripple_measurement=True)


def pack_start(parts, usb_charge, delays):
    """Separate sensitivities, not a converter or protector transient model."""
    storage = rail.direct_caps(parts, 'STO')
    output = rail.direct_caps(parts, 'V3')
    assert set(storage) == {'C16','C17','C19'}
    assert set(output) == set('C1 C2 C8 C9 C10 C20 C21 C23 C24 C25 C27 C39 C41'.split())
    csto, cout = sum(storage.values()), sum(output.values())
    assert isclose(csto, 57.22) and isclose(cout, 171.5)
    assert output['C20'] + output['C21'] == 147
    # A discharged bank, ideal step through a lumped path. TI TPS3840
    # §§6.5–6.6 specify POR and timing conditions at U5.2.
    slew = [4.20/(r*csto) for r in rail.PATHS]
    assert min(slew) < .100 < max(slew)
    # Disconnected pack, valid NTC, panel dark. Credit full initial STO
    # energy above the nominal trip and unrestricted continuous charging
    # at the nominal setting. Use the maximum voltage for all added charge.
    full = 4.13
    reserve = .5*csto*(full**2-3.30**2)
    sto_q, sto_e = rail.storage_reserve(storage)
    assert isclose(round(sto_q, 3), 18.355) and isclose(round(sto_e, 2), 68.03)
    assert sto_e < reserve
    stages = []
    for us, v in [(500,1.8), (2000,3.0)]:
        available = reserve+usb_charge*full*us
        needed = .5*cout*v**2
        limit = 2*available/v**2
        assert isclose(cout/limit, needed/available)
        # The two large parts alone give a misleading first-phase pass.
        pair_only = .5*(output['C20']+output['C21'])*v**2
        assert (pair_only > available) == (us==2000)
        q, energy = rail.ramp_cost(output, v)
        final = cout-147+sum(rail.converter_caps(v)[1:])
        assert .5*final*v**2 < energy < needed
        assert final*v < q < cout*v
        assert needed > available and energy > available*rail.EFFICIENCY
        earliest = (energy/rail.EFFICIENCY-reserve)/(full*usb_charge)
        biased = sto_e+usb_charge*full*us
        delayed = (energy/rail.EFFICIENCY-sto_e)/(full*usb_charge)
        assert delayed > earliest > us and biased < energy
        stages.append(dict(us=us, output_V=v, optimistic_input_uJ=round(available,2),
                           v3_nominal_uJ=round(needed,2), ideal_limit_uF=round(limit,2),
                           limit_at_80pct_uF=round(rail.EFFICIENCY*limit,2),
                           curve_output_uC=round(q,2), curve_output_uJ=round(energy,2),
                           curve_input_at_80pct_uJ=round(energy/rail.EFFICIENCY,2),
                           curve_earliest_us=round(earliest,1),
                           c16_bias_input_uJ=round(biased,2), c16_bias_earliest_us=round(delayed,1)))
    assert isclose(stages[0]['curve_output_uJ'], 248.22)
    assert isclose(stages[1]['curve_output_uJ'], 581.72)
    return dict(sto_uF=csto, v3_uF=cout, direct_v3_uF=output, path_ohm=rail.PATHS,
                attach_mV_per_us=[round(v*1000,2) for v in slew],
                to_100mV_per_us_ohm=round(4.20/(csto*.100),4),
                sto_with_c16_bias_uC=round(sto_q,4), sto_with_c16_bias_uJ=round(sto_e,2),
                charger_only=stages, interrupted_v3=interrupted_rail(output, delays),
                separate_lcd_hypothesis=rail.isolated_display(csto, full, 3.30, usb_charge),
                regulated_lcd_hypothesis=rail.regulated_display())


def supervisor_screen(parts):
    """TI TPS3840 Rev E §§6.5, 7.3.2. Bounds on the RC term alone."""
    falling = (3.3*.985, 3.3*1.015)
    rising = (falling[0]+.175, falling[1]+.225)
    assert tuple(round(x, 4) for x in (*falling, rising[1])) == (
        rail_capture.FALL_MIN, rail_capture.FALL_MAX, rail_capture.RISE_MAX)
    assert (rail.LCD_MIN, rail.LCD_MAX) == (rail_capture.LCD_MIN, rail_capture.LCD_MAX)
    # nRF52840 POWER normal voltage mode, maximum VDD threshold and +/-5% tolerance.
    # Even without hysteresis or propagation delay, the early-warning and
    # no-false-alarm requirements leave no nominal threshold in common.
    warning = (2.8*.95, 2.8*1.05)
    static_floor = rail.TARGET-rail.STATIC
    assert rail_capture.BOR_MAX < warning[0] < rail.LCD_MIN < static_floor < warning[1]
    assert rail.LCD_MIN/.95 > static_floor/1.05
    # TPS63900 EN. Compare at the low end of the asserted supply range.
    assert .2 < .4 and .8*falling[0] > 1.2
    # Sensitivity only. Assume C18 retains 60–120 nF after all effects.
    rc = (-log(.36)*350e3*60e-9, -log(.26)*650e3*120e-9)
    nominal = 618937*100e-9 + 50e-6
    assert rc[0] < nominal < rc[1]
    start = pack_start(parts, 50/ohms(parts['R18']), (rc[0], nominal, rc[1]))
    return dict(pack_start=start, highest_pof_setting_range_V=[round(x, 3) for x in warning],
                fall_V=[round(x,4) for x in falling], rise_V=[round(x,4) for x in rising],
                nominal_delay_ms=round(1000*nominal,3),
                modeled_rc_only_ms=[round(1000*x,3) for x in rc])


def sense_screen():
    """Divider sensitivity. Verify leakage, ADC errors and power loss on hardware."""
    # R23/R24 each allow 0.1% initial + 25 ppm/K over 60 K. Assume
    # 1 ohm on Q1, 2% total R25 error and 1.3 nF including parasitics.
    top_min, top_max = 30000*.9975, 30000*1.0025+1
    low_min, low_max = 2000*.9975, 2000*1.0025
    ratios = (low_min/(top_max+low_min), low_max/(top_min+low_max))
    resistance = top_max*low_max/(top_max+low_max)
    source = resistance+10200
    tap = 4.20*ratios[1]
    # Nordic nRF52840 PS 1.8 §6.23, 0.6 V reference, gain 1, no pulls.
    # 40 us acquisition allows 800 kΩ. Wait separately for gate and RC.
    assert tap < min(.60, rail.LCD_MIN) and source < 800000
    settle_us = log(2**13)*resistance*.0013
    assert settle_us < 100
    # §9 gives VDD + 0.3 V as an absolute limit. Screen the intact divider
    # with a stuck gate at VDD=0. This cannot prove safe injection or
    # conversion. An open R24 can pull AIN4 toward the full STO voltage.
    assert tap < .30
    # 1 µA off-state leakage and 1 MΩ static ADC load are sensitivity
    # examples. SAADC gain error at unity excludes thermal drift.
    return dict(tap_at_4V2_max_V=round(tap,6), source_max_ohm=round(source,2),
                divider_error_pct=[round((16*r-1)*100,4) for r in ratios],
                with_adc_gain_error_pct=[round((16*r*g-1)*100,3)
                                         for r,g in zip(ratios,(.97,1.04))],
                static_1Mohm_loss_pct=round(100*source/(1e6+source),3),
                half_lsb_12bit_us=round(settle_us,2), turnoff_tau_us=round(low_max*.0013,2),
                off_tap_at_1uA_mV=round(low_max*.001,3),
                unpowered_headroom_mV=round(1000*(.30-tap),2),
                collapse_initial_zero_clamp_uA=round(tap/9800*1e6,2),
                open_R24_steady_zero_clamp_uA=round(4.20/(top_min+9800)*1e6,2))


def sounder_screen():
    """PUI SMTB-0940-T-3V-R p. 1. Capacitive load only, measured by PUI at 100 Hz."""
    cap, hz = 12e-9*1.30, 4000
    step = rail.LCD_MAX/990
    tau = cap*1010
    # Allow five RC time constants per half period for a 50% square wave.
    # Resonant current, GPIO droop, transients, SPL and DC bias need bench tests.
    assert 5*tau < .5/hz
    return dict(step_mA=round(step*1000,3), charge_mA_at_4kHz=round(cap*rail.LCD_MAX*hz*1000,3),
                tau_us=round(tau*1e6,3))


def metrics(parts):
    # Supply bounds are hypotheses for bench review. Use worst component tolerance on the eFuse divider.
    for ref, val in [('R12','6k81 0.1%'), ('R13','680R 0.1%'), ('R15','2k21 0.1%'),
                     ('R16','6k49'), ('R18','1k5'),
                     ('C11','4u7 X5R 16V'), ('C43','2u2 X7R 10V'), ('R17','4R3'), ('C13','T520A476M010ATE045'),
                     ('R19','22k6'), ('C12','3n9'), ('C26','2n2'), ('C40','2n2')]:
        assert parts[ref].value == val, ref
    slew = 2000/3900  # TPS25947 equation 4. V/ms for C12 in pF.
    caps = 2.2 + .22 + 47  # If both switches tracked the ramp. Excludes C11 and PMIC load.
    # SLVA689A. Each side separately, ignoring the FET and distributed capacitances.
    # Standard-mode 1 us rise at +1% R. Sum both sides low at -1% R.
    bus_pf = [round(1e6/(.8473*r*1.01),2) for r in rail.BUS_OHMS]
    bus_ma = rail.bus_current_ma()
    lcd_ua = sum(rail.display_bias(parts))
    currents = [1000*rail.LCD_MAX/(.99*int(parts[r].value[:-1])) for r in ('R38', 'R39')]
    assert currents[0] <= rail.IR_TX_MA and currents[1] <= rail.WHITE_MA
    watts_mw = [ma*rail.LCD_MAX for ma in currents]
    assert max(watts_mw) < 100  # R38/R39 minimum design rating, before derating
    rail.check()
    bank = rail.sensor_bank_uf(parts)
    rail.check_loads(parts)
    limits = rail.envelope(rail.D2_SLOW_MA/1000, 22, 50)
    assert limits[0] < rail.LCD_MIN and limits[1] > rail.LCD_MAX  # negative control
    bounds = {ma:[round(v,4) for v in rail.envelope(ma/1000,rail.TARGET_UF,50)]
              for ma in rail.STEPS_MA[2:]}
    assert all(rail.LCD_MIN < lo < hi < rail.LCD_MAX for lo,hi in bounds.values())
    return dict(sto_trace_test_mA=rail.STO_TEST_MA,
                converter_stress_mA=round(rail.converter_input_ma(max(rail.STEPS_MA)), 3),
                sounder=sounder_screen(), cell_sense=sense_screen(), supervisor=supervisor_screen(parts),
                u4_faults=strap_faults(parts['U4']), solar_buffer=solar_buffer(parts),
                vint_buffer=vint_buffer(parts),
                ntc_divider=thermal_screen(parts), ntc_contacts=ntc_contact_screen(parts),
                output_target_uF=rail.TARGET_UF, output_target_50us_by_mA_V=bounds,
                display_shutdown_screen=rail.display_shutdown(),
                all_on_mA=rail.D2_ON_MA, gpio_subtotal_mA=round(rail.gpio_ma(rail.RGB_OHMS), 3),
                all_bus_pulls_mA=round(rail.all_buses_ma(), 4), ir_design_uF=rail.IR_UF,
                sens_cap_nominal_uF=round(bank,3), sens_design_uF=rail.SENSOR_UF,
                modeled_fast_step_mA=rail.D2_PEAK_MA, oversized_fast_step_mA=rail.STRESS_FAST_MA,
                **usb_limits(parts),
                usb_slew_V_per_ms=round(slew, 4), usb_5V_rise_ms=round(5/slew, 3),
                usb_tracking_ramp_mA=round(slew*caps, 2), lcd_bias_uA=round(lcd_ua, 2),
                sens_pullups_low_mA=round(bus_ma, 4), sens_mcu_switched_limits_pF=bus_pf,
                ir_white_resistor_short_mW=[round(i,3) for i in watts_mw],
                ir_white_short_ceiling_mA=[round(i, 3) for i in currents],
                modeled_slow_step_mA=rail.D2_SLOW_MA, modeled_50us_22uF_V=[round(x, 4) for x in limits])


def reservations(parts):
    scene = json.loads((OUT.parent / 'scene.json').read_text())
    assert scene['id'] == 'D2'
    vertices = {p['name']: p['vertices'] for p in scene['parts']}

    def bounds(name):
        return [(min(axis), max(axis)) for axis in zip(*vertices[name])]

    loc = {}
    for ref, p in parts.items():
        if p.cad:
            x, y, z = bounds(p.cad)
            loc[ref] = dict(side='front' if z[0] >= 0 else 'rear',
                            center_mm=[round(sum(axis)/2, 4) for axis in [x, y]],
                            span_mm=[round(max(a)-min(a), 4) for a in [x, y, z]])
    assert loc['M1']['span_mm'] == [3.5, 2.65, 1.1]
    assert loc['U1'] == dict(side='rear', center_mm=[-9.95,-6.95], span_mm=[10.7,15.7,2.35])
    assert loc['Y1'] == dict(side='rear', center_mm=[-12.27,2.01], span_mm=[1.7,1.1,.6])
    assert loc['J2']['center_mm'] == [-19.85,-.50]
    assert loc['C13'] == dict(side='rear', center_mm=[-15.125,3.015], span_mm=[1.8,3.4,1.9])
    assert loc['C21'] == dict(side='rear', center_mm=[-3.35,10.25], span_mm=[3.5,1.9,2])
    assert loc['C37'] == dict(side='rear', center_mm=[11.96,9.64], span_mm=[3.4,1.8,1.9])
    # Rear-facing dot above U7 pin 1, in the through-glass frame.
    dot = bounds('U7 orientation dot')
    centre = loc['U7']['center_mm']
    for axis, offset in enumerate((1.225, 1.00)):
        assert abs(sum(dot[axis])/2-centre[axis]-offset) < .002
    assert isclose(dot[2][1], bounds('Accelerometer')[2][0])
    mic = bounds('Microphone')
    bore = bounds('Mic inlet')
    assert isclose(sum(mic[0])/2 - sum(bore[0])/2, .71, abs_tol=.002)
    assert isclose(sum(mic[1]), sum(bore[1]), abs_tol=.002)
    gasket = bounds('Mic gasket')
    for name, axis, direction in [('LCD module', 0, -1), ('SolarBIT', 0, 1), ('Folded tail', 1, -1)]:
        gap = (gasket[axis][0]-bounds(name)[axis][1] if direction < 0 else bounds(name)[axis][0]-gasket[axis][1])
        assert gap >= (.349 if axis == 0 else 1.364), name
    pad = 'SWD and GPIO'
    (xmin, xmax), (ymin, ymax), _ = bounds(pad)
    assert isclose(xmax-xmin, 6*1.27+.95) and isclose(ymax-ymin, 1.27+.95)
    for i in range(14):
        x, y = xmin+.475+(i%7)*1.27, ymin+.475+(i//7)*1.27
        assert any(abs(a-x) < .476 and abs(b-y) < .476 for a, b, _ in vertices[pad])
        loc[f'TP{i+1}'] = dict(side='rear', center_mm=[round(x, 4), round(y, 4)], span_mm=[.95,.95,.03])
    return loc


def raytac_swap_tests(pins, parts):
    """Simulate a shared pin-name error with all net assignments intact."""
    rejected = 0
    for i, j in combinations(range(len(pins)), 2):
        a, b = pins[i], pins[j]
        if a['pin'] == b['pin']:  # Both are GND.
            continue
        rows = pins.copy()
        rows[i], rows[j] = dict(a, pin=b['pin']), dict(b, pin=a['pin'])
        module = deepcopy(parts['U1'])
        module.pins = {row['pad']: row['pin'] for row in rows}
        try:
            audit(rows, parts | {'U1': module})
        except AssertionError:
            rejected += 1
            continue
        raise AssertionError(f'missed Raytac swap U1.{i+1} and U1.{j+1}')
    return rejected


def negative_tests(pins, parts):
    faults = [('C7','1','V3'), ('C8','2','-'), ('C9','1','-'), ('L1','1','NFC2'),
              ('Y1','1','XL2'), ('Y1','2','XL1'), ('C3','1','XL2'), ('C4','1','GND'),
              ('C3','2','V3'), ('C4','2','V3'),
              ('C7','2','LCD_SCLK'), ('C7','2','LCD_DISP'), ('C10','1','GND'), ('C10','2','V3'),
              ('R8','1','GND'), ('R9','1','GND'), ('R8','1','RESET'), ('R9','1','LCD_DISP'),
              ('R13','2','GND'), ('R15','2','V3'), ('R16','2','V3'), ('U3','3','VSAFE'),
              ('U3','4','GND'), ('U3','10','GND'),
              ('C45','1','PV'), ('C16','1','V3'), ('R18','2','STO'), ('U4','38','GND'), ('U7','7','GND'),
              ('U10','5','SENS'), ('U10','6','-'), ('U10','8','V3'), ('U10','10','V3'),
              ('C31','1','V3'), ('C32','2','-'), ('C33','1','SENS'), ('C33','2','SENS'),
              ('U11','1','V3'), ('U11','3','-'), ('U11','5','SENS'), ('U11','6','GND'),
              ('U11','7','V3'), ('U11','8','-'), ('U11','9','-'), ('U11','10','V3'),
              ('C34','1','V3'), ('C34','2','-'), ('C35','1','V3'), ('C35','2','-'),
              ('Q5','1','V3'), ('Q6','1','V3'), ('Q5','3','SDA_SW'), ('Q6','2','SENS_SCL'), ('R51','2','V3'),
              ('R52','2','V3'), ('U17','1','VSAFE'), ('U17','2','ILIM'), ('U17','4','GND'), ('U17','EP','-'),
              ('R14','2','VSAFE'), ('R17','1','VSAFE'), ('C44','1','VLIM'),
              ('C43','1','VIN5'), ('R53','2','V3'), ('R54','2','V3'),
              ('U13','5','V3'), ('U14','5','SENS'),
              ('J3','1','NTC'), ('J3','2','GND'), ('J3','3','STO'), ('J3','4','STO'),
              ('J2','A5','CC2'), ('J2','SH3','VBUS'),
              ('TVS1','2','VBUS'), ('TVS3','1','CC1'), ('Q3','2','V3'),
              ('D4','3','GREEN_K'), ('R42','1','RGB_B'), ('R43','2','BLUE_K'), ('R44','1','RGB_G'),
              ('U5','1','STO'), ('U5','4','GND'), ('C17','1','V3'), ('C18','2','STO'),
              ('R21','1','DELAY'),
              ('U6','EP','-'), ('U6','2','STO'), ('L3','1','LX2'), ('R20','2','V3'),
              ('C19','1','V3'), ('C20','2','-'), ('C21','2','STO'),
              ('R21','1','RUN'), ('R21','1','SET3'), ('R21','1','LX1'), ('R21','1','LX2'),
              ('R36','2','IR_RAW'), ('C40','1','CT1'), ('C42','1','V3'),
              ('U12','4','V3'), ('C36','1','V3'), ('Q4','3','IR_K'), ('D1','K','GND'), ('D2','K','IR_A'), ('D3','A','WHITE_K'),
              ('PV1','NEG','V3'), ('M1','3','SENS'), ('C37','1','V3'),
              ('SW1','1p','GND'), ('SW2','2p','KEY1_SW'), ('R46','1','KEY1_SW'),
              ('R45','1','V3'), ('R45','2','BUZZ'), ('BZ1','1','BUZZ'), ('BZ1','2','V3'),
              ('Q1','1','GND'), ('Q1','2','MEAS'), ('Q1','3','STO'),
              ('Q2','1','V3'), ('Q2','2','BGATE'), ('Q2','3','BAT_EN'),
              ('R21','1','V3'), ('R21','2','MEAS'), ('R22','2','V3'),
              ('R23','1','STO'), ('R24','2','V3'), ('R25','2','BAT_DIV'),
              ('C22','1','BAT_SENSE'), ('C22','2','V3'),
              ('U1','32','VBUS'), ('R41','2','V3'), ('R23','2','STO')]
    # Each high lead grounded or low lead open must block a release.
    for leads, _, expected in STRAPS.values():
        faults.extend(('U4', str(pin), 'GND' if bit == 'H' else '-')
                      for pin,bit in zip(leads, expected, strict=True))
    for ref, pad, bad in faults:
        broken = deepcopy(parts)
        broken[ref].nets[pad] = bad
        try:
            audit(pins, broken)
        except AssertionError:
            continue
        raise AssertionError(f'missed fault {ref}.{pad}')
    # Reassign both labels and nets as if matching like-numbered contacts,
    # and check swaps of adjacent identical supply/ground nets separately.
    for a,b in [(None,None), ('1','2'), ('3','4'), ('4','5')]:
        broken = deepcopy(parts)
        for row in [broken['J1'].pins, broken['J1'].nets]:
            if a is None:
                row.update(zip(map(str,range(1,11)), [row[str(i)] for i in range(10,0,-1)]))
            else:
                row[a], row[b] = row[b], row[a]
        try:
            audit(pins, broken)
        except AssertionError:
            continue
        raise AssertionError(('unnoticed display contact reversal or swap', a, b))
    # A netlist-only check cannot catch a reversed pair of ground labels.
    broken = deepcopy(parts)
    row = broken['J3'].pins
    row['1'], row['4'] = row['4'], row['1']
    try:
        audit(pins, broken)
    except AssertionError:
        return len(faults)+4+1
    raise AssertionError('J3 thermistor return and pack negative interchanged')


def usb_tables(model):
    """Render the numeric checks from the same report shipped with the board."""
    def span(pair, places):
        return '–'.join(f'{v:.{places}f}' for v in pair)

    yield ['U3 threshold', 'Rising (V)', 'Falling (V)', 'Rising with ±0.50% (V)'], [
        [name, *(span(model[f'{key}_{case}_V'], 4) for case in ('static', 'release', 'stress'))]
        for name, key in [('Undervoltage', 'uvlo'), ('Overvoltage', 'ovlo')]]

    history = model['ovlo_history']
    yield ['Settled peak at J2', *(f'{v:.2f} V' for v in history['return_V'])], [
        [f'{peak:.2f} V', *map(str, counts)]
        for peak, counts in zip(history['peak_V'], history['still_off'], strict=True)]

    restart = model['usb_fault_restart']['routed_high_limit']
    yield ['At the higher U17 current', 'Low UV corner', 'High UV corner'], [
        [name, *(f'{case[key]:.{places}f} {unit}' for case in restart)]
        for name, key, places, unit in (
            ('Source resistance at DC crossing', 'critical_source_ohm', 4, 'Ω'),
            ('Time to UV threshold', 'until_uv_us', 1, 'µs'),
            ('Time from short to empty VSAFE in the model', 'until_empty_us', 1, 'µs'),
            ('J2 recovery to highest rising UV threshold after isolation', 'source_recovery_us', 1, 'µs'))]

    yield ['Immediate VIN5 demand', 'U17 time in limit', 'Excess during clamp', 'Excess with tail'], [
        [f'{load} mA', f"{case['clamp_us']/1000:.3f} ms",
         f"{case['clamp_excess_uC']:.2f} µC", f"{case['excess_uC']:.2f} µC"]
        for load, case in zip((0, model['usb_total_test_mA']), model['u17_inrush'], strict=True)]

    trial = model['unpopulated_adp7105']
    yield ['Trial UV rise', 'Trial OV rise', 'Trial OV release'], [
        [span(trial[key], 3)+' V' for key in ('uv_rise_V', 'ov_rise_V', 'ov_release_V')]]

    filt = model['unpopulated_usb_filter']
    cases = [path['cases'][-1] for path in filt['paths']]
    assert all((x['J2_V'], x['duration_us']) == (8.6, 3) for x in cases)
    a, b = (case['u17_input'] for case in cases)
    assert [x['c11_uF'] for x in a] == [x['c11_uF'] for x in b]
    assert [x['latched_off_V'] for x in a] == [x['latched_off_V'] for x in b]
    yield [f"At 8.6 V for 3 µs, {filt['series_ohm'][0]:.3f} Ω series",
           *(f"{x['c11_uF']:.2f} µF C11" for x in a)], [
        ['U17 on, 4.30 Ω lower corner', *(f"{x['enabled_V']:.3f} V" for x in a)],
        ['U17 on, 2.70 Ω lower corner', *(f"{x['enabled_V']:.3f} V" for x in b)],
        ['U17 latched off, either path', *(f"{x['latched_off_V']:.3f} V" for x in a)]]


def check_usb_tables(model):
    # Keep emphasis and numeric column alignment independent of the values.
    blocks = (HERE.parent / 'power.md').read_text().replace('**', '').split('\n\n')
    for header, rows in usb_tables(model):
        tables = [block.splitlines() for block in blocks if block.startswith('| '+header[0]+' |')]
        expected = ['| '+' | '.join(row)+' |' for row in [header, *rows]]
        if len(tables) != 1 or tables[0][:1]+tables[0][2:] != expected:
            raise ValueError('Missing, duplicate or stale USB table in power.md. Expected rows\n'
                             +'\n'.join(expected))
    print('USB thresholds, source histories, fault timing, inrush and both trial tables match checks.json.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kicad', action='store_true', help='Run ERC, compare exported nets and render the PDF')
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError('Use Python with assertions enabled')
    OUT.mkdir(exist_ok=True, parents=True)
    pins, parts = design()
    nets = audit(pins, parts)
    locations = reservations(parts)
    summary = dict(references=len(parts), nets=len(nets), terminals=sum(map(len, nets.values())),
                   cad_links=len(locations), rejected_faults=negative_tests(pins, parts),
                   rejected_raytac_swaps=raytac_swap_tests(pins, parts),
                   kicad=args.kicad, modeled=metrics(parts))
    data = dict(parts={k: asdict(p) for k,p in parts.items()}, nets=nets, pads=pins, i2c=BUS,
                peripherals=RESOURCES, cad_reservations=locations)
    check_usb_tables(summary['modeled'])
    schematic.draw(parts)
    if args.kicad:
        from distribution import check_terminals
        check_terminals(parts, summary['modeled'])
        usb_capture.self_test()
        usb_inrush.self_test()
        lcd_capture.self_test()
        rail_capture.self_test()
        schematic.verify(parts)
    for name, obj in [('design', data), ('checks', summary)]:
        (OUT / (name+'.json')).write_text(json.dumps(obj, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
