"""Review one synchronized, lightly loaded USB cutoff trace offline.

CSV header: time_us,VBUS_V,VSAFE_V,VIN5_V,clipped
Use raw samples, VIN5 at U4.15. Set clipped to 1 on overload of any
channel, 0 only if known clear. Normalize one sample to exactly 0 us.
For source, mark the last driven sample before generator removal. For u3,
mark loss of drive independently established e.g. from U3 output current.
Rail voltages alone cannot establish isolation. Do not resample or smooth.

Alternatively use --pin for a separate two-sided transient screen at one
physical pin. Header time_us,U17.6_V,clipped for example. Center on a
falling event. This is independent of the cutoff test.

For cutoff require 5 us of steady baseline, a single resolved rise and at
least 250 us after cutoff including a settled final 50 us. Use uniform
sampling at 100 MS/s or faster. These are trace selection rules, not
instructions for applying faults. Exit 0 covers this trace only, 1 means
insufficient voltage margin, 2 means invalid or incomplete evidence.
"""
import argparse
import csv
from decimal import Decimal
import json
from math import isfinite
import sys


HEADER = 'time_us,VBUS_V,VSAFE_V,VIN5_V,clipped'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_trace(lines, header, rails, error_mv, unseen_mv):
    """Both uncertainty terms are positive absolute bounds, added linearly."""
    require(all(isfinite(v) and v > 0 for v in (error_mv, unseen_mv)),
            'supply finite positive measurement and unseen peak bounds in mV')
    low, high = rails
    require(isfinite(low) and isfinite(high) and low < high, 'invalid scope rails, give low then high')
    margin = (error_mv+unseen_mv)/1000
    rows = csv.reader(lines, strict=True)
    fields = header.split(',')
    require(next(rows, None) == fields, f'expected header {header}')
    samples = []
    for n, row in enumerate(rows, 2):
        require(len(row) == len(fields), f'row {n}: expected {len(fields)} fields')
        require(row[-1] == '0', f'row {n}: clipped or unknown overload status')
        try:
            t, *values = map(float, row[:-1])
        except ValueError:
            raise ValueError(f'row {n}: missing or invalid time or voltage') from None
        require(isfinite(t), f'row {n}: non-finite time')
        for name, v in zip(fields[1:-1], values):
            require(isfinite(v), f'row {n}: non-finite {name}')
            require(low+margin < v < high-margin, f'row {n}: {name} too close to or beyond scope rails')
        samples.append((t, *values))

    require(len(samples) >= 3, 'empty or incomplete capture')
    time = [row[0] for row in samples]
    steps = [b-a for a, b in zip(time, time[1:])]
    require(min(steps) > 0, 'time must increase strictly')
    require(max(steps) <= .010000001, 'gap or undersampling, require at least 100 MS/s')
    require(max(steps) <= 1.05*min(steps), 'sample cadence varies by over 5%, check for missing rows')
    return samples, max(steps)


# Probe VSAFE at *both* devices. U3's sub-microsecond exception does
# not apply to U17. U3's own upper limit also depends on its input.
PINS = {'U3.6': 'VSAFE', 'U17.6': 'VSAFE', 'U17.4': 'VSAFE', 'U17.1': 'VLIM', 'U4.15': 'VIN5'}


def interruption(lines, pin, rails, error_mv, unseen_mv):
    """Screen a previously captured local falling edge, including ringing."""
    require(pin in PINS, 'unknown probe point')
    data, step = read_trace(lines, f'time_us,{pin}_V,clipped', rails, error_mv, unseen_mv)
    time, volts = zip(*data)
    require(0 in time and time[0] <= -5 and time[-1] >= 250, 'center on interruption with full record')
    k = time.index(0)
    delta = (Decimal(str(error_mv))+Decimal(str(unseen_mv)))/1000
    lo, hi = min(volts), max(volts)
    lower, upper = Decimal(str(lo))-delta, Decimal(str(hi))+delta
    # Treat the branch conservatively even on the switch side of the
    # trace. These are screening thresholds, not operating permissions.
    target = Decimal('5.45' if pin=='U4.15' else '6.50')
    resolved = (max(volts[:k])-min(volts[:k]) <= .050 and
                min(volts[:k]) > min(volts[k:])+.05+2*error_mv/1000)
    return dict(scope='One pin and one falling event only. Review all other pins separately.',
                pin=pin, net=PINS[pin], samples=len(data), max_step_ns=round(1000*step, 6),
                rails_V=rails, error_mV=error_mv, unseen_mV=unseen_mv,
                minimum_V=lo, minimum_us=time[volts.index(lo)], lower_V=float(lower),
                maximum_V=hi, maximum_us=time[volts.index(hi)], upper_V=float(upper),
                targets_V=[-.25, float(target)], resolved_fall=resolved,
                inside_window=lower > Decimal('-.25') and upper < target)


def review(lines, cutoff, rails, error_mv, unseen_mv):
    require(cutoff in ('source', 'u3'), 'select source or u3 cutoff')
    samples, step = read_trace(lines, HEADER, rails, error_mv, unseen_mv)
    time, bus, safe, pin = zip(*samples)
    require(0 in time, 'mark the last driven sample at exactly time_us=0')
    k = time.index(0)
    require(0 < k < len(samples)-1, 'need data before and after cutoff')

    def peak_info(a, b):
        i = max(range(a, b), key=pin.__getitem__)
        # Decimal comparison preserves strict rejection at either limit.
        upper = Decimal(str(pin[i])) + (Decimal(str(error_mv))+Decimal(str(unseen_mv)))/1000
        return dict(sample_V=pin[i], time_us=time[i], upper_V=float(upper),
                    below_target=upper < Decimal('5.45'), below_absolute=upper < Decimal('5.50'))

    result = dict(scope='Single capture only. Hardware qualification remains open.',
                  cutoff=cutoff, samples=len(samples), max_step_ns=round(1000*step, 6),
                  post_us=time[-1], rails_V=rails, error_mV=error_mv, unseen_mV=unseen_mv,
                  target_V=5.45, absolute_V=5.50, through_cutoff=peak_info(0, k+1),
                  after_cutoff=peak_info(k+1, len(samples)), overall=peak_info(0, len(samples)))
    # Retain observed peaks on a well-formed trace even when the event
    # itself cannot be used as evidence (e.g. a second pulse or short tail).
    try:
        onset = check_event(samples, time, bus, safe, pin, k, cutoff, error_mv)
    except ValueError as exc:
        raise RejectedEvent(str(exc), result) from exc
    result['resolved_input_us'] = time[onset]
    return result


class RejectedEvent(ValueError):
    def __init__(self, reason, result):
        super().__init__(reason)
        self.observed = dict(accepted=False, reason=reason, **result)


def check_event(samples, time, bus, safe, pin, k, cutoff, error_mv):
    require(time[0] < -5 and time[-1] >= 250, 'need 5 us baseline and 250 us post-cutoff')
    start = next(i for i, t in enumerate(time) if t >= time[0]+5)
    end = next(i for i, t in enumerate(time) if t >= time[-1]-50)
    # Reject partially attached, loaded or mismatched probes at the start.
    initial = [channel[:start] for channel in (bus, safe, pin)]
    floor, ceiling = min(map(min, initial)), max(map(max, initial))
    require(4.75 <= floor <= ceiling <= 5.42 and ceiling-floor <= .050 and
            all(max(v)-min(v) <= .020 for v in initial), 'bad baseline, need stable matched 5 V rails')
    swing = .050 + 2*error_mv/1000
    for name, v in (('VBUS', bus), ('VSAFE', safe)):
        require(time[k-1]-time[start] >= .1 and min(v[k-2:k+1]) > ceiling+swing,
                f'no resolved {name} rise at cutoff, check trigger and baseline')
        peak = floor
        for x in v[start:k+1]:
            peak = max(peak, x)
            require(peak-x <= .050, f'{name} fell before marker, check timing or multiple events')
    # A retained VSAFE reservoir may feed VIN5 even as VSAFE falls.
    require(max(s for t, _, s, _ in samples[k:] if t >= 50) < safe[k]-swing,
            'no clear VSAFE decay by 50 us after cutoff')

    def check_decay(v, name):
        bottom = v[k]
        for x in v[k+1:]:
            bottom = min(bottom, x)
            require(x-bottom <= .050, f'{name} rose again, check cutoff timing or retries')

    check_decay(safe, 'VSAFE')
    if cutoff == 'source':
        check_decay(bus, 'VBUS')
        require(all(b < bus[k]-swing and (b < .5 or b+swing < s)
                    for t, b, s, _ in samples[k:] if t >= 1),
                'source removal unclear, VBUS must drop within 1 us and stay below VSAFE or off')
    else:
        require(min(bus[k:]) > 5.412+error_mv/1000 and min(bus[k:])-max(safe[end:]) > swing,
                'U3 cutoff unclear, VBUS must stay high and separate from falling VSAFE')
    for name, v in (('VBUS', bus), ('VSAFE', safe), ('VIN5', pin)):
        tail = v[end:]
        w = len(tail)//5
        require(max(tail)-min(tail) <= .020 and abs(sum(tail[:w])-sum(tail[-w:]))/w <= .002,
                f'{name} not settled in final 50 us, capture longer')
    require(max(safe[end:])-min(pin[end:]) <= .025,
            'VSAFE still above VIN5, capture the remaining charge transfer')

    # This is a light-load test. A flat or disconnected VIN5 channel
    # and an input collapse cannot substantiate charge sharing.
    # Both upstream rises must be resolved before (or on the same sample
    # as) the pin response. Do not credit a pre-trigger jump that then
    # stays flat. Include the entire quiet interval in the reference.
    resolution = 2*error_mv/1000
    bus_start, safe_start = (max(v)+resolution for v in initial[:2])
    onset = next(i for i in range(start, k+1) if bus[i]>bus_start and safe[i]>safe_start)
    before = pin[:onset]
    require(max(before)-min(before) <= .020, 'VIN5 moved before the resolved input rise')
    require(min(pin) >= floor-.05 and max(pin[onset:]) > max(before)+resolution,
            'need a resolved VIN5 response without rail collapse')
    return onset



def self_test():
    """Synthetic traces test the reviewer only. No device model or bench data."""
    def trace(source=False, peak=5.31, rise_v=.8, fall_v=.5, shift=0):
        yield HEADER
        for i in range(-700, 25001):
            rise = min(1, max(0, (i+90)/60))
            fall = min(1, max(0, i/5000))
            bus = 5+rise
            if source and i > 0:
                bus = .2
            safe = 5+rise_v*rise-fall_v*fall
            bump = max(0, 1-abs(i-5000)/1000)
            pin = 5+.02*rise+.28*fall+(peak-5.30)*bump
            yield f'{(i+shift)/100},{bus:.6f},{safe:.6f},{pin:.6f},0'

    def check(data, mode='u3', rails=(-1, 8), error=5, unseen=5):
        return review(data, mode, rails, error, unseen)

    good = list(trace())
    require(check(good)['overall']['below_target'], 'synthetic baseline failed')
    removed = list(trace(True))
    require(check(removed, 'source')['overall']['below_target'], 'source mode failed')
    early = check(good[:701]+['0,6,5.8,5.49,0']+good[702:])
    require(early['after_cutoff']['below_target'] and not early['overall']['below_absolute'],
            'missed voltage risk at cutoff')
    for v, absolute in ((5.44, True), (5.49, False), (5.51, False)):
        result = check(trace(peak=v))
        require(result['through_cutoff']['below_target'] and not result['overall']['below_target']
                and result['after_cutoff']['below_absolute'] == absolute, 'missed delayed voltage risk')

    def reject(reason, data, **kwargs):
        try:
            check(data, **kwargs)
        except ValueError as exc:
            require(reason in str(exc), f'unexpected rejection: {exc}')
            return
        raise ValueError(f'missed invalid synthetic capture: {reason}')

    reject('header', good[1:])
    reject('5 fields', good[:-1]+['250,6,5,5'])
    reject('non-finite', good[:-1]+['250,6,5,nan,0'])
    reject('clipped', good[:-1]+['250,6,5,5,1'])
    reject('rails', good, rails=(6, 4))
    reject('scope rails', good, rails=(0, 6))
    reject('select source', good, mode='bad')
    reject('positive', good, error=0)
    reject('positive', good, error=float('nan'))
    reject('positive', good, unseen=float('inf'))
    reject('undersampling', good[:1]+good[1::2])
    reject('gap', good[:700]+good[701:])
    reject('increase', good[:700]+good[699:])
    reject('post-cutoff', good[:-1])
    reject('baseline', [good[0], '-7,5,5,4,0']+good[2:])
    reject('exactly time_us=0', trace(shift=.5))
    reject('no resolved VSAFE', trace(rise_v=0))
    reject('no clear VSAFE', trace(fall_v=0))
    reject('no resolved VBUS', trace(shift=100))
    reject('source removal', good, mode='source')
    reject('VBUS rose again', removed[:-1]+['250,5,5.3,5.3,0'], mode='source')
    reject('U3 cutoff', trace(True))
    reject('not settled', good[:-1]+['250,6,5.3,5.4,0'])
    reject('VIN5 response', good[:701]+['0,6,5.8,0,0']+good[702:])
    reject('VIN5 response', (','.join(row.split(',')[:3]+['5','0']) if i else row
                             for i,row in enumerate(trace(fall_v=.8))), mode='u3')

    def premature(step, data=good):
        yield HEADER
        for row in list(data)[1:]:
            t, bus, safe, _, flag = row.split(',')
            yield ','.join((t, bus, safe, str(5 if float(t)<-1.5 else 5+step), flag))

    reject('VIN5 moved before', premature(.30))
    reject('VIN5 response', premature(.015, trace(fall_v=.785)))
    require(check(good)['resolved_input_us'] == -.89, 'input marker mismatch')
    reject('before and after', [HEADER]+good[701:])
    reject('before and after', good[:702])
    try:
        check(good[:-1]+['250,6,5.3,5.51,0'])
    except RejectedEvent as exc:
        obs = exc.observed
        require('not settled' in str(exc) and not obs['accepted']
                and not obs['overall']['below_absolute'] and obs['after_cutoff']['time_us']==250,
                'lost overvoltage evidence on unsettled trace')
    else:
        raise ValueError('settling failure accepted')

    def edge(point, low=0, high=5, label=None, clipped=0):
        yield f'time_us,{label or point}_V,clipped'
        for i in range(-500, 25001):
            v = high if i<0 else low if i==1 else 0
            yield f'{i/100},{v},{clipped if i==1 else 0}'

    def screen(point, **kwargs):
        return interruption(edge(point, **kwargs), point, (-1,8), 5, 5)

    for point in PINS:
        nominal = screen(point, low=-.239)
        require(nominal['inside_window'] and nominal['resolved_fall'], 'false interruption alarm')
        spike = screen(point, low=-.24)
        require(not spike['inside_window'] and spike['minimum_us']==.01, 'missed negative guard')
        require(not screen(point, low=-.7)['inside_window'], 'accepted negative pulse')
        require(not screen(point, high=5.44 if point=='U4.15' else 6.49)['inside_window'],
                'missed positive guard')
    require(not screen('U17.6', high=.01)['resolved_fall'], 'flat event')
    for bad in (dict(label='U3.6'), dict(clipped=1)):
        try:
            screen('U17.6', **bad)
        except ValueError:
            continue
        raise ValueError('accepted wrong probe or clipped trace')

    # Sample the documented no-load charge-sharing example independently
    # of its analytic solution. 10 ns steps, ideal U3 drive and cutoff.
    from input_power import pulse_response
    base, r, esr, cs = 5.411013, 3.942, .045, 1.72

    def sharing(c13):
        yield HEADER
        slow = fast = base
        for i in range(-700, 25001):
            if -120 <= i < 0:
                fast = 6.5
            amps = (fast-slow)/(r+esr)
            bus = 6.5 if i >= -120 else base
            yield f'{i/100},{bus},{fast},{slow+amps*esr},0'
            if i >= 0:
                fast -= amps*.01/cs
            slow += amps*.01/c13

    for c13 in (22, 30.08, 47, 76.14):
        model = pulse_response(base, 6.5, 1.2, r, esr, c13, cs)
        result = check(sharing(c13))
        pre, post = result['through_cutoff'], result['after_cutoff']
        require(abs(pre['sample_V']-model['pin_at_cutoff_V']) < .00001 and
                abs(post['sample_V']-model['equilibrium_V']) < .00001 and
                pre['below_target'] and post['below_target'] == (c13 == 76.14) and
                post['below_absolute'] != model['reaches_abs_max'], 'USB model mismatch')
    print('Synthetic USB capture checks passed. No hardware evidence.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', nargs='?')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--cutoff', choices=['source', 'u3'])
    mode.add_argument('--pin', choices=tuple(PINS), help='review one local interruption capture')
    parser.add_argument('--rails-v', type=float, nargs=2, metavar=('LOW', 'HIGH'),
                        help='common usable voltage range of recorded channels')
    parser.add_argument('--error-mv', type=float, help='positive calibrated probe and scope error bound')
    parser.add_argument('--unseen-mv', type=float, help='positive allowance for bandwidth and intersample peaks')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    required = (args.csv, args.cutoff or args.pin, args.rails_v, args.error_mv, args.unseen_mv)
    if args.self_test:
        if any(x is not None for x in required):
            parser.error('run --self-test alone')
        self_test()
        return 0
    if None in required:
        parser.error('supply CSV, --cutoff or --pin, --rails-v, --error-mv and --unseen-mv')
    try:
        with open(args.csv, encoding='utf-8-sig', newline='') as stream:
            analyze = interruption if args.pin else review
            result = analyze(stream, *required[1:])
        print(json.dumps(result, indent=2, allow_nan=False))
        if args.pin:
            if not result['resolved_fall']:
                return 2
            return 0 if result['inside_window'] else 1
        return 0 if result['overall']['below_target'] else 1
    except RejectedEvent as exc:
        print(json.dumps(exc.observed, indent=2, allow_nan=False))
        print(f'Invalid event: {exc}', file=sys.stderr)
        return 2
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
