"""Run the release images as a probe would leave them on a board."""
from fixture import CLOCK, SECOND, SEED, VECTORS, blank, link_samples, update
from handoff import ACTIVATE_KEYS, WIPE_KEYS, Board
from installed import ERASED, Installed, load
from machine import MINUTE, PINS, RESETREAS


def check_install():
    flash, uicr = load('w1-loader-install', ERASED)
    expected = bytearray(b'\xff'*0x1000)
    # From the product specification, as is every other literal here: reset
    # pad twice, APPROTECT, NFC pads as GPIO, and breakpoint unit off.
    for at, value in ((0x200, PINS['RESET'].psel), (0x204, PINS['RESET'].psel),
                      (0x208, 0xffffff5a), (0x20c, 0xfffffffe), (0x210, 0xffff00ff)):
        expected[at:at+4] = value.to_bytes(4, 'little')
    assert uicr == expected
    assert Installed(flash).start() == flash, 'no owner without the gesture'
    u = Installed(flash, rng=SEED)
    owned = u.start(ACTIVATE_KEYS)
    assert u.scan() == 'w1d:' + SEED.hex()
    u = Installed(owned)
    assert u.start() == owned and not u.transfers, 'the code never returns'
    u = Installed(owned, rng=SECOND)
    wiped = u.start(WIPE_KEYS)
    assert wiped != owned and u.scan() == 'w1d:' + SECOND.hex()


def check_supply():
    """A flat pack blocks flash writes unless USB power is present."""
    flash, _ = load('w1-loader-install', ERASED)
    for millivolts, usb, missing, allowed in [
        (3300, False, False, True), (3299, False, False, False), (3299, True, False, True),
        (4000, False, True, False), (4000, True, True, True),
    ]:
        u = Installed(flash, rng=SEED)
        u.parts.words[0x36][2] = -(-millivolts*64 // 5)
        u.usb = usb
        u.parts.missing = {0x36} if missing else set()
        assert (u.start(ACTIVATE_KEYS) != flash) == allowed, (millivolts, usb, missing)
        if not allowed:
            assert u.off_for_usb()
    # A pack that runs flat while the code shows takes the display down too.
    u = Installed(flash, rng=SEED)
    u.start(ACTIVATE_KEYS)
    assert u.high('LCD_DISP') and not u.off
    u.parts.words[0x36][2] = 0x9f00
    u.advance(60*MINUTE)
    u.execute()
    assert u.off_for_usb()


def repaired():
    """Repair keeps the owner and the installed app."""
    enrolled = Board(blank(), rng=SEED).reset(keys=ACTIVATE_KEYS)
    u = Board(enrolled)
    staged = u.reset(2, update('a', 1, 2), link_samples(2))
    confirmed = Board(staged).reset(5, confirmation=(VECTORS['a'], 1))
    damaged = bytes(0x10000) + confirmed[0x10000:]
    flash, uicr = load('w1-loader-repair', damaged)
    assert uicr == b'\xff'*0x1000 and flash[0x40000:] == confirmed[0x40000:]
    return flash


def check_repair():
    flash = repaired()
    u = Installed(flash)
    u.parts.words[0x36][2] = 0x9f00
    assert u.start() == flash and u.off_for_usb() and not u.entered
    u = Installed(flash)
    u.parts.words[0x36][2] = 0x9f00
    u.usb = True
    u.set(RESETREAS, 1 << 16)  # woken from System OFF by the USB line
    u.start()
    assert u.entered == VECTORS['a'] and u.big() == '00:00'
    return flash


def main():
    for name, image in (('w1-selftest', 'selftest'), ('w1-clock', 'standalone')):
        flash, uicr = load(name, ERASED)
        assert flash.rstrip(b'\xff') == (CLOCK / f'{image}.bin').read_bytes().rstrip(b'\xff')
        assert uicr[0x210:] == b'\xff'*0xdf0 and uicr[:0x210] == load('w1-loader-install', ERASED)[1][:0x210]
    check_install()
    print('A blank board installs, enrolls with the gesture, hides its code and wipes.')
    check_supply()
    print('A flat pack or a silent gauge blocks enrollment until USB power arrives.')
    stable = check_repair()
    print('Repairing a damaged loader kept the owner and the confirmed app.')
    from air import check_radio
    check_radio(stable)


if __name__ == '__main__':
    main()
