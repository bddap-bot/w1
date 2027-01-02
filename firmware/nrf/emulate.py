"""Run the default app's Thumb image through two hours of use, faults included."""
from unicorn import UC_HOOK_MEM_WRITE

from machine import CLOCK, FIRMWARE, GPIOTE, LFCLKSTAT, MINUTE, PINS, WAKES, Parts, Watch

IMAGE = FIRMWARE / 'target/clock/standalone.bin'


def start(**changes):
    u = Watch(IMAGE.read_bytes())
    for name, value in changes.items():
        setattr(u, name, value)
    return u.settle(entry=u.read(4))


def check_hours():
    u = start()
    assert u.parts.parked() and u.parts.writes, 'sensors asleep'
    assert u.read(CLOCK + 0x578) == 1 and u.read(0x40000558) == 0x5a
    assert u.frames[0] == b'\x20\0' and u.big() == '00:00' and u.charge() == '80%'
    assert MINUTE - 2 <= u.delay
    quiet = len(u.parts.writes)
    for minute in range(1, 61):
        u.sleep()
        assert u.big() == f'{minute//60:02}:{minute % 60:02}'
        if minute < 60:
            assert u.dirty < 64 and u.delay >= MINUTE - 2
    assert len(u.parts.writes) == quiet, 'only the gauge is read while showing time'
    u.screen = [bytes(16)]*128  # A disturbance the processor cannot see.
    for _ in range(60):
        u.sleep()
    assert u.big() == '02:00' and not u.pixel(0, 127), 'hourly rewrite repairs the glass'


def check_keys():
    u = start()
    u.tap('KEY1')
    assert not u.high('FLASH')
    u.tap('KEY1')
    assert u.high('FLASH') and u.big() == '00:00'
    u.sleep()
    assert u.high('FLASH'), 'the light stays on'
    u.tap('KEY1').tap('KEY1')
    assert not u.high('FLASH') and not u.read(CLOCK + 0x40c), 'the crystal rests with it'
    u.tap('KEY2')
    before = int(u.small())
    for n in range(1, 4):
        while u.delay < 100:
            u.sleep()
        u.sleep()
        assert int(u.small()) >= before + n and u.dirty < 32
    u.tap('KEY2')
    assert u.text(16, 98, 2, 9) == '+H SET +M'
    u.tap('KEY1').tap('KEY3').tap('KEY3')
    assert u.big()[:2] == '01' and u.big() in ('01:02', '01:03')
    u.press(1)
    for _ in range(6):
        u.sleep()
    assert u.big()[:2] > '04', 'held key repeats'
    u.press(0)
    u.tap('KEY2')
    assert u.charge() == '80%' and not u.high('FLASH')
    # A bounce shorter than the debounce time does nothing.
    u.pressed = 2
    u.settle()
    u.advance(1)
    u.pressed = 0
    u.settle().sleep()
    assert u.charge() == '80%'
    # Nor does one seen only while the wake-ups are being armed.
    u = start()
    flick = [u.cpu.hook_add(UC_HOOK_MEM_WRITE, lambda *_: setattr(u, 'pressed', 1),
                            begin=GPIOTE + 0x308, end=GPIOTE + 0x308),
             u.cpu.hook_add(UC_HOOK_MEM_WRITE, lambda *_: setattr(u, 'pressed', 0),
                            begin=PINS['KEY1'].config, end=PINS['KEY1'].config)]
    u.sleep()
    for hook in flick:
        u.cpu.hook_del(hook)


def check_power():
    u = start()
    u.usb, u.stat = True, (True, False)
    u.settle()
    assert u.charge() == '80%+'
    u.stat = (True, True)
    assert u.settle().charge() == '80%'
    u.parts.words[0x36][2] = 3299*64//5
    u.sleep()
    assert not u.off, 'USB keeps the watch on'
    u.tap('KEY1').tap('KEY1')
    count = len(u.frames)
    u.usb = False
    u.settle()
    assert not u.off and u.delay <= 128, 'a second reading decides'
    u.sleep()
    assert u.off and not u.high('LCD_DISP') and not u.high('FLASH')
    assert u.frames[count:] == [b'\x20\0'], 'pixels cleared before DISP fell'
    for net in WAKES:
        assert u.read(PINS[net].config) == 0xc | (3 << 16 if net == 'USB_N' else 0), net
    u = start()
    u.tap('KEY1').tap('KEY1')
    u.fail_power()
    assert not u.high('FLASH') and not u.shown()
    u.screen = [bytes(16)]*128
    u.sagging = True
    for _ in range(2):
        u.sleep()
        assert not u.dirty, 'nothing reaches the display until V3 is back'
    u.sagging = False
    u.sleep()
    assert not u.high('FLASH') and u.shown() and u.big() == '00:03', 'only the light stays off'
    u.sleep()
    assert 0 < u.dirty < 64, 'the image is redrawn once'
    u = start(parts=missing(0x36))
    assert u.charge() == '--%' and not u.off


def missing(*addresses):
    parts = Parts()
    parts.missing |= set(addresses)
    return parts


def check_faults():
    mark = lambda u: u.text(2, 2, 1, 1)
    assert mark(start()) == ''
    for address in (0x19, 0x5c, 0x1e, 0x10):
        assert mark(start(parts=missing(address))) == '✗'
    u = Watch(IMAGE.read_bytes())
    u.com_runs = False
    assert u.settle(entry=u.read(4)).big() == '00:00', 'a stopped COM only slows the image'
    for fault in ('short', 'hang', 'stuck'):
        u = Watch(IMAGE.read_bytes())
        u.lcd_fault = fault
        u.boot()
        assert u.light_log == ['R', '']*3 and not u.high('LCD_DISP')
        u = start().tap('KEY1').tap('KEY1')
        assert u.high('FLASH')
        u.lcd_fault = fault
        u.light_log.clear()
        u.advance(u.delay)
        u.execute()
        assert u.light_log == ['R', '']*3
        assert not u.high('FLASH') and not u.read(CLOCK + 0x40c)
        masks = {0xe000e180, 0xe000e184}
        assert all(u.read(mask) == 0xffffffff for mask in masks)
    for register, state in ((LFCLKSTAT, 0x10000), (0x40000414, 1)):
        u = Watch(IMAGE.read_bytes())
        u.set(register, state)
        u.boot()
        assert u.light_log == ['R', '']*2 and not u.frames


def main():
    check_hours()
    print('Two hours at one wake a minute, with sensors asleep and the hourly rewrite.')
    check_keys()
    print('Light by double press, seconds page, setting the time and debouncing.')
    check_power()
    print('Charge display, and the power-off sequence at the low-battery cutoff.')
    check_faults()
    print('Missing parts marked. Display and clock faults blink red and stop.')


if __name__ == '__main__':
    main()
