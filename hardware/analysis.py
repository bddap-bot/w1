"""Run from the repository root with python3 hardware/analysis.py."""

from analysis import Report, inventory
from analysis import display, interfaces, loads, loss, power


def main():
    out = Report()
    inventory(out)
    load = power.all_on(out)
    floor, low, usb_load = power.supply(out, load)
    power.capacitors(out)
    display.oscillator(out, low)
    display.timing(out, low)
    usable = power.charging(out)
    power.thermostat(out, *power.heat(out, load, usb_load))
    loads.sleep(out, usable)
    loads.light(out, floor, low)
    loads.sound(out, low)
    interfaces.crystal(out)
    interfaces.signals(out, low)
    interfaces.stress(out, low)
    loss.esd(out)
    loss.collapse(out, load)
    print(f'{len(out.failed)} failed or unproven of {out.count} checks')
    return int(bool(out.failed))


if __name__ == '__main__':
    raise SystemExit(main())
