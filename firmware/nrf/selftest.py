"""Run the board test's Thumb image with a scripted operator.

Once with a good board, then once for each kind of fault, which must fail the
test that looks for it and no other.
"""
from concurrent.futures import ProcessPoolExecutor
import os
import re
import struct

from machine import AUX, FIRMWARE, TICK, Machine

IMAGE = FIRMWARE / 'target/clock/selftest.bin'
SOURCE = (FIRMWARE / 'nrf/src/selftest.rs').read_text()
NAMES = re.findall(r'"([^"]+)"', re.search(r'NAMES: [^=]+= \[(.*?)\];', SOURCE, re.S)[1])
REPORT = 0x20000000
PASS, FAIL = 1, 2


class Operator(Machine):
    """Reads the screen, and answers what it asks."""

    def __init__(self, image, answers=()):
        super().__init__(image)
        self.read_cost = TICK
        self.answers = dict(answers)  # first words of a page: key mask
        self.pages = []
        self.polls = 0
        self.forgets_cable = False
        self.dip = ()  # first words of a page, or the combined frame, during which V3 dips
        self.com_period = 16_400
        self.together = []

    def receive(self, data):
        super().receive(data)
        self.polls = 0

    def page(self):
        return [self.text(4, 4 + 21*i, 2, 10) for i in range(6)]

    def sense(self, cpu, access, addr, size, value, bank):
        self.polls += 1
        if not self.high('IR_EN'):
            self.time += self.com_period // 8  # in half microseconds
        if self.polls == 4:
            self.pressed = 0
        elif self.polls in (12, 400):
            self.respond([line.replace('0', 'O') for line in self.page()])
        elif self.polls == 40:
            self.pressed = 0
        super().sense(cpu, access, addr, size, value, bank)

    def respond(self, lines):
        if not self.shown():
            return
        if not self.pages or self.pages[-1] != lines:
            self.pages.append(lines)
            if lines[1] == 'THEN BLUE?':
                return  # watch a few rounds first
        text = ' '.join(filter(None, lines))
        if self.dip and text.startswith(str(self.dip)):
            self.dip = ()
            self.fail_power()
        for start, mask in self.answers.items():
            if text.startswith(start):
                self.pressed = mask
                return
        for key in (1, 2, 3):
            if f'PRESS KEY{key}' in text:
                self.pressed = 1 << key-1
        if 'KEY1 = YES' in text or 'THEN KEY1' in text:
            self.pressed = 1
        if 'UNPLUG USB' in text:
            self.usb = text.startswith('ALL AT') and self.forgets_cable
        elif 'PLUG IN USB' in text:
            self.usb, self.stat = True, (True, False)

    def write(self, cpu, access, addr, size, value, data):
        super().write(cpu, access, addr, size, value, data)
        if addr == 0x40001000 and self.read(REPORT + 4) == 1:
            if self.dip == len(self.together):
                self.dip = ()
                self.fail_power()
            self.together.append((self.high('FLASH'), self.rgb(), self.running(0x4002d000),
                                  self.running(0x4001c000), self.high('IR_EN'),
                                  bool(self.read(0x4001d000))))

    def report(self):
        count = len(NAMES)
        words = struct.unpack(f'<{2 + count}I{count}i',
                              self.cpu.mem_read(REPORT, 4*(2 + 2*count)))
        assert words[0] == int.from_bytes(b'W1T1', 'little')
        return words[1], dict(zip(NAMES, words[2:2+count])), dict(zip(NAMES, words[2+count:]))


def run(name):
    missing, failures, answers, tweak = CASES[name]
    u = Operator(IMAGE.read_bytes(), answers)
    u.parts.missing = set(missing)
    tweak(u)
    u.boot()
    phase, outcomes, values = u.report()
    failed = {test for test, outcome in outcomes.items() if outcome != PASS}
    assert all(outcomes.values()) and phase == 2, (name, outcomes)
    assert failed == set(failures), (name, failed, values)
    # The summary says the same.
    shown = {}
    for i, test in enumerate(NAMES):
        x, y = 2 + 64*(i//9), 22 + 10*(i % 9)
        assert u.text(x + 8, y, 1, len(test)).replace('0', 'O') == test.replace('0', 'O')
        shown[test] = u.text(x, y, 1, 1)
    assert {test for test, mark in shown.items() if mark == '✗'} == failed
    assert u.text(4, 2, 2, 6) == ('FAILED' if failed else 'PASSED')
    assert not u.high('FLASH') and not u.rgb() and not u.high('IR_EN')
    if name == 'good board':
        good(u, values)
    if name == 'dead radio crystal':
        assert values['RADIO'] == 0 and not u.adverts
    return name, sorted(failed), values


def good(u, values):
    u.fail_power()  # asserts that the cutoff is armed
    assert values['GAUGE'] == values['ALL'] == 4000 and abs(values['CRYSTAL'] - 250_000) < 10
    assert abs(values['DISPLAY'] - 16_400) < 100
    assert values['AIR'] == 101_300 and values['FIELD'] == 45_000 and values['MOTION'] in range(597, 601)
    assert values['MIC'] >= 690 and values['KEYS'] == 7
    # Every load was on at the same time while the radio sent.
    assert len(u.together) == 300 and set(u.together) == {(True, 'RGB', True, True, True, True)}
    assert {(channel, offset) for channel, offset, _ in u.adverts} == {(37, 2), (38, 26), (39, 80)}
    assert all(packet.endswith(b'W1 TEST') for _, _, packet in u.adverts)
    assert {'R', 'G', 'B', 'RGB'} <= set(u.light_log)


def nothing(u):
    pass


def check_collapse():
    """A report that stops in the combined test marks a supply failure."""
    for reason, blamed in ((0, True), (4, False)):
        u = Operator(IMAGE.read_bytes())
        header = struct.pack('<2I', int.from_bytes(b'W1T1', 'little'), 1)
        u.cpu.mem_write(REPORT, header + bytes(8*len(NAMES) - 4) + (3300).to_bytes(4, 'little'))
        u.set(0x40000400, reason)
        u.boot()
        assert (u.page()[:2] == ['SUPPLY', 'FAILED']) == blamed
        phase, outcomes, values = u.report()
        assert phase == 2 and (outcomes['ALL'] == FAIL) == (values['ALL'] == 3300) == blamed


CASES = {
    'good board': ((), (), {}, nothing),
    'no gauge': ((0x36,), ('GAUGE', 'ALL'), {}, nothing),
    'no accelerometer': ((0x19,), ('MOTION', 'MOT INT', 'ALL'), {}, nothing),
    'no barometer': ((0x5c,), ('AIR', 'ALL'), {}, nothing),
    'no compass': ((0x1e,), ('FIELD', 'ALL'), {}, nothing),
    'no light sensor': ((0x10,), ('LIGHT', 'ALL'), {}, nothing),
    'weak accelerometer': ((), ('MOTION',), {}, lambda u: setattr(u.parts, 'push', 60)),
    'deaf microphone': ((), ('MIC', 'ALL'), {}, lambda u: setattr(u, 'hears', False)),
    'broken sounder': ((), ('SOUND', 'MIC', 'ALL'), {'CAN YOU': 4}, lambda u: setattr(u, 'hears', False)),
    'no infrared': ((), ('INFRARED',), {}, lambda u: setattr(u, 'reflect', False)),
    'shorted spare pins': ((), ('AUX',), {}, lambda u: setattr(u, 'short', AUX[1:3])),
    'slow crystal': ((), ('CRYSTAL',), {}, lambda u: setattr(u, 'crystal_error', 1500)),
    'lights and image wrong': ((), ('DISPLAY', 'FLASH', 'RGB', 'ALL'),
                               {'BLACK,': 4, '2 WHITE': 4, 'RED, GREEN': 4, 'SQUARES': 4}, nothing),
    'combined test on USB': ((), ('ALL',), {}, lambda u: setattr(u, 'forgets_cable', True)),
    'fast COM': ((), ('DISPLAY',), {}, lambda u: setattr(u, 'com_period', 15_200)),
    'dead radio crystal': ((), ('DISPLAY', 'RADIO', 'CRYSTAL', 'ALL'), {}, lambda u: setattr(u, 'hfxo', False)),
    'dip with the lights on': ((), (), {}, lambda u: setattr(u, 'dip', '2 WHITE')),
    'dip with every load on': ((), ('ALL',), {}, lambda u: setattr(u, 'dip', 50)),
    'dead key': ((), ('KEYS',), {'W1 TEST PRESS KEY2': 0}, nothing),
    'no charger': ((), ('USB',), {'CHARGER': 0}, nothing),
    'no answer': ((), ('RADIO',), {'PHONE SCAN': 0}, nothing),
}


def main():
    with ProcessPoolExecutor(min(len(CASES) + 1, os.cpu_count())) as pool:
        collapse = pool.submit(check_collapse)
        for name, failed, _ in pool.map(run, CASES):
            print(f'{name}: {", ".join(failed) or "all passed"}')
        collapse.result()
    print('A supply that fails under the combined load is reported at the next start.')


if __name__ == '__main__':
    main()
