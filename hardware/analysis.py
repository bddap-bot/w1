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
    fault = interfaces.stress(out, low)
    power.thermostat(out, *power.heat(out, load, usb_load, pack_load, fault))
    loads.sleep(out, usable)
    loads.light(out, floor, low, usable[0])
    loads.sound(out, low)
    interfaces.platform(out)
    interfaces.crystal(out)
    interfaces.signals(out, low)
    loss.esd(out)
    loss.collapse(out, load)
    return out.finish()


if __name__ == '__main__':
    raise SystemExit(main())
