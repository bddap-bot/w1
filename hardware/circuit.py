"""W1 circuit: every placed part, its exact order code and every pin's net."""
import csv
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Item:
    """One purchasable part. `pins` maps footprint pad number to pin name."""
    value: str
    maker: str
    mpn: str
    lcsc: str
    footprint: str
    package: str
    pins: dict


@dataclass(frozen=True)
class Part:
    item: Item
    role: str
    nets: dict  # pad -> net, '-' for a deliberate open

    @property
    def pins(self):
        return self.item.pins


def numbered(names):
    return {str(i): name for i, name in enumerate(names.split(), 1)}


def named(names):
    return {name: name for name in names.split()}


def two(value, maker, mpn, lcsc, footprint, package):
    return Item(value, maker, mpn, lcsc, footprint, package, {'1': '1', '2': '2'})


def res(value, mpn, lcsc, maker='UNI-ROYAL'):
    return two(value, maker, mpn, lcsc, 'R_0402', '0402')


with (HERE / 'pins.csv').open() as f:
    MODULE = list(csv.DictReader(f))

ITEMS = {
    'module': Item('BMD-340', 'u-blox', 'BMD-340-A-R', 'C5456944', 'BMD-340', 'LGA 15x10.2',
                   {p['pad']: p['pin'] for p in MODULE}),
    'charger': Item('BQ25185', 'Texas Instruments', 'BQ25185DLHR', 'C19725033', 'DLH0010A', 'WSON-10 2.2x2',
                    numbered('SYS BAT STAT2 /CE GND TS/MR ILIM/VSET ISET STAT1 IN EP')),
    'ldo': Item('RT9080-30', 'Richtek', 'RT9080-30GJ5', 'C965900', 'TSOT-23-5', 'TSOT-23-5',
                numbered('VIN GND EN NC VOUT')),
    'thermostat': Item('TMP390A2', 'Texas Instruments', 'TMP390A2DRLR', 'C5219772', 'SOT-563', 'SOT-563',
                       numbered('SETA SETB GND OUTB VDD OUTA')),
    'gauge': Item('MAX17048', 'Analog Devices', 'MAX17048G+T10', 'C2682616', 'TDFN-8_2x2', 'TDFN-8 2x2',
                  numbered('CTG CELL VDD GND ALRT QSTRT SCL SDA EP')),
    'buffer': Item('SN74LVC2G17', 'Texas Instruments', 'SN74LVC2G17DCKR', 'C50714', 'SC-70-6', 'SC-70-6',
                   numbered('1A GND 2A 2Y VCC 1Y')),
    'led_sink': Item('CAT4002A', 'onsemi', 'CAT4002ASD-GT3', 'C890382', 'SC-70-6', 'SC-70-6',
                     numbered('EN/DIM RSET VIN LED2 GND LED1')),
    'comparator': Item('TLV7031', 'Texas Instruments', 'TLV7031DCKR', 'C2863637', 'SC-70-5', 'SC-70-5',
                       numbered('OUT VEE IN+ IN- VCC')),
    'accel': Item('LIS2DW12', 'STMicroelectronics', 'LIS2DW12TR', 'C189624', 'LGA-12_2x2', 'LGA-12 2x2',
                  numbered('SCL CS SA0 SDA NC GND RES GND VDD VDD_IO INT2 INT1')),
    'baro': Item('LPS22HH', 'STMicroelectronics', 'LPS22HHTR', 'C2827824', 'HLGA-10_2x2', 'HLGA-10 2x2',
                 numbered('VDD_IO SCL RES SDA SA0 CS INT GND GND VDD')),
    'compass': Item('LIS2MDL', 'STMicroelectronics', 'LIS2MDLTR', 'C919695', 'LGA-12_2x2', 'LGA-12 2x2',
                    numbered('SCL NC CS SDA C1 GND INT GND VDD VDD_IO NC NC')),
    'light': Item('VEML3328', 'Vishay', 'VEML3328', 'C509073', 'VEML3328', 'OPLGA-4',
                  numbered('GND SDA SCL VDD')),
    'mic': Item('T3902', 'TDK InvenSense', 'MMICT390200012', 'C3171752', 'LGA-5_3.5x2.65_Mic', 'LGA-5 3.5x2.65',
                numbered('DATA SELECT GND CLK VDD')),
    'sounder': two('PKMCS0909E4000', 'Murata', 'PKMCS0909E4000-R1', 'C910763', 'PKMCS0909E', 'SMD 9x9'),
    'ir_rx': Item('VSOP38338', 'Vishay', 'VSOP38338', 'C192566', 'VSOP38338', 'QFN 2x2',
                  numbered('NC VS OUT NC NC GND IN GND')),
    'photodiode': Item('TEMD5110X01', 'Vishay', 'TEMD5110X01', 'C5137027', 'TEMD5110X01', '5x4.24',
                       named('K A')),
    'ir_led': Item('VSMY14940', 'Vishay', 'VSMY14940', 'C511069', 'VSMY14940', 'side view', named('A K')),
    'white_led': Item('CUW Y3SH.B2', 'ams OSRAM', 'CUW Y3SH.B2-GFJD-5J6T-Z242-20-R18-Z', 'C6542228',
                      'CUW_Y3SH_B2', 'side view', named('A K')),
    'rgb_led': Item('APHF1608', 'Kingbright', 'APHF1608LSEEQBDZGKC', 'C3019171', 'APHF1608', '0603 RGB',
                    numbered('A RED BLUE GREEN')),
    'nfet': Item('DMG1012T', 'Diodes', 'DMG1012T-7', 'C20512', 'SOT-523', 'SOT-523', numbered('G S D')),
    'ideal_diode': Item('LM66100', 'Texas Instruments', 'LM66100DCKR', 'C2869734', 'SC-70-6', 'SC-70-6',
                        numbered('VIN GND CE NC ST VOUT')),
    'small_schottky': Item('BAT54X', 'Jiangsu Changjing', 'BAT54X', 'C77329', 'SOD-523', 'SOD-523',
                           {'1': 'K', '2': 'A'}),
    'supervisor': Item('TLV809EA26', 'Texas Instruments', 'TLV809EA26DBZR', 'C2862607', 'SOT-23', 'SOT-23',
                       numbered('GND RESET VDD')),
    'and_gate': Item('74LVC1G08', 'Diodes Incorporated', '74LVC1G08Z-7', 'C842517', 'SOT-553', 'SOT-553', numbered('A B GND Y VCC')),
    'esd': Item('TPD1E05U06', 'Texas Instruments', 'TPD1E05U06DPYR', 'C436349', 'DPY0002A', 'X1SON-2 0.6x1',
                numbered('IO GND')),
    'crystal': Item('32.768 kHz 9 pF', 'Epson', 'Q13FC13500003', 'C99010', 'Crystal_3215', '3.2x1.5',
                    numbered('1 2')),
    'key': Item('EVQP7J01P', 'Panasonic', 'EVQP7J01P', 'C2828254', 'EVQP7J01P', 'SMD 3.5x2.9',
                {'1': '1', '1p': '1', '2': '2', '2p': '2'}),
    'usb': Item('USB4135-GF-A', 'GCT', 'USB4135-GF-A', 'C5438410', 'USB4135-GF-A', 'USB-C 6P',
                {'A5': 'CC1', 'A9': 'VBUS', 'A12': 'GND', 'B5': 'CC2', 'B9': 'VBUS', 'B12': 'GND', 'SH': 'SHELL'}),
    'pack': Item('PH 2P', 'JST', 'S2B-PH-SM4-TB(LF)(SN)', 'C295747', 'S2B-PH-SM4-TB', 'PH side entry',
                 {'1': '+', '2': '-', 'MP': 'TAB'}),
    'lcd': Item('AYF531035', 'Panasonic', 'AYF531035', 'C425133', 'AYF531035', '0.5 FFC 10P',
                # Sharp terminal n lands on contact 11-n.
                numbered('VSSA VSS EXTMODE VDD VDDA DISP EXTCOMIN SCS SI SCLK') | {'MP': 'TAB'}),
    'swd': Item('SH 3P', 'JST', 'SM03B-SRSS-TB(LF)(SN)', 'C160403', 'SM03B-SRSS-TB', 'SH side entry',
                numbered('SWCLK GND SWDIO') | {'MP': 'TAB'}),
    '10u': two('10uF 25V X5R', 'Samsung', 'CL10A106MA8NRNC', 'C96446', 'C_0603', '0603'),
    '4u7': two('4.7uF 25V X5R', 'YAGEO', 'CC0603KRX5R8BB475', 'C326580', 'C_0603', '0603'),
    '1u': two('1uF 25V X5R', 'YAGEO', 'CC0402KRX5R8BB105', 'C326568', 'C_0402', '0402'),
    '220n': two('220nF 25V X7R', 'CCTC', 'TCC0402X7R224K250AT', 'C915854', 'C_0402', '0402'),
    '100n': two('100nF 16V X7R', 'Samsung', 'CL05B104KO5NNNC', 'C1525', 'C_0402', '0402'),
    '10n_x7r': two('10nF 50V X7R', 'Samsung', 'CL05B103KB5NNNC', 'C15195', 'C_0402', '0402'),
    '10n': two('10nF 50V C0G 1%', 'YAGEO', 'CC0603FRNPO9BN103', 'C7500385', 'C_0603', '0603'),
    '12p': two('12pF 50V C0G', 'FH', '0402CG120J500NT', 'C1547', 'C_0402', '0402'),
    '2R2': res('2.2R 1%', '0402WGF220KTCE', 'C25101'),
    '100R': res('100R 1%', '0402WGF1000TCE', 'C25076'),
    '1k': res('1k 1%', '0402WGF1001TCE', 'C11702'),
    '1k4': res('1.4k 1%', '0402WGF1401TCE', 'C39650'),
    '2k15': res('2.15k 1%', '0402WGF2151TCE', 'C25878'),
    '4k3': res('4.3k 1%', '0402WGF4301TCE', 'C25899'),
    '5k1': res('5.1k 1%', '0402WGF5101TCE', 'C25905'),
    '6k8': res('6.8k 1%', '0402WGF6801TCE', 'C25917'),
    '10k': res('10k 1%', '0402WGF1002TCE', 'C25744'),
    '16k2': res('16.2k 1%', '0402WGF1622TCE', 'C27176'),
    '75k': res('75k 1%', '0402WGF7502TCE', 'C25798'),
    '100k': res('100k 1%', '0402WGF1003TCE', 'C25741'),
    '130k': res('130k 1%', '0402WGF1303TCE', 'C52929'),
    '1M18': res('1.18M 1%', 'CRCW04021M18FKED', 'C2078625', 'Vishay'),
    '2M2': res('2.2M 1%', '0402WGF2204TCE', 'C11490'),
    '4M7': res('4.7M 1%', 'RTT024704FTH', 'C159024', 'RALEC'),
}

PARTS = {}


def role(item, nets):
    """Function in this circuit, including where one order code has several uses."""
    a, b = nets[:2]
    if ITEMS[item].footprint.startswith('C_'):
        return {
            'XL1': 'Crystal load', 'XL2': 'Crystal load', 'EN': 'Supply startup delay',
            'CHG_OK': 'Hold charging off during startup', 'SCS_R': 'AC couple chip select',
            'DISP': 'Filter display enable', 'OSC_N': 'LCD inversion timing',
            'BZ_A': 'Block DC to sounder', 'IR_TX': 'Block steady IR drive',
            'MAG_C1': 'Compass reservoir',
        }.get(a, f'Decouple {a}')
    if b == 'VOSC' and ITEMS[item].footprint.startswith('R_'):
        return 'Feed LCD oscillator'
    if item == 'buffer':
        return 'Isolate microphone clock' if a == 'MIC_CLK' else f'Buffer {a} and {nets[2]}'
    if item == 'and_gate':
        return f'Gate {nets[3]}'
    return {
        'module': 'Processor and Bluetooth radio', 'usb': 'USB-C power input',
        'esd': f'Clamp ESD on {a}', 'charger': 'Charge cell and supply system',
        'pack': 'Battery connection', 'thermostat': 'Inhibit charging outside temperature limits',
        'ldo': 'Regulate 3 V rail', 'ideal_diode': 'Isolate regulator input on power loss',
        'schottky': 'Clamp reverse regulator voltage', 'gauge': 'Estimate battery charge',
        'crystal': 'Low power clock reference', 'swd': 'Programming and debug port',
        'key': 'Cut processor power for recovery' if a == 'EN' else f'User button {a.split("_")[0]}',
        'lcd': 'Memory LCD connection', 'comparator': 'Generate LCD polarity inversion',
        'small_schottky': f'Clamp {a if b == "GND" else b}', 'supervisor': 'Take display inputs low before the supply goes',
        'accel': 'Detect motion', 'baro': 'Measure air pressure',
        'compass': 'Measure magnetic field', 'light': 'Measure ambient colour and light',
        'mic': 'Capture digital audio', 'sounder': 'Piezo alerts',
        'ir_rx': 'Demodulate IR remote signals', 'photodiode': 'Detect infrared light',
        'nfet': {'CHG_OK': 'Enable charging', 'VT': 'Detect USB power'}.get(a, f'Switch {nets[-1]}'),
        'led_sink': 'Regulate torch LED current', 'white_led': 'Torch illumination',
        'ir_led': 'Transmit infrared commands', 'rgb_led': 'Colour status indicator',
    }[item]


def add(ref, item, nets, job=None):
    """Connect pads in the item's own pin order."""
    nets = nets.split()
    job = job or role(item, nets)
    item = ITEMS[item]
    assert ref not in PARTS, ref
    PARTS[ref] = Part(item, job, dict(zip(item.pins, nets, strict=True)))


add('U1', 'module', ' '.join(p['net'] for p in MODULE))

# USB-C power input. The data lines are not used.
add('J1', 'usb', 'CC1 VBUS GND CC2 VBUS GND GND')
add('R1', '5k1', 'CC1 GND', 'USB-C sink identification')
add('R2', '5k1', 'CC2 GND', 'USB-C sink identification')
add('D1', 'esd', 'VBUS GND')
add('D2', 'esd', 'CC1 GND')
add('D3', 'esd', 'CC2 GND')
add('C1', '4u7', 'VBUS GND')

# Charger with power path: 4.1 V, so its tolerance stays below the pack's 4.2 V,
# 500 mA from USB and 59 mA charge.
add('U2', 'charger', 'SYS BAT STAT2_IC CHG_OFF GND TS ILIM ISET STAT1_IC VBUS GND')
add('R3', '130k', 'ILIM GND', 'Program charger input limit and voltage')
add('R4', '5k1', 'ISET GND', 'Set charge current')
add('R5', '10k', 'TS GND', 'Bias charger temperature input')
add('C2', '10u', 'SYS GND')
add('C34', '10u', 'SYS GND')
add('C4', '4u7', 'BAT GND')
add('R6', '2k15', 'STAT1_IC STAT1', 'Limit current on STAT1_IC')
add('R7', '2k15', 'STAT2_IC STAT2', 'Limit current on STAT2_IC')
add('J2', 'pack', 'BAT GND GND')

# The thermostat enables charging only between its two trips. It runs from SYS,
# so it keeps its hysteresis from before USB arrived, when the pack may be
# hotter or colder than the board. Its pull-up needs USB. R56 and C28 hold
# charging off for about as long as its first reading takes.
add('R8', '10k', 'VBUS VT', 'Feed thermostat pull-up')
add('C5', '100n', 'VT GND')
add('U4', 'thermostat', 'SETA SETB GND TEMP_OK SYS TEMP_OK')
add('C35', '100n', 'SYS GND')
add('R9', '1k4', 'SETA GND', 'Set temperature trip A')
add('R10', '16k2', 'SETB GND', 'Set temperature trip B')
# R8 and R65 keep the pull-up below what U4's own supply allows it at any USB voltage.
add('R11', '10k', 'VT TEMP_OK', 'Pull up temperature interlock')
add('R65', '75k', 'TEMP_OK GND', 'Divide temperature interlock')
add('R56', '1M18', 'TEMP_OK CHG_OK', 'Delay charge enable')
add('C28', '220n', 'CHG_OK GND')
# A refusal or an unplugged cable empties C28 within milliseconds, so no replug
# inherits an old permission. R61 keeps that pulse within what U4 may sink. R58
# halves what Q6 sees of U4's low level.
add('D14', 'small_schottky', 'CHG_DUMP CHG_OK')
add('R61', '10k', 'TEMP_OK CHG_DUMP', 'Limit charge enable discharge')
add('R58', '1M18', 'CHG_OK GND', 'Pull down charge enable')
add('Q6', 'nfet', 'CHG_OK GND CHG_OFF')
add('R12', '100k', 'VBUS CHG_OFF', 'Disable charging by default')
add('R13', '100k', 'CHG_OFF GND', 'Bias charger disable input')
add('Q7', 'nfet', 'VT GND USB_ND')
add('R55', '2k15', 'USB_ND USB_N', 'Limit current on USB_ND')

# 3 V supply. U3 must never see its output above its input. U15 opens when SYS
# falls below V3, so C3 and not SYS feeds U3 while V3 runs down. Diodes from V3
# to SYS would leak more into V3 than a sleeping watch uses.
add('U15', 'ideal_diode', 'SYS GND V3 GND GND LDO_IN')
# R59 alone holds a plug-in surge from any pack below U15's pulse rating.
add('R59', '2R2', 'LDO_IN C3_R', 'Limit battery plug-in surge')
add('C3', '1u', 'C3_R GND')
# U3 itself drains C3 faster than a sleeping watch drains V3.
add('D4', 'small_schottky', 'LDO_IN V3')
# The recovery button holds EN low, which removes power from the processor
# whatever its firmware has configured.
add('U3', 'ldo', 'LDO_IN GND EN - V3')
add('R14', '100k', 'SYS EN', 'Enable the regulator')
add('C6', '100n', 'EN GND')
add('R57', '100R', 'EN EN_SW', 'Limit recovery switch current')
add('SW4', 'key', 'EN_SW EN_SW GND GND')
add('C7', '10u', 'V3 GND')
add('C8', '10u', 'V3 GND')
add('U5', 'gauge', 'GND BAT BAT GND - GND SCL SDA GND')
add('C9', '100n', 'BAT GND')

add('C10', '100n', 'V3 GND')
add('R15', '10k', 'RESET V3', 'Pull up RESET')
add('Y1', 'crystal', 'XL2 XL1')
add('C11', '12p', 'XL2 GND')
add('C12', '12p', 'XL1 GND')
add('J4', 'swd', 'SWCLK_J GND SWDIO_J GND')
add('R16', '4k3', 'SWCLK_J SWDCLK', 'Limit current on SWCLK_J')
add('R17', '4k3', 'SWDIO_J SWDIO', 'Limit current on SWDIO_J')
add('D5', 'small_schottky', 'V3 SWDCLK')
add('D6', 'small_schottky', 'V3 SWDIO')

for i in (1, 2, 3):
    add(f'SW{i}', 'key', f'KEY{i}_SW KEY{i}_SW GND GND')
    add(f'R{17+i}', '2k15', f'KEY{i}_SW KEY{i}', f'Limit KEY{i} switch current')

# Display. Its inputs may never rise above its supply, so gates on that supply
# drive all five. U18 makes every gate output low while the supply can still
# drive it low, whatever the processor is doing. Until then R67 to R71 draw more
# from each high output than a falling supply takes from the line's own
# capacitance, so the gate always sources and the input stays below the supply.
# SCS is AC coupled so a stuck processor pin cannot stop the COM inversion, which
# the comparator oscillator drives whenever DISP is high. LCD_DISP floats when the
# processor resets, so U6's Schmitt input turns its slow fall into one edge.
add('J3', 'lcd', 'GND GND V3 V3 V3 DISP COM SCS SI SCLK GND')
add('C13', '1u', 'V3 GND')
add('C14', '1u', 'V3 GND')
add('U18', 'supervisor', 'GND PANEL_OK V3')
add('U16', 'and_gate', 'LCD_SI PANEL_OK GND SI V3')
add('U17', 'and_gate', 'LCD_SCLK PANEL_OK GND SCLK V3')
add('C31', '100n', 'V3 GND')
add('U19', 'and_gate', 'LCD_SCS PANEL_OK GND SCS_EN V3')
add('C36', '100n', 'V3 GND')
add('U20', 'and_gate', 'DISP_ON PANEL_OK GND DISP V3')
add('U21', 'and_gate', 'LCD_COM DISP GND COM V3')
add('C33', '100n', 'V3 GND')
add('U6', 'buffer', 'SCS_AC GND LCD_DISP DISP_ON V3 SCS')
add('C15', '100n', 'V3 GND')
for i, net in enumerate(('DISP', 'COM', 'SCS', 'SI', 'SCLK'), 67):
    add(f'R{i}', '4M7', f'{net} GND', f'Hold {net} below the supply')
add('R62', '100k', 'LCD_SCS GND', 'Pull down LCD_SCS')
add('R54', '1k', 'SCS_EN SCS_R', 'Limit chip select current')
add('C16', '1u', 'SCS_R SCS_AC')
add('R21', '100k', 'SCS_AC GND', 'Pull down SCS_AC')
add('D7', 'small_schottky', 'SCS_AC GND')
add('R22', '2M2', 'LCD_DISP GND', 'Pull down LCD_DISP')
add('R23', '100k', 'LCD_SCLK GND', 'Pull down LCD_SCLK')
add('R24', '100k', 'LCD_SI GND', 'Pull down LCD_SI')
add('R25', '2k15', 'DISP_ON VOSC')
add('C18', '10n_x7r', 'VOSC GND')
add('U7', 'comparator', 'LCD_COM GND OSC_P OSC_N VOSC')
add('R26', '4M7', 'VOSC OSC_P', 'Bias LCD oscillator')
add('R27', '4M7', 'OSC_P GND', 'Bias LCD oscillator')
add('R28', '4M7', 'LCD_COM OSC_P', 'LCD oscillator feedback')
add('R29', '1M18', 'LCD_COM OSC_N', 'LCD oscillator feedback')
add('C19', '10n', 'OSC_N GND')
# Lets the firmware keep chip select clear of a COM edge and see that U18 stopped
# the display, but never stop COM.
add('R53', '100k', 'COM COM_SENSE', 'Sense LCD inversion')

# Sensors share one always-powered 100 kHz bus.
add('R30', '100R', 'SDA_MCU SDA', 'Limit current on SDA_MCU')
add('R31', '100R', 'SCL_MCU SCL', 'Limit current on SCL_MCU')
add('R32', '2k15', 'V3 SDA', 'Pull up SDA')
add('R33', '2k15', 'V3 SCL', 'Pull up SCL')
add('U8', 'accel', 'SCL V3 V3 SDA - GND GND GND V3 V3 - MOTION_IRQ')
add('C20', '100n', 'V3 GND')
add('R34', '10k', 'MOTION_IRQ MOTION_INT', 'Limit current on MOTION_IRQ')
add('U9', 'baro', 'V3 SCL GND SDA GND V3 - GND GND V3')
add('C21', '100n', 'V3 GND')
add('U10', 'compass', 'SCL - V3 SDA MAG_C1 GND - GND V3 V3 - -')
add('C22', '100n', 'V3 GND')
add('C29', '10u', 'V3 GND')
add('C23', '220n', 'MAG_C1 GND')
add('U11', 'light', 'GND SDA SCL V3')
add('C24', '100n', 'V3 GND')

# The microphone draws 12 uA even asleep, so a processor pin supplies it. Its
# clock buffer tolerates a driven input while unpowered; the microphone does not.
add('MK1', 'mic', 'MIC_D GND GND MIC_CK MIC_EN')
add('C25', '100n', 'MIC_EN GND')
add('U14', 'buffer', 'MIC_CLK GND GND - MIC_EN MIC_CK')
add('R35', '5k1', 'MIC_D MIC_DATA', 'Limit current on MIC_D')

add('R37', '1k', 'BUZZ_A BZ_A', 'Limit sounder current')
add('R38', '1k', 'BUZZ_B BZ_B', 'Limit sounder current')
add('C26', '1u', 'BZ_A BZ_C')
add('R39', '100k', 'BZ_C BZ_B', 'Discharge sounder')
add('BZ1', 'sounder', 'BZ_C BZ_B')

add('R40', '100R', 'IR_EN IR_VS', 'Filter IR receiver supply')
add('C27', '100n', 'IR_VS GND')
add('D13', 'small_schottky', 'V3 IR_VS')
add('U12', 'ir_rx', '- IR_VS IR_OUT - - GND PHOTO GND')
add('D8', 'photodiode', 'PHOTO GND')
add('R41', '100k', 'IR_OUT IR_RX', 'Limit current on IR_OUT')

# AC coupling lets the 38 kHz carrier through but no steady level.
add('C32', '100n', 'IR_TX IR_GATE')
for q, control, drain in [('2', 'IR_GATE', 'IRLED_K'), ('3', 'RGB_R', 'RED_K'),
                          ('4', 'RGB_G', 'GREEN_K'), ('5', 'RGB_B', 'BLUE_K')]:
    add('Q'+q, 'nfet', f'{control} GND {drain}')
    add(f'R{41+int(q)}', '100k', f'{control} GND', f'Pull down {control}')
# 16 mA in each white LED from a full or an empty pack. USB is a hotter supply,
# so Q8 opens there and leaves 11 mA, whatever the firmware does.
add('U13', 'led_sink', 'FLASH WHITE_SET SYS WHITE2_K GND WHITE1_K')
add('R47', '6k8', 'WHITE_SET GND', 'Set torch current')
add('R60', '16k2', 'WHITE_SET WHITE_BAT', 'Raise torch current on battery')
add('Q8', 'nfet', 'USB_ND GND WHITE_BAT')
add('C30', '1u', 'SYS GND')
add('D9', 'white_led', 'SYS WHITE1_K')
add('D10', 'white_led', 'SYS WHITE2_K')
add('R49', '100R', 'V3 IRLED_A', 'Limit IR emitter current')
add('D11', 'ir_led', 'IRLED_A IRLED_K')
add('D12', 'rgb_led', 'SYS RED_R BLUE_R GREEN_R')
add('R50', '2k15', 'RED_R RED_K', 'Limit red LED current')
add('R51', '2k15', 'GREEN_R GREEN_K', 'Limit green LED current')
add('R52', '2k15', 'BLUE_R BLUE_K', 'Limit blue LED current')

# Bare pads, not placed: label -> net.
PADS = {'GND': 'GND', '3V': 'V3', 'RST': 'RESET', 'EN': 'EN', 'SYS': 'SYS', 'A1': 'AUX1',
        'BAT': 'BAT', 'A2': 'AUX2', 'USB': 'VBUS', 'A3': 'AUX3', 'A4': 'AUX4'}


def nets():
    table = {}
    for ref, part in PARTS.items():
        for pad, net in part.nets.items():
            if net != '-':
                table.setdefault(net, []).append(f'{ref}.{pad}')
    for label, net in PADS.items():
        table.setdefault(net, []).append(f'TP_{label}.1')
    return table


def check():
    for net, ends in nets().items():
        assert len(ends) > 1, f'{net} reaches only {ends}'
    codes = {}
    for name, item in ITEMS.items():
        assert codes.setdefault(item.lcsc, name) == name, item
    unused = set(ITEMS) - {name for name, item in ITEMS.items() for p in PARTS.values() if p.item is item}
    assert not unused, unused


check()

if __name__ == '__main__':
    print(len(PARTS), 'parts,', len(ITEMS), 'order codes,', len(nets()), 'nets')
