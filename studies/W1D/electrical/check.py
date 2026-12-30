"""Verify the D2 pin plan and generate the schematic and electrical review files."""
import argparse
from collections import defaultdict
from copy import deepcopy
from dataclasses import asdict
import json
from math import isclose
import sys

from design import HERE, OUT, design
import schematic

sys.path.insert(0, str(HERE.parent))
import rail

BUS = {'MOTION': {'U7': 0x19}, 'SENS': {'U10': 0x1e, 'U11': 0x5c, 'U12': 0x10}}
RESOURCES = {'display': 'SPIM2', 'motion': 'TWIM0', 'sensors': 'TWIM1', 'mic': 'PDM',
             'ir_tx': 'PWM0', 'flashlight': 'PWM1', 'rgb': 'PWM2', 'sounder': 'PWM3'}


def audit(pins, parts):
    assert [int(p['pad']) for p in pins] == list(range(1, 62))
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
    for i in range(1,5):
        assert parts[f'SW{i}'].value == 'EVQP7J01P'
    net('SW1', '1 1p 2 2p', 'RESET RESET GND GND')
    net('R1', '1 2', 'RESET V3')
    for i in (1, 2, 3):
        net(f'SW{i+1}', '1 1p 2 2p', f'KEY{i}_SW KEY{i}_SW GND GND')
        net(f'R{45+i}', '1 2', f'KEY{i} KEY{i}_SW')
        net(f'R{i+1}', '1 2', f'KEY{i} V3')
    net('J1', '1 2 3 4 5 6 7 8 9 10', 'LCD_SCLK LCD_SI LCD_SCS LCD_VCOM DISP V3 V3 V3 GND GND')
    net('U2', '2 3 4 5', 'LCD_DISP GND DISP V3')
    only('DISP', 'C7.1 U2.4 J1.5')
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
    for v in ['VTREF', 'VMON']:
        assert len(nets[v]) == 2 and not any(t.startswith('U') for t in nets[v])

    net('J2', 'A5 B5 A9 B9 A12 B12 SH', 'CC1 CC2 VBUS VBUS GND GND GND')
    for i in (1, 2):
        net(f'R{9+i}', '1 2', f'CC{i} GND')
        assert parts[f'R{9+i}'].value == '5k1'
    only('VBUS', 'J2.A9 J2.B9 C11.1 TVS1.K U3.5 R12.1 R14.1')
    only('VSAFE', 'U3.6 C43.1 R17.1')
    only('DVDT', 'U3.7 C12.1')
    only('VIN5', 'R17.2 C13.1 U4.15')
    for i, rail_name in [(11, 'VBUS'), (12, 'DVDT'), (43, 'VSAFE'), (13, 'VIN5')]:
        net(f'C{i}', '1 2', rail_name+' GND')
    net('U3', '1 2 5 6 7 8 9', 'UV OV VBUS VSAFE DVDT GND ILIM')
    net('J3', 'POS NEG NTC', 'STO GND NTC')
    only('NTC', 'J3.NTC U4.38 R19.2')
    only('IMAX', 'U4.16 R18.1')
    only('VINT', 'U4.28 C15.1')
    net('PV1', 'POS NEG', 'PV GND')
    only('PV', 'PV1.POS U4.2')
    only('PVBUF', 'U4.3 L2.1 C14.1')
    only('PVSW', 'U4.4 L2.2')
    net('U4', '5 6 7 8 9 10 11 12 13 14 17 18 19 20 21 36 40 EP',
        '- GND GND GND GND GND GND - STO - GND - GND GND - GND TH_REF GND')
    net('U4', '24 23 22 25 31 30 29 27 26', '- GND - - - GND - GND -')
    net('U5', '1 2 3 4 5', 'RUN STO GND - DELAY')
    net('U6', '1 2 3 4 5 6 7 8 9 10 EP', 'RUN GND GND GND SET3 V3 LX2 GND LX1 STO GND')
    net('L3', '1 2', 'LX1 LX2')
    net('Q1', 'G S D', 'BGATE STO MEAS')
    net('Q2', 'G S D', 'BAT_EN GND BGATE')
    only('HALF', 'R23.2 R24.1 R25.1 C22.1')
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
    net('U10', '3 9 10', 'SENS SENS SENS')
    net('U11', '1 5 6 10', 'SENS GND SENS SENS')
    assert parts['U12'].value == 'VEML3328' and BUS['SENS']['U12'] == 0x10
    net('U12', '1 2 3 4', 'GND SDA_SW SCL_SW SENS')
    net('C36', '1 2', 'SENS GND')
    assert parts['C36'].value == '100n'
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
        assert parts[f'R{resistor}'].value == '1k'
    for ref in ('Q3','Q4','Q5','Q6'):
        assert parts[ref].value == 'PMZB290UNE2'
        assert parts[ref].pins == {'1':'G', '2':'S', '3':'D'}
    for i, (ctrl, led) in enumerate([('IR_TX', 'IR'), ('FLASH', 'WHITE')]):
        net(f'Q{3+i}', '1 2 3', f'{ctrl} GND {led}_K')
        net(f'R{38+i}', '1 2', f'V3 {led}_A')
        net(f'R{40+i}', '1 2', ctrl+' GND')
        net(f'D{2+i}', 'A K', f'{led}_A {led}_K')
    for r, name in [(29, 'SENS_EN'), (35, 'IR_EN'), (22, 'BAT_EN')]:
        net('R'+str(r), '1 2', name+' GND')
    return dict(nets)


def metrics(parts):
    # Supply bounds are hypotheses for bench review. Use worst component tolerance on the eFuse divider.
    for ref, val in [('R14','33k2 0.1%'), ('R15','10k 0.1%'), ('R16','6k65'), ('R18','820R'),
                     ('C11','4u7 X7R 16V'), ('C43','4u7 X7R 16V'), ('R17','2R2'), ('C13','47u'),
                     ('R19','22k'), ('R20','13k3'), ('C12','3n9'), ('C26','2n2'), ('C40','2n2')]:
        assert parts[ref].value == val, ref
    slew = 2000/3900  # TPS25947 equations 13 and 14. V/ms for C12 in pF.
    caps = 4.7 + 47  # C43 + C13, nominal. Excludes C11 upstream and any PMIC load.
    # SLVA689A. Each side separately, ignoring the FET and distributed capacitances.
    # Standard-mode 1 us rise at +1% R. Sum both sides low at -1% R.
    bus_pf = [round(1e6/(.8473*r*1.01),2) for r in rail.BUS_OHMS]
    bus_ma = rail.bus_current_ma()
    lcd_ua = sum(rail.display_bias(parts))
    low, high = [v * (1+33200*(1+e)/(10000*(1-e))) + sign*1e-7*33200*(1+e)
                 for sign, v, e in [(-1, 1.183, -.001), (1, 1.223, .001)]]
    assert 5.0 < low < high < 5.5
    currents = [1000*rail.LCD_MAX/(.99*int(parts[r].value[:-1])) for r in ('R38', 'R39')]
    assert currents[0] <= rail.IR_TX_MA and currents[1] <= rail.WHITE_MA
    watts_mw = [ma*rail.LCD_MAX for ma in currents]
    assert max(watts_mw) < 100  # R38/R39 minimum design rating, before derating
    rail.check()
    bank = rail.sensor_bank_uf(parts)
    assert bank*1.20 <= rail.SENSOR_UF
    assert rail.BUS_OHMS == (10000,2200)
    for ref in ('C20','C21'):
        assert parts[ref].value == '47u' and parts[ref].nets == {'1':'V3','2':'GND'}
    limits = rail.envelope(rail.D2_SLOW_MA/1000, 22, 50)
    assert rail.LCD_MIN <= limits[0] < limits[1] <= rail.LCD_MAX
    bounds = {ma:[round(v,4) for v in rail.envelope(ma/1000,rail.TARGET_UF,50)]
              for ma in (rail.D2_PEAK_MA, 100, rail.STRESS_FAST_MA, 127)}
    assert all(rail.LCD_MIN < lo < hi < rail.LCD_MAX for lo,hi in bounds.values())
    return dict(output_target_uF=rail.TARGET_UF, output_target_50us_by_mA_V=bounds,
                sens_cap_nominal_uF=round(bank,3), sens_design_uF=rail.SENSOR_UF,
                modeled_fast_step_mA=rail.D2_PEAK_MA, oversized_fast_step_mA=rail.STRESS_FAST_MA,
                ovlo_static_V=[round(low, 4), round(high, 4)], usb_nominal_mA=round(50000/820, 2),
                usb_slew_V_per_ms=round(slew, 4), usb_5V_rise_ms=round(5/slew, 3),
                usb_capacitive_ramp_mA=round(slew*caps, 2), lcd_bias_uA=round(lcd_ua, 2),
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


def negative_tests(pins, parts):
    faults = [('C7','1','V3'), ('C8','2','-'), ('C9','1','-'), ('L1','1','NFC2'),
              ('U4','23','-'), ('U4','38','GND'), ('U7','7','GND'),
              ('Q5','1','V3'), ('Q6','1','V3'), ('Q5','3','SDA_SW'), ('Q6','2','SENS_SCL'), ('R51','2','V3'),
              ('R52','2','V3'), ('C43','1','VIN5'), ('R53','2','V3'), ('R54','2','V3'),
              ('U13','5','V3'), ('U14','5','SENS'), ('J2','A5','CC2'), ('Q3','2','V3'),
              ('D4','3','GREEN_K'), ('R42','1','RGB_B'), ('R43','2','BLUE_K'), ('R44','1','RGB_G'),
              ('R36','2','IR_RAW'), ('C40','1','CT1'), ('C42','1','V3'),
              ('U12','4','V3'), ('C36','1','V3'), ('Q4','3','IR_K'), ('D1','K','GND'), ('D2','K','IR_A'), ('D3','A','WHITE_K'),
              ('PV1','NEG','V3'), ('M1','3','SENS'), ('C37','1','V3'),
              ('SW1','1p','GND'), ('SW2','2p','KEY1_SW'), ('R46','1','KEY1_SW'),
              ('U1','32','VBUS'), ('R41','2','V3'), ('R23','2','STO')]
    for ref, pad, bad in faults:
        broken = deepcopy(parts)
        broken[ref].nets[pad] = bad
        try:
            audit(pins, broken)
        except AssertionError:
            continue
        raise AssertionError(f'missed fault {ref}.{pad}')
    return len(faults)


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
                   kicad=args.kicad, modeled=metrics(parts))
    data = dict(parts={k: asdict(p) for k,p in parts.items()}, nets=nets, pads=pins, i2c=BUS,
                peripherals=RESOURCES, cad_reservations=locations)
    schematic.draw(parts)
    if args.kicad:
        schematic.verify(parts)
    for name, obj in [('design', data), ('checks', summary)]:
        (OUT / (name+'.json')).write_text(json.dumps(obj, indent=2)+'\n')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
