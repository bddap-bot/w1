"""Review J2 input current offline. See power.md for selection and limits.

Header time_us,J2_A,clipped. Positive current flows into W1. Center the
record at contact, using the independent attach marker. This deliberately
conservative engineering screen is separate from the official USBET test.
"""
import argparse
import csv
import json
from math import fsum, isclose
import sys

from scope import capture_record, read_trace, require


HEADER = 'time_us,J2_A,clipped'
THRESHOLD = .100
TARGET_UC = 40  # project guard, not a USB-IF compliance threshold


def regions(data, allowance):
    """Use the higher endpoint plus allowance on every sample interval.

    An interval counts towards separation only when its entire envelope
    is strictly below 100 mA. Exact threshold contributes no excess but
    interrupts the quiet time. Include the interval leading into t = 0.
    """
    start = last = None
    charge = []
    out = []

    def finish():
        out.append(dict(start_us=start, end_us=last, excess_uC=fsum(charge)))

    for (t, a), (u, b) in zip(data, data[1:]):
        if u < 0:
            continue
        high = max(a, b) + allowance
        if high < THRESHOLD:
            if start is not None and u-last >= 100:
                finish()
                start = None
                charge.clear()
            continue
        if high > THRESHOLD:
            if start is None:
                start = t
            charge.append((u-t)*(high-THRESHOLD))
        if start is not None:
            last = u
    require(start is None, 'need at least 100 µs below threshold after last region')
    return out


def review(lines, rails, error_ma, unseen_ma):
    data, step = read_trace(lines, HEADER, rails, error_ma, unseen_ma, max_step_us=1.)
    margin = (error_ma+unseen_ma)/1000
    require(margin < THRESHOLD, 'uncertainty too large to resolve inrush')
    require(data[0][0] <= -100 and any(t == 0 for t, _ in data),
            'need 100 µs pretrigger and one sample at attach')
    require(all(abs(a) <= error_ma/1000 and abs(a)+margin < THRESHOLD
                for t, a in data if t < 0), 'check current zero and attach marker')
    require(max(a for _, a in data) > margin, 'no resolved current, verify attach and probe')
    nominal = regions(data, 0.)
    guarded = regions(data, margin)
    # Require 100 ms after the first high sample, not merely after the
    # preceding endpoint that begins its integration interval.
    first = max(next((t for t, a in data if a+delta > THRESHOLD), 0.)
                for delta in (0., margin))
    require(data[-1][0] >= first+100000, 'need 100 ms after attach and first event')
    worst = max((r['excess_uC'] for r in guarded), default=0.)
    # Fail closed at the charge boundary, including floating point ties.
    below = worst < TARGET_UC and not isclose(worst, TARGET_UC, abs_tol=1e-9)
    return dict(samples=len(data), maximum_step_us=step, measured_peak_A=max(a for _, a in data),
                allowance_mA=error_ma+unseen_ma, nominal_regions=nominal,
                guarded_regions=guarded, worst_guarded_uC=worst,
                below_project_target=below, target_uC=TARGET_UC)


def self_test():
    # Rectangular 200 mA samples. Each pulse includes the rising interval
    # and the falling interval, so 199 samples give 200 µs in the envelope.
    def shape(gap, middle=0.):
        return [(i, .2 if 0 <= i < 199 or 200+gap <= i < 399+gap
                 else middle if 199 <= i < 200+gap else 0.) for i in range(-1, 700)]

    assert [r['excess_uC'] for r in regions(shape(100), 0)] == [20., 20.]
    assert len(regions(shape(99), 0)) == 1
    assert len(regions(shape(100, .100), 0)) == 1
    assert len(regions(shape(100, .099), .002)) == 1
    assert not regions([(0, 0), (1, .1), (2, 0)], 0)
    settings = ((-.5, 1.), 1., 1.)

    def capture(count, end=100110):
        yield HEADER
        for t in range(-100, end+1):
            a = .198 if 10 <= t < 10+count else .02 if t >= 0 else 0.
            yield f'{t},{a},0'

    passed = review(capture(398), *settings)
    assert passed['below_project_target'] and isclose(passed['worst_guarded_uC'], 39.9)
    assert not review(capture(399), *settings)['below_project_target']
    assert not review(capture(0), *settings)['guarded_regions']
    def reject(reason, lines):
        try:
            review(lines, *settings)
        except ValueError as exc:
            require(reason in str(exc), f'unexpected inrush rejection: {exc}')
            return
        raise AssertionError(f'expected inrush rejection: {reason}')

    reject('100 ms', capture(10, 100009))
    reject('after last region', capture(500, 550))
    reject('gap', [HEADER, '-100,0,0', '0,0,0', '1,0,0'])
    reject('non-finite', [HEADER, '-1,0,0', '0,0,0', '1,nan,0'])
    reject('clipped', [HEADER, '-1,0,0', '0,0,0', '1,.2,1'])
    reject('scope rails', [HEADER, '-1,0,0', '0,0,0', '1,1,0'])
    reject('pretrigger', [HEADER, '-1,0,0', '0,.2,0', '1,0,0'])
    reject('no resolved', [HEADER]+[f'{t},0,0' for t in range(-100, 2)])
    reject('current zero', [HEADER]+[f'{t},.01,0' for t in range(-100, 2)])
    print('J2 inrush regions, charge boundary and 9 invalid records verified.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='?')
    parser.add_argument('--rails-a', type=float, nargs=2)
    parser.add_argument('--error-ma', type=float)
    parser.add_argument('--unseen-ma', type=float)
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    required = (args.csv, args.rails_a, args.error_ma, args.unseen_ma)
    if args.self_test:
        if any(v is not None for v in required):
            parser.error('run --self-test alone')
        self_test()
        return 0
    if None in required:
        parser.error('supply CSV, --rails-a, --error-ma and --unseen-ma')
    try:
        stream, record = capture_record(args, __file__)
        with stream:
            result = review(stream, *required[1:])
        result['record'] = record
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result['below_project_target'] else 1
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
