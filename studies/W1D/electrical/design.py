"""W1D logical circuit. Named terminals mean that physical pad assignment remains open."""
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
    pair('Y1', '32768Hz 9pF', 'XL1', 'XL2')
    pair('C3', '13p trial', 'XL1')
    pair('C4', '13p trial', 'XL2')
    pair('L1', 'AANI-CH-0029', 'NFC1', 'NFC2', 'NFC chip')
    pair('C5', 'C0G tune', 'NFC1')
    pair('C6', 'C0G tune', 'NFC2')
    for i, net in enumerate(['RESET', 'KEY1', 'KEY2', 'KEY3']):
        cad = 'Reset body' if not i else f'Key {i} body'
        contact = net+'_SW' if i else net
        logical(f'SW{i+1}', 'N.O. side', 'COM NO', contact+' GND', cad)
        if i:
            pair(f'R{45+i}', '1k', net, contact)
        pair(f'R{i+1}', '100k' if i else '10k', net, 'V3')

    add('J1', 'FH34SRJ-10S-0.5SH', 'SCLK SI SCS EXTCOMIN DISP VDDA VDD EXTMODE VSS VSSA',
        'LCD_SCLK LCD_SI LCD_SCS LCD_VCOM DISP V3 V3 V3 GND GND', 'LCD connector')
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

    logical('J2', 'USB4135-GF-A', 'A5 A9 A12 B5 B9 B12 SH', 'CC1 VBUS GND CC2 VBUS GND GND', 'USB-C shell')
    pair('R10', '5k1', 'CC1')
    pair('R11', '5k1', 'CC2')
    pair('C11', '4u7 X7R 16V', 'VBUS')
    for i, net in enumerate(('VBUS', 'CC1', 'CC2'), 1):
        logical('TVS'+str(i), 'ESD TBD', 'K A', net+' GND')
    add('U3', 'TPS259470ARPW', 'EN OVLO AUXOFF FLT IN OUT DVDT GND ILM ITIMER',
        'UV OV - - VBUS VSAFE DVDT GND ILIM -', 'USB protection')
    pair('R12', '23k7', 'VBUS', 'UV')
    pair('R13', '10k', 'UV')
    pair('R14', '33k2 0.1%', 'VBUS', 'OV')
    pair('R15', '10k 0.1%', 'OV')
    pair('R16', '6k65', 'ILIM')
    pair('C12', '3n9', 'DVDT')
    pair('C43', '4u7 X7R 16V', 'VSAFE')
    pair('R17', '2R2', 'VSAFE', 'VIN5')
    pair('C13', '47u', 'VIN5')

    logical('PV1', 'KXOB25-05X3F', 'POS NEG', 'PV GND', 'SolarBIT')
    add('U4', 'AEM13920J0001',
        'ZMPP SRC1 BUFSRC1 SWBOOST1 SWBOOST2 BUFSRC2 SRC2 SHIP_MODE LOAD0 LOAD1 '
        'LOAD2 SWBUCK STO LOAD 5V_IN 5V_IMAX VDDIO IRQ SCL SDA '
        'ST_STO STO0 STO1 STO2 SRC1_MODE S1CFG0 S1CFG1 VINT S1CFG2 S1CFG3 '
        'S1CFG4 SRC2_MODE S2CFG0 S2CFG1 S2CFG2 GND S2CFG3 TH_MON S2CFG4 TH_REF EP',
        '- PV PVBUF PVSW - GND GND GND GND GND '
        'GND - STO - VIN5 IMAX GND - GND GND '
        '- - GND - - - GND VINT - GND '
        '- - - - - GND - NTC - TH_REF GND', 'Harvester')
    pair('R18', '820R', 'IMAX')
    pair('R19', '22k', 'TH_REF', 'NTC')
    pair('L2', '33uH', 'PVBUF', 'PVSW', 'Solar coil')
    pair('C14', '10u', 'PVBUF')
    pair('C15', '10u', 'VINT')
    pair('C16', '47u', 'STO')
    logical('J3', 'Protected pack TBD', 'POS NTC NEG', 'STO NTC GND', 'Pack plug')
    add('U5', 'TPS3840PL33DBVR', 'RESET_N VDD GND MR_N CT', 'RUN STO GND - DELAY', 'Supervisor')
    pair('C17', '100n', 'STO')
    pair('C18', '100n', 'DELAY')
    add('U6', 'TPS63900DSK', 'EN SEL CFG1 CFG2 CFG3 VOUT LX2 GND LX1 VIN EP',
        'RUN GND GND GND SET3 V3 LX2 GND LX1 STO GND', 'Buck boost')
    pair('R20', '13k3', 'SET3')
    pair('L3', '2u2H', 'LX1', 'LX2', 'Power coil')
    pair('C19', '10u', 'STO')
    pair('C20', '22u', 'V3')
    pair('C21', '22u', 'V3')

    logical('Q1', 'PMOS TBD', 'G S D', 'BGATE STO MEAS')
    logical('Q2', 'NMOS TBD', 'G S D', 'BAT_EN GND BGATE')
    pair('R21', '100k', 'STO', 'BGATE')
    pair('R22', '100k', 'BAT_EN')
    pair('R23', '100k 0.1%', 'MEAS', 'HALF')
    pair('R24', '100k 0.1%', 'HALF')
    pair('R25', '10k', 'HALF', 'BAT_SENSE')
    pair('C22', '10n', 'HALF')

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
    # AN10441. Source and gate on switched side, drain and exposed drain on V3 side.
    add('Q5', 'PMDXB550UNE', 'S1 G1 D2 S2 G2 D1 D1 D2',
        'SDA_SW SENS SENS_SCL SCL_SW SENS SENS_SDA SENS_SDA SENS_SCL')
    for i, wire in enumerate(('SDA', 'SCL')):
        pair(f'R{49+i}', '10k 1%', 'SENS_'+wire, 'V3')
        pair(f'R{51+i}', '10k 1%', wire+'_SW', 'SENS')
    add('U10', 'LIS2MDLTR', 'SCL NC CS SDA C1 GND INT GND VDD VIO NC NC',
        'SCL_SW - SENS SDA_SW MAGREF GND - GND SENS SENS - -', 'Magnetometer')
    pair('C31', '100n', 'SENS')
    pair('C32', '100n', 'SENS')
    pair('C33', '220n', 'MAGREF')
    add('U11', 'LPS22HBTR', 'VIO SCL RES SDA SA0 CS INT GND GND VDD',
        'SENS SCL_SW GND SDA_SW GND SENS - GND GND SENS', 'Barometer')
    pair('C34', '100n', 'SENS')
    pair('C35', '100n', 'SENS')
    add('U12', 'APDS-9253-001', 'GND INT NC VDD SDA SCL', 'GND - - SENS SDA_SW SCL_SW', 'Ambient light')
    pair('C36', '1u', 'SENS', cad='ALS bypass')
    add('M1', 'SPH0641LU4H-1', 'DATA SELECT GND CLOCK VDD', 'SD_SW GND GND CLK_SW SENS', 'Microphone')
    pair('C37', '100n class I', 'SENS')
    add('U13', 'SN74LVC1G17 DCK', 'NC A GND Y VCC', '- MIC_CLK GND CLK_SW SENS')
    pair('C38', '100n', 'SENS')
    pair('R31', '100k', 'MIC_CLK')
    pair('R32', '100k', 'SD_SW')
    add('U14', 'SN74AUP2G17', '1A GND 2A 2Y VCC 1Y', 'SD_SW GND IR_RAW IR_OUT V3 SD_BUF')
    pair('C39', '100n', 'V3')
    pair('R33', '1k', 'MIC_DATA', 'SD_BUF')
    pair('R34', '2k2', 'IR_RX', 'IR_OUT')

    add('U15', 'TPS22918DBV', 'VIN GND ON CT QOD VOUT', 'V3 GND IR_EN CT2 IR3 IR3')
    pair('R35', '100k', 'IR_EN')
    pair('C40', '2n2', 'CT2')
    pair('C41', '1u', 'V3')
    pair('R36', '100R', 'IR3', 'IR_FILT')
    pair('C42', '220n', 'IR_FILT')
    add('U16', 'VSOP38338', 'NC VS OUT NC NC GND IN GND',
        '- IR_FILT IR_RAW - - GND PHOTO GND', 'IR demodulator')
    pair('R37', '1M', 'IR_RAW')
    logical('D1', 'VEMD2023SLX01', 'K A', 'PHOTO GND', 'IR receiver')
    logical('D2', 'VSMY14940', 'A K', 'IR_A IR_K', 'IR transmitter')
    logical('D3', 'CUW Y3SH.B2', 'A K', 'WHITE_A WHITE_K', 'Flashlight')
    for i, (ctrl, led, limit) in enumerate([('IR_TX', 'IR', '169R'), ('FLASH', 'WHITE', '680R')]):
        logical('Q'+str(3+i), 'NMOS TBD', 'G S D', ctrl+' GND '+led+'_K')
        pair('R'+str(38+i), limit, 'V3', led+'_A')
        pair('R'+str(40+i), '100k', ctrl)
    add('D4', 'APHF1608LSEEQBDZGKC', 'A RED BLUE GREEN', 'V3 RED_K BLUE_K GREEN_K', 'RGB status')
    for i, k in enumerate(('RED', 'GREEN', 'BLUE')):
        pair(f'R{42+i}', '1k', 'RGB_'+k[0], k+'_K')
    logical('BZ1', 'Piezo TBD', 'POS NEG', 'PIEZO GND', 'Sounder allowance')
    pair('R45', '1k', 'BUZZ', 'PIEZO')
    return pins, parts
