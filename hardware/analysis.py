"""Run from the repository root with python3 hardware/analysis.py."""

from analysis import Report, inventory
from analysis import display, interfaces, loads, loss, power


def main():
    out = Report()
    inventory(out)
    load = power.all_on(out)
    floor, low, usb_load, pack_load = power.supply(out, load)
    display.oscillator(out, low)
    display.timing(out, low)
    usable = power.charging(out)
    fault, battery, held = interfaces.stress(out, low)
    out.hi('E6', 'pack plus GPIO contention', pack_load + battery, power.AH, 'mA', power.PACK + ' resistor ceiling')
    out.hi(
        'E6', 'pack incl three pressed', pack_load + battery + held, power.AH, 'mA', power.PACK + ' resistor ceiling'
    )
    ir = power.led(0)[49]
    out.hi(
        'E6', 'pack static key conflicts', pack_load - ir + battery + held, power.AH, 'mA', power.PACK + ' after C32'
    )
    out.hi(
        'E6',
        'pack contention at 30% IR',
        pack_load - (1 - power.IR_DUTY) * ir + battery + held,
        power.AH,
        'mA',
        power.PACK + ' resistor ceiling',
    )
    out.hi('E6', 'V3 plus GPIO contention', load + fault + held, 600, 'mA', power.LDO)
    power.thermostat(out, *power.heat(out, load, usb_load, fault + held))
    loads.sleep(out, usable)
    loads.light(out, floor, low, usable[0])
    loads.sound(out, low)
    interfaces.platform(out)
    interfaces.crystal(out)
    interfaces.signals(out, low)
    loss.esd(out)
    loss.collapse(out, load)
    print(f'{len(out.failed)} failed or unproven of {out.count} checks')
    return int(bool(out.failed))


if __name__ == '__main__':
    raise SystemExit(main())
