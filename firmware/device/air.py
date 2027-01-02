"""Installed Cortex-M4 images and a simulated phone, joined at RADIO EasyDMA.

The central owns its event schedule, sequence numbers and application state.
Time is in half microseconds in Machine. Model packet airtime, bus traffic,
word writes and erases. No instruction timing, RF, analog or CPU scheduling.
"""
import struct
import tempfile
import uuid
from pathlib import Path

from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE

from installed import Installed, ERASED, load
from fixture import CLOCK, SEED, SECOND, VECTORS, challenge, frames, link_samples, package
from handoff import ACTIVATE_KEYS, CANCEL_KEYS, ERASEPAGE, RUNSTATUS
from machine import LFCLKSTAT, MASK, PPI, RADIO, RESETREAS, RTC, TWIM
from upload import SERVICE, NONCE, STATUS, WRITE, clock_frame

TIMER = 0x40008000
RESET = 0xe000ed0c
REQUEST = 0x4000051c
END, DISABLED, POINTER = RADIO + 0x10c, RADIO + 0x110, RADIO + 0x504
INTERVAL = 15000
SIZE = 256*1024
TIME = 0x2002fff0
LOCAL = 12*3600 + 34*60 + 30


def att(body):
    """One ATT request, followed by a poll for the response."""
    assert (yield (2, struct.pack('<HH', len(body), 4) + body)) == (1, b'')
    kind, packet = yield (1, b'')
    assert kind == 2 and struct.unpack('<HH', packet[:4]) == (len(packet)-4, 4)
    return packet[4:]


def phone(u, key, app, version, mode):
    """A central that discovers a service, reads it and writes a signed image."""
    for req, answer in [
        ('082000000000000000', '092000000000000000'),
        ('14fb004808fb004808', '15fb004808fb004808'),
    ]:
        assert (yield (3, bytes.fromhex(req))) == (1, b'')
        assert (yield (1, b'')) == (3, bytes.fromhex(answer))
    assert (yield from att(bytes.fromhex('020502'))) == bytes.fromhex('03f700')
    for lo, hi, value in [(1, 5, b'\x00\x18'), (6, 6, b'\x01\x18'), (7, 13, uuid.UUID(SERVICE).bytes[::-1])]:
        rsp = yield from att(struct.pack('<BHHH', 16, lo, 0xffff, 0x2800))
        assert rsp == struct.pack('<BBHH', 17, 4+len(value), lo, hi) + value
    for h, prop, char in [(8, 2, NONCE), (10, 2, STATUS), (12, 8, WRITE)]:
        rsp = yield from att(struct.pack('<BHHH', 8, h, 13, 0x2803))
        assert rsp == struct.pack('<BBHBH', 9, 21, h, prop, h+1) + uuid.UUID(char).bytes[::-1]
    status = yield from att(b'\x0a\x0b\0')
    assert status[:4] == b'\x0bW1\x01' and status[9:] == bytes(8)
    nonce = yield from att(b'\x0a\x09\0')
    assert nonce == b'\x0b' + challenge(u.stream)
    writes = None
    if u.phone_client:
        writes = u.phone_client(u.pixels, status[1:], nonce[1:], LOCAL, version, app)
    if mode in ('sync', 'time'):
        frame = clock_frame(nonce[1:], LOCAL, key)
        if writes is not None:
            assert writes[0] == frame
            frame = writes.pop(0)
        assert (yield from att(b'\x12\x0d\0' + frame)) == b'\x13'
        if mode == 'time':
            u.finished = True
            yield 3, b'\x02\x13'
            return
    wire = package(nonce[1:], chr(status[4]), version, app, key)
    if writes is not None:
        assert writes == list(frames(wire, 244)), 'Android and CLI writes differ'
    for index, frame in enumerate(writes if writes is not None else frames(wire, 244)):
        if index == 1:
            u.lose_ack = True
        result = yield from att(b'\x12\x0d\0' + frame)
        if mode == 'stranger' and index == 2:
            assert result == bytes.fromhex('01120d0080')
            u.finished = True
            yield 3, b'\x02\x13'
            return
        assert result == b'\x13', (index, result.hex())
        if index == 24 and mode == 'drop':
            u.finished = True
            yield None
            return
    receipt = yield from att(b'\x0a\x0b\0')
    assert receipt == status[:9] + struct.pack('<II', len(wire), 1)
    u.finished = True
    yield 3, b'\x02\x13'


class Wireless(Installed):
    def __init__(self, flash, index, enrolling=False):
        self.phone_client = None
        self.stream = link_samples(index)
        super().__init__(flash, rng=(SEED if enrolling else b'') + self.stream + link_samples(index+1))
        self.link_rng = not enrolling
        self.pending = None
        self.first = None
        self.event = self.rx = self.tx = 0
        self.lose_ack = self.finished = False
        self.missed = 0
        self.cpu.hook_add(UC_HOOK_MEM_WRITE, self.timer, begin=TIMER+64, end=TIMER+64)
        self.cpu.hook_add(UC_HOOK_MEM_READ, self.turn, begin=END, end=END)

    def ready(self, *args):
        if self.read(ERASEPAGE):
            self.time += 85000*2
        super().ready(*args)

    def timer(self, *_):
        # Advance through the busy wait up to the next receive window.
        self.time += 40
        if self.first is not None:
            self.time = max(self.time, 2*(self.first + self.event*INTERVAL - 450))
        self.set(TIMER+0x540, self.time//2)

    def packet(self):
        a = self.read(POINTER)
        return bytes(self.cpu.mem_read(a, 2+self.cpu.mem_read(a+1, 1)[0]))

    def deliver(self, p, good=True):
        assert self.read(PPI+0x540) == END and self.read(PPI+0x544) == TIMER+0x44
        assert self.read(PPI+0x504) & 64
        self.time += (len(p)+8)*16
        self.cpu.mem_write(self.read(POINTER), p)
        self.set(RADIO+0x400, int(good))
        self.set(TIMER+0x544, self.time//2)
        self.set(END, 1)
        self.set(DISABLED, 1)

    def turn(self, *_):
        if self.pending:
            self.time += 300
            self.deliver(self.pending)
            self.pending = None
            self.first = self.time//2+1750

    def connect(self):
        assert self.read(TIMER) == 1 and self.read(TIMER+0x504) == 0
        assert self.read(TIMER+0x508) == 3 and self.read(TIMER+0x510) == 4
        assert self.read(RADIO+0x518) == 0x20300ff
        assert self.read(RADIO+0x534) == 0x103 and self.read(RADIO+0x538) == 0x65b
        assert self.read(LFCLKSTAT) == self.read(0x4000040c) == 0x10001
        assert self.read(RADIO+0x510) == 3 and self.read(RADIO+0x544) == 150
        assert self.read(RADIO+0x200) == 11 and self.read(RADIO+0x554) == 37
        assert self.read(RADIO+0x51c) == 0x89bed600 and self.read(RADIO+0x524) == 0x8e
        assert self.read(RADIO+0x53c) == 0x555555 and self.read(RADIO+0x508) == 2
        adv = self.packet()
        assert adv[:2] == b'\x40\x1f' and adv[13:29] == uuid.UUID(SERVICE).bytes[::-1]
        self.time += (len(adv)+8)*16
        self.set(DISABLED, 1)
        self.set(END, 1)
        self.pending = (b'\x85\x22PHONE!' + adv[2:8] + bytes.fromhex('cbfea912feca01')
                        + struct.pack('<BHHHH', 1, 0, 12, 0, 200) + bytes.fromhex('ffffffff1f0b'))

    def send(self):
        assert self.read(RADIO+0x200) == 7
        assert self.read(RADIO+0x51c) == 0xa9fecb00 and self.read(RADIO+0x524) == 0x12
        assert self.read(RADIO+0x53c) == 0x1cafe
        anchor = self.first + self.event*INTERVAL
        # An erase can hide several events. The central keeps hopping too.
        # A receiver that starts just after an anchor hears nothing of that event.
        while anchor < self.time//2:
            late = self.read(RADIO+0x554) == (self.event+1)*11 % 37
            self.missed += 1
            self.event += 1
            if late:
                assert self.time//2-anchor < 900
                return
            anchor += INTERVAL
        ch = (self.event+1)*11 % 37
        assert self.read(RADIO+0x554) == ch, (ch, self.read(RADIO+0x554), self.event)
        assert self.read(RADIO+0x508) == 4+2*ch+2*(ch >= 11)
        assert 130 <= anchor-self.time//2 <= 900, (self.event, anchor-self.time//2)
        self.time = 2*anchor
        self.event += 1
        if self.outgoing is None:
            return  # silence through supervision timeout
        kind, payload = self.outgoing
        if self.event == 1:
            # A bad CRC must not advance SN or reach the ATT consumer.
            self.set(RADIO+0x550, 9)
            self.deliver(b'\x03\x02\x02\x13', False)
            return
        self.deliver(bytes([kind | self.tx << 3 | self.rx << 2, len(payload)]) + payload)

    def reply(self, addr):
        p = bytes(self.cpu.mem_read(addr, 2+self.cpu.mem_read(addr+1, 1)[0]))
        assert p[0] >> 2 & 1 != self.tx and p[0] >> 3 & 1 == self.rx
        self.time += 300 + (len(p)+8)*16
        self.set(DISABLED, 1)
        if self.lose_ack:
            self.lose_ack = False
            return
        self.tx ^= 1
        self.rx ^= 1
        if self.finished:
            return
        self.outgoing = self.central.send((p[0] & 3, p[2:]))

    def write(self, cpu, access, addr, size, value, data):
        if addr == RADIO:
            self.connect()
        elif addr == RADIO+4:
            self.send()
        elif addr == RADIO+16:
            self.set(DISABLED, 1)
            self.set(RADIO+0x550, 0)
        elif addr == POINTER and self.first is not None and self.read(END):
            self.reply(value)
        else:
            if addr < 0x100000:
                self.time += 100  # 50 us per programmed word
            if addr == TWIM+8:
                self.time += 1000  # 500 us at 100 kHz
            super().write(cpu, access, addr, size, value, data)

    def run_link(self, key, app, version=1, mode='full'):
        self.link_rng = True
        self.central = phone(self, key, app, version, mode)
        self.outgoing = next(self.central)
        start = self.time
        for _ in range(3):
            delay = (self.read(RTC+0x540)-self.now()) & MASK
            assert 0 < delay < 128
            self.advance(delay)
            self.execute()
            if self.finished:
                break
        assert self.finished and self.event > 20
        assert self.read(RESET) == (0x05fa0004 if mode in ('full', 'sync', 'time') else 0)
        return (self.time-start)/2e6


def image(u):
    return bytes(u.cpu.mem_read(0, 0x100000))


def reboot(previous, cause, index=None, *, no_gauge=False):
    flash = image(previous)
    u = Installed(flash) if index is None else Wireless(flash, index)
    if no_gauge:
        u.usb = True
        u.parts.missing = {0x36}
    u.set(RESETREAS, cause)
    u.set(REQUEST, previous.read(REQUEST))
    u.cpu.mem_write(TIME, bytes(previous.cpu.mem_read(TIME, 16)))
    u.expected_time = previous.read(TIME)
    u.start()
    return u


def healthy(trial, *, fault=False):
    assert trial.read(RUNSTATUS) and not trial.read(TIME+12)
    start = trial.now()
    initial = trial.read(TIME)
    while True:
        delay = (trial.read(RTC+0x540)-trial.now()) & MASK
        assert 0 < delay <= 128
        if trial.now() - start + delay >= 4*128:
            break
        trial.advance(delay)
        trial.execute()
        if trial.now() - start < 3*128 - 2 or fault:
            assert not trial.read(TIME+12)
    if fault:
        assert reboot(trial, 2).entered == VECTORS['a']
        return
    assert 3*128 <= trial.read(TIME) - initial <= 4*128
    assert trial.read(TIME+12) and trial.read(TIME+8) == trial.entered
    running = reboot(trial, 2)
    assert running.entered == trial.entered and not running.read(RUNSTATUS)
    assert not running.read(TIME+12)
    return running


def check_radio(phone_client=None):
    blank, _ = load('w1-loader-install', ERASED)
    watch = Wireless(blank, 1, enrolling=True)
    owned = watch.start(ACTIVATE_KEYS)
    key = watch.scan().encode()
    assert key == b'w1d:' + SEED.hex().encode()
    if phone_client:
        watch.phone_client = phone_client
        watch.pixels = bytes(0 if watch.pixel(x, y) else 255 for y in range(128) for x in range(128))
    watch.pressed = 4  # dismiss QR
    with tempfile.TemporaryDirectory() as tmp:
        app = Path(tmp)/'clock.bin'
        payload = (CLOCK/'a.bin').read_bytes()
        app.write_bytes(payload + (bytes(range(256))*1024)[len(payload):])
        elapsed = watch.run_link(key, app, mode='sync')
        assert watch.blank_glass()
        assert elapsed <= 60 and watch.missed >= 64
        assert image(watch)[0x40200:0x40200+SIZE] == app.read_bytes()
        print(f'Installed HEX, QR to receipt, 256 KiB in {elapsed:.3f} simulated s '
              f'({256/elapsed:.2f} KiB/s), {watch.missed} skipped events.')
        trial = reboot(watch, 4)
        assert trial.entered == VECTORS['a'] and trial.big() == '12:35'
        running = healthy(trial)
        stable = image(running)
        assert running.big() == '12:35'
        print('Signed 12:34:30 advanced through upload. Clock showed 12:35 before and after confirmation.')
        stranger = Wireless(owned, 2)
        stranger.start(CANCEL_KEYS)
        stranger.run_link(b'w1d:' + SECOND.hex().encode(), app, mode='stranger')
        assert image(stranger) == owned and not stranger.pages
        assert 8*128 < (stranger.read(RTC+0x540)-stranger.now()) & MASK <= 10*128
        # Same loader boot, new link, new RNG block after the cooldown.
        stranger.advance((stranger.read(RTC+0x540)-stranger.now()) & MASK)
        stranger.first = None
        stranger.event = stranger.tx = stranger.rx = 0
        stranger.finished = False
        stranger.stream = link_samples(3)
        stranger.execute()
        stranger.run_link(key, CLOCK/'a.bin')
        # Update the newly confirmed clock without another time command.
        assert running.entered == VECTORS['a']
        running.tap('KEY2').tap('KEY2').press(4).press(6).press(4)
        assert running.big() == '12:36'  # the KEY3 press in Set increments minutes
        running.pressed = 0
        running.settle().advance(1)
        running.pressed = 4
        running.settle().press(0)
        assert not running.read(RESET), 'holding KEY3 out of Set is not a new press'
        running.pressed = 4
        running.execute()
        running.advance(5)
        running.execute()
        assert running.read(RESET) == 0x05fa0004 and running.read(REQUEST) == 0xb1
        lost = reboot(running, 4, 3)
        assert not lost.read(REQUEST)
        lost.run_link(key, CLOCK/'b.bin', 2, 'drop')
        assert lost.pages and image(lost)[0xe0000:] == stable[0xe0000:]
        old = reboot(lost, 4)
        assert old.entered == VECTORS['a'] and old.big() == '12:36'
        complete = reboot(running, 4, 6)
        complete.run_link(key, CLOCK/'b.bin', 2)
        updated = reboot(complete, 4)
        assert updated.entered == VECTORS['b'] and updated.big() == '12:36'
        for cause in (6, 10):
            rollback = reboot(updated, cause)
            assert rollback.entered == VECTORS['a'] and rollback.big() == '12:36'
        healthy(reboot(complete, 4, no_gauge=True), fault=True)
        assert healthy(updated).big() == '12:36'
        assert reboot(updated, 4).entered == VECTORS['a']  # report without DOG
        retry = Wireless(image(lost), 4)
        retry.start(CANCEL_KEYS)
        retry.run_link(key, CLOCK/'b.bin', 2, 'sync')
        new = reboot(retry, 4)
        assert new.entered == VECTORS['b'] and new.big() == '12:34'
        crashed = reboot(new, 2)  # reset before progress, no report
        assert crashed.entered == VECTORS['a'] and crashed.big() == '12:34'
        confirmed = healthy(new)
        assert confirmed.entered == VECTORS['b'] and confirmed.big() == '12:34'
        sync = Wireless(image(confirmed), 5)
        sync.start(CANCEL_KEYS)
        sync.run_link(key, None, mode='time')
        assert not sync.pages and reboot(sync, 4).big() == '12:34'
        print('Stranger refused before erase. KEY3 upload dropped, A booted, recovery retry booted B.')


if __name__ == '__main__':
    check_radio()
