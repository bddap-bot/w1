"""W1D logical circuit. Named terminals may also denote diode polarity."""
import csv
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[2] / 'dist/W1D/electrical'


@dataclass
class Part:
    value: str
    pins: dict
    nets: dict
    cad: str = ''


def design():
    with (HERE / 'pins.csv').open() as f:
        pins = list(csv.DictReader(f))
    parts = {'U1': Part('MDBT50Q-1MV2', {p['pad']: p['pin'] for p in pins},
                        {p['pad']: p['net'] for p in pins}, 'Raytac module')}

    def add(ref, value, labels, nets, cad='', *, numbered=True):
        labels = labels.split()
        pads = [str(i+1) if label != 'EP' else label for i, label in enumerate(labels)] if numbered else labels
        assert ref not in parts and len(set(pads)) == len(labels), ref
        parts[ref] = Part(value, dict(zip(pads, labels)), dict(zip(pads, nets.split(), strict=True)), cad)

    def pair(ref, value, a, b='GND', cad=''):
        add(ref, value, '1 2', a+' '+b, cad)

    def logical(ref, value, names, nets, cad=''):
        add(ref, value, names, nets, cad, numbered=False)

    pair('C1', '10u', 'V3')
    pair('C2', '100n', 'V3')
    pair('Y1', '32768Hz 9pF', 'XL1', 'XL2', 'Watch crystal')
    pair('C3', '13p trial', 'XL1')
    pair('C4', '13p trial', 'XL2')
    pair('L1', 'AANI-CH-0029', 'NFC1', 'NFC2', 'NFC chip')
    pair('C5', 'C0G tune', 'NFC1')
    pair('C6', 'C0G tune', 'NFC2')
    for i, net in enumerate(['RESET', 'KEY1', 'KEY2', 'KEY3']):
        cad = 'Reset body' if not i else f'Key {i} body'
        contact = net+'_SW' if i else net
        logical(f'SW{i+1}', 'EVQP7J01P', '1 1p 2 2p', f'{contact} {contact} GND GND', cad)
        if i:
            pair(f'R{45+i}', '1k', net, contact)
        pair(f'R{i+1}', '100k' if i else '10k', net, 'V3')

    # Use Hirose contact numbers. The folded Sharp tail mates 1 to 10.
    add('J1', 'FH34SRJ-10S-0.5SH', 'VSSA VSS EXTMODE VDD VDDA DISP EXTCOMIN SCS SI SCLK',
        'GND GND V3 V3 V3 DISP LCD_VCOM LCD_SCS LCD_SI LCD_SCLK', 'LCD connector')
    add('U2', 'SN74LVC1G17 DCK', 'NC A GND Y VCC', '- LCD_DISP GND DISP V3')
    pair('R53', '100k', 'LCD_SCLK')
    pair('R54', '100k', 'LCD_SI')
    pair('R5', '100k', 'LCD_SCS')
    pair('R6', '100k', 'LCD_DISP')
    pair('R7', '100k', 'LCD_VCOM')
    pair('C7', '560p', 'DISP')
    pair('C8', '1u VDDA', 'V3')
    pair('C9', '1u VDD', 'V3')
    pair('C10', '100n', 'V3')
    for i, net in enumerate('SWDCLK SWDIO GND RESET VTREF GND AUX1 AUX2 AUX3 AUX4 AUX5 AUX6 GND VMON'.split(), 1):
        add('TP'+str(i), net, 'PAD', net)
    pair('R8', '1k', 'V3', 'VTREF')
    pair('R9', '1k', 'V3', 'VMON')

    logical('J2', 'USB4135-GF-A', 'A5 A9 A12 B5 B9 B12 SH1 SH2 SH3 SH4',
            'CC1 VBUS GND CC2 VBUS GND GND GND GND GND', 'USB-C shell')
    pair('R10', '5k1', 'CC1')
    pair('R11', '5k1', 'CC2')
    pair('C11', '4u7 X5R 16V', 'VBUS')
    for i, net in enumerate(('VBUS', 'CC1', 'CC2'), 1):
        add('TVS'+str(i), 'ESD441DPLR', 'IO GND', net+' GND')
    add('U3', 'TPS259474LRPWR', 'EN OVLO PG PGTH IN OUT DVDT GND ILM ITIMER',
        'UV OV - - VBUS VSAFE DVDT GND ILIM -', 'USB protection')
    pair('R12', '6k81 0.1%', 'VBUS', 'UV')
    pair('R13', '680R 0.1%', 'UV', 'OV')
    pair('R15', '2k21 0.1%', 'OV')
    pair('R16', '6k49', 'ILIM')
    pair('C12', '3n9', 'DVDT')
    pair('C43', '2u2 X7R 10V', 'VSAFE')
    add('U17', 'TPS2553DRVR-1', 'OUT ILIM FAULT EN GND IN EP',
        'VLIM ISET - VSAFE GND VSAFE GND', 'Charge switch')
    pair('C44', '220n', 'VSAFE')
    pair('R14', '133k', 'ISET')
    pair('R17', '4R3', 'VLIM', 'VIN5')
    pair('C13', 'T520A476M010ATE045', 'VIN5', cad='USB reservoir')

    logical('PV1', 'KXOB25-05X3F', 'POS NEG', 'PV GND', 'SolarBIT')
    add('U4', '10AEM13920J0001',
        'ZMPP SRC1 BUFSRC1 SWBOOST1 SWBOOST2 BUFSRC2 SRC2 SHIP_MODE LOAD0 LOAD1 '
        'LOAD2 SWBUCK STO LOAD 5V_IN 5V_IMAX VDDIO IRQ SCL SDA '
        'ST_STO STO0 STO1 STO2 SRC1_MODE S1CFG0 S1CFG1 VINT S1CFG2 S1CFG3 '
        'S1CFG4 SRC2_MODE S2CFG0 S2CFG1 S2CFG2 GND S2CFG3 TH_MON S2CFG4 TH_REF EP',
        '- PV PVBUF PVSW - GND GND GND GND GND '
        'GND - STO - VIN5 IMAX GND - GND GND '
        '- - GND - - - GND VINT - GND '
        '- - - - - GND - NTC - TH_REF GND', 'Harvester')
    pair('R18', '1k5', 'IMAX')
    pair('R19', '22k6', 'TH_REF', 'NTC')
    pair('L2', '33uH', 'PVBUF', 'PVSW', 'Solar coil')
    pair('C14', '4u7', 'PVBUF')
    pair('C45', '2u2 X7R 10V', 'PVBUF')
    pair('C15', '10u', 'VINT')
    pair('C16', '47u', 'STO')
    add('J3', 'BM04B-SURS-TF(LF)(SN)', 'NTC_RET POS NTC NEG', 'GND STO NTC GND', 'Pack plug')
    add('U5', 'TPS3840PL33DBVR', 'RESET_N VDD GND MR_N CT', 'RUN STO GND - DELAY', 'Supervisor')
    pair('C17', '220n', 'STO', cad='Supervisor bypass')
    pair('C18', '100n', 'DELAY', cad='Supervisor delay')
    add('U6', 'TPS63900DSKR', 'EN SEL CFG1 CFG2 CFG3 VOUT LX2 GND LX1 VIN EP',
        'RUN GND GND GND SET3 V3 LX2 GND LX1 STO GND', 'Buck boost')
    pair('R20', '13k3', 'SET3')
    pair('L3', '2u2H', 'LX1', 'LX2', 'Power coil')
    pair('C19', '10u', 'STO')
    pair('C20', '47u', 'V3')
    pair('C21', '100u', 'V3', cad='V3 reservoir')

    add('Q1', 'PMZB220VPE', 'G S D', 'BGATE STO MEAS')
    add('Q2', 'PMZB290UNE2', 'G S D', 'BAT_EN GND BGATE')
    pair('R21', '100k', 'STO', 'BGATE')
    pair('R22', '100k', 'BAT_EN')
    pair('R23', '30k 0.1%', 'MEAS', 'BAT_DIV')
    pair('R24', '2k 0.1%', 'BAT_DIV')
    pair('R25', '10k', 'BAT_DIV', 'BAT_SENSE')
    pair('C22', '1n', 'BAT_DIV')

    add('U7', 'LIS3DHTR', 'VIO NC NC SCL GND SDA SA0 CS INT2 RES INT1 GND ADC3 VDD ADC2 ADC1',
        'V3 - - MOTION_SCL GND MOTION_SDA V3 V3 - GND MOTION_IRQ GND GND V3 GND GND', 'Accelerometer')
    pair('C23', '100n', 'V3')
    pair('C24', '100n', 'V3')
    pair('C25', '10u', 'V3')
    pair('R26', '10k', 'MOTION_SCL', 'V3')
    pair('R27', '10k', 'MOTION_SDA', 'V3')
    pair('R28', '2k2', 'MOTION_INT', 'MOTION_IRQ')

    add('U8', 'TPS22918DBV', 'VIN GND ON CT QOD VOUT', 'V3 GND SENS_EN CT1 SENS SENS')
    pair('R29', '100k', 'SENS_EN')
    pair('C26', '2n2', 'CT1')
    pair('C27', '1u', 'V3')
    pair('C28', '4u7', 'SENS')
    # AN10441. Each gate and source are on the switched side.
    for i, wire in enumerate(('SDA', 'SCL')):
        add(f'Q{5+i}', 'PMZB290UNE2', 'G S D', f'SENS {wire}_SW SENS_{wire}')
        pair(f'R{49+i}', '10k 1%', 'SENS_'+wire, 'V3')
        pair(f'R{51+i}', '2k2 1%', wire+'_SW', 'SENS')
    add('U10', 'LIS2MDLTR', 'SCL NC CS SDA C1 GND INT GND VDD VIO NC NC',
        'SCL_SW - SENS SDA_SW MAGREF GND - GND SENS SENS - -', 'Magnetometer')
    pair('C31', '100n', 'SENS')
    pair('C32', '100n', 'SENS')
    pair('C33', '220n', 'MAGREF')
    add('U11', 'LPS22HBTR', 'VIO SCL RES SDA SA0 CS INT GND GND VDD',
        'SENS SCL_SW GND SDA_SW GND SENS - GND GND SENS', 'Barometer')
    pair('C34', '100n', 'SENS')
    pair('C35', '100n', 'SENS')
    add('U12', 'VEML3328', 'GND SDA SCL VDD', 'GND SDA_SW SCL_SW SENS', 'Ambient light')
    pair('C36', '100n', 'SENS', cad='ALS bypass')
    add('M1', 'SPH0641LU4H-1', 'DATA SELECT GND CLOCK VDD', 'SD_SW GND GND CLK_SW SENS', 'Microphone')
    pair('C37', '100n class I', 'SENS', cad='Microphone bypass')
    add('U13', 'SN74LVC1G17 DCK', 'NC A GND Y VCC', '- MIC_CLK GND CLK_SW SENS', cad='Microphone clock buffer')
    pair('C38', '100n', 'SENS', cad='Clock buffer bypass')
    pair('R31', '100k', 'MIC_CLK', cad='Clock input bias')
    pair('R32', '100k', 'SD_SW', cad='Microphone data bias')
    add('U14', 'SN74AUP2G17', '1A GND 2A 2Y VCC 1Y', 'SD_SW GND IR_RAW IR_OUT V3 SD_BUF', cad='Microphone and IR buffer')
    pair('C39', '100n', 'V3', cad='Data buffer bypass')
    pair('R33', '1k', 'MIC_DATA', 'SD_BUF', cad='Microphone data resistor')
    pair('R34', '2k2', 'IR_RX', 'IR_OUT', cad='IR data resistor')

    add('U15', 'TPS22918DBV', 'VIN GND ON CT QOD VOUT', 'V3 GND IR_EN CT2 IR3 IR3', cad='IR supply switch')
    pair('R35', '100k', 'IR_EN', cad='IR enable bias')
    pair('C40', '2n2', 'CT2', cad='IR ramp capacitor')
    pair('C41', '1u', 'V3', cad='IR switch bypass')
    pair('R36', '100R', 'IR3', 'IR_FILT')
    pair('C42', '220n', 'IR_FILT')
    add('U16', 'VSOP38338', 'NC VS OUT NC NC GND IN GND',
        '- IR_FILT IR_RAW - - GND PHOTO GND', 'IR demodulator')
    pair('R37', '1M', 'IR_RAW', cad='IR input bias')
    logical('D1', 'VEMD2023SLX01', 'K A', 'PHOTO GND', 'IR receiver')
    logical('D2', 'VSMY14940', 'A K', 'IR_A IR_K', 'IR transmitter')
    logical('D3', 'CUW Y3SH.B2', 'A K', 'WHITE_A WHITE_K', 'Flashlight')
    for i, (ctrl, led, limit) in enumerate([('IR_TX', 'IR', '169R'), ('FLASH', 'WHITE', '680R')]):
        add('Q'+str(3+i), 'PMZB290UNE2', 'G S D', ctrl+' GND '+led+'_K')
        pair('R'+str(38+i), limit, 'V3', led+'_A')
        pair('R'+str(40+i), '100k', ctrl)
    add('D4', 'APHF1608LSEEQBDZGKC', 'A RED BLUE GREEN', 'V3 RED_K BLUE_K GREEN_K', 'RGB status')
    for i, k in enumerate(('RED', 'GREEN', 'BLUE')):
        pair(f'R{42+i}', '2k2', 'RGB_'+k[0], k+'_K')
    add('BZ1', 'SMTB-0940-T-3V-R', 'A B', 'PIEZO GND', 'Sounder allowance')
    pair('R45', '1k', 'BUZZ', 'PIEZO')
    return pins, parts
