"""Screen one synchronized D2 supply interruption, cold start or load test.

CSV header: time_us,STO_V,RUN_V,V3_V,clipped
Use the controlled stimuli in power.md. A clean screen is not evidence
of reset, LCD shutdown, flash integrity or safe operation with a battery.
"""
import argparse
import csv
import json
import sys
from math import isfinite

from scope import capture_record, read_trace, require


HEADER = 'time_us,STO_V,RUN_V,V3_V,clipped'
FALL_MIN, FALL_MAX, RISE_MAX = 3.2505, 3.3495, 3.5745
LCD_MIN, LCD_MAX, BOR_MAX = 2.70, 3.30, 1.63
OFF = .10
PATTERNS = {'steady': [1], 'start': [0, 1], 'off': [0], 'cycle': [1, 0, 1]}


def transitions(rows, col, name, low, high, margin, skew, target, problems):
    """Bracket each transition from last proven old level to first proven new one."""
    levels, edges = [], []
    uncertain = False
    last = extreme = None
    for row in rows:
        t, v = row[0], row[col]
        level = 0 if v+margin <= low else 1 if v-margin >= high else None
        if level is None:
            if not levels:
                problems.add(f'{name} starts indeterminate')
                continue
            # During an unclassified interval flag any reversal greater
            # than two error bounds, even if it never reaches a logic level.
            if not uncertain:
                extreme = v
            rising = levels[-1] == 0
            extreme = (max if rising else min)(extreme, v)
            if abs(v-extreme) > 2*margin:
                problems.add(f'{name} reversed during transition')
            uncertain = True
            continue
        if not levels or level != levels[-1]:
            if levels:
                edges.append((last, t))
                limit = 25 if name == 'RUN' else 20_000 if level else 250_000
                if t-last+skew > limit:
                    problems.add(f'{name} slow transition')
            levels.append(level)
        elif uncertain:
            problems.add(f'{name} unresolved excursion')
        last, uncertain = t, False
    if uncertain or not levels:
        problems.add(f'{name} ends indeterminate')
    if levels != target:
        problems.add(f'{name} wrong sequence or restart loop')
    if edges and edges[0][0] <= skew:
        problems.add(f'{name} early edge')
    return edges


def assess(rows, margin, skew, expect):
    require(isfinite(skew) and skew > 0, 'supply positive total timing error in us')
    target = PATTERNS[expect]
    problems = set()
    run = transitions(rows, 2, 'RUN', .4, 1.2, margin, skew, target, problems)
    v3 = transitions(rows, 3, 'V3', OFF, LCD_MIN, margin, skew, target, problems)
    if rows[0][0]+skew > -10_000:
        problems.add('short pretrigger')
    floor = min(v for _, _, _, v in rows)
    ceiling = max(v for _, _, _, v in rows)
    if ceiling+margin > LCD_MAX:
        problems.add('V3 overvoltage')
    if max(s for _, s, _, _ in rows)+margin > 4.20:
        problems.add('STO overvoltage')
    if min(min(s, r, v) for _, s, r, v in rows)-margin < -OFF:
        problems.add('negative excursion')
    if any(r+margin > s-margin+OFF for _, s, r, _ in rows):
        problems.add('RUN above STO')
    if any((s-margin <= FALL_MAX if target[0] else s+margin > OFF)
           for t, s, _, _ in rows if t < 0):
        problems.add('wrong initial STO')

    end = rows[-1][0]
    settled = 0
    if expect == 'steady':
        if any(s-margin <= FALL_MAX for _, s, _, _ in rows):
            problems.add('STO below steady guard')
    elif expect == 'off':
        # A flat disconnected trace does not demonstrate weak-source inhibition.
        settled = 10_000
        if any(s+margin >= FALL_MIN or (t >= settled and s-margin < 2.90)
               for t, s, _, _ in rows):
            problems.add('weak source stimulus missing or out of range')
    elif len(run) == len(v3) == len(target)-1:
        if expect == 'cycle':
            if not any(0 <= t < run[0][0]-skew and s+margin < FALL_MIN
                       for t, s, _, _ in rows):
                problems.add('no STO interruption before disable')
            if run[0][1]+skew >= v3[0][0]:
                problems.add('V3 loss before proven RUN low')
            if v3[0][1]-run[0][0]+skew > 250_000:
                problems.add('late V3 discharge')
            if run[-1][0]-v3[0][1]-skew < 1000:
                problems.add('V3 off interval before enable too short')
        # Qualify before the earliest possible enable and retain the high
        # guard through the first sample covering its latest possible time.
        ready = None
        released = False
        for t, s, _, _ in rows:
            if not released:
                if s-margin <= RISE_MAX:
                    ready = None
                elif ready is None:
                    ready = t
                released = t >= run[-1][1]+skew
            elif s-margin <= FALL_MAX:
                problems.add('STO lost after enable')
        if not released or ready is None or run[-1][0]-ready-skew < 20_000:
            problems.add('insufficient STO qualification before enable')
        if run[-1][1]+skew >= v3[-1][0]:
            problems.add('V3 rise before proven RUN high')
        if v3[-1][1]-run[-1][0]+skew > 20_000:
            problems.add('late V3 startup')
        settled = v3[-1][1]
    if end-settled-skew < 250_000:
        problems.add('short observation after stimulus or recovery')

    # A later, deeper collapse cannot clear an earlier partial interruption.
    partial = deep = dip = active = False
    for _, _, _, v in rows:
        if v-margin >= LCD_MIN:
            partial |= dip and not deep
            active, dip, deep = True, False, False
        elif active:
            deep |= v-margin <= BOR_MAX
            dip |= v+margin < LCD_MIN
    partial |= dip and not deep
    if partial:
        problems.add('V3 outside LCD range without reaching System ON brownout band')
    return dict(hold=bool(problems), problems=sorted(problems),
                v3_guarded_range_V=[floor-margin, ceiling+margin],
                partial_interruption=partial, run_edges_us=run, v3_edges_us=v3,
                edge_brackets='last old to first new sample, before timing allowance')


def review(lines, rails, error_mv, unseen_mv, time_us, expect):
    rows, step = read_trace(lines, HEADER, rails, error_mv, unseen_mv, max_step_us=5)
    result = assess(rows, (error_mv+unseen_mv)/1000, time_us, expect)
    result['max_step_us'] = step
    return result


def sample(t, expect):
    cold = expect in ('start', 'off')
    cycle = expect == 'cycle'

    def ramp(begin, width):
        return min(1, max(0, (t-begin)/width))

    sto = 3.80
    if cold:
        sto = (3.10 if expect == 'off' else 3.80)*ramp(0, 100)
    if cycle:
        sto -= .70*(ramp(0, 20)-ramp(10_000, 100))
    enable = (expect == 'steady' or (cycle and t < 50)
              or (expect != 'off' and t >= 72_000))
    v = 3.0
    if cold or cycle:
        v = 3*(0 if cold else 1-ramp(500, 5000))
        if expect != 'off':
            v += 3*ramp(72_100, 2000)
    return (t, sto, .97*sto if enable else 0, v)


def synthetic(fault=None, expect='cycle'):
    yield HEADER
    for t in range(-11_000, 330_001, 5):
        _, s, r, v = sample(t, expect)
        if fault == 'partial':
            v = max(2.43, v)
        elif fault == 'enable' and t in (72_000, 72_005):
            s, r = 3.50, .80 if t == 72_000 else 3.39
        elif fault == 'skew' and t == 72_005:
            s, r = 3.50, 3.39
        yield f'{t},{s:.6f},{r:.6f},{v:.6f},0'


def self_test():
    # Exercise the full reader, then use selected samples for fast logic tests.
    for case in PATTERNS:
        result = review(synthetic(expect=case), (-.5, 5), 3, 2, 1, case)
        require(not result['hold'], f'{case}: {result}')
    result = review(synthetic('partial'), (-.5, 5), 3, 2, 1, 'cycle')
    require(result['partial_interruption'] and result['hold'], 'missed partial interruption')
    for fault in ('enable', 'skew'):
        result = review(synthetic(fault), (-.5, 5), 3, 2, 1, 'cycle')
        require(result['problems'] == ['insufficient STO qualification before enable'],
                f'missed {fault} during RUN release: {result}')
    times = (-11_000, -5, 0, 20, 45, 50, 500, 1000, 1500, 2000, 5500, 9000,
             10_100, 71_995, 72_000, 72_100, 73_000, 74_100, 75_000, 80_000, 330_000)

    def check(case, changes, problem, skew=1):
        rows = []
        for t in times:
            row = list(sample(t, case))
            if t in changes:
                channel, value = changes[t]
                row[channel] = value
            rows.append(row)
        result = assess(rows, .005, skew, case)
        require(result['hold'] and any(problem in s for s in result['problems']),
                f'missed {problem}: {result}')

    check('cycle', {1000: (3, 2.4), 1500: (3, 2.6)}, 'reversed')
    check('cycle', {9000: (2, 3)}, 'restart loop')
    check('cycle', {9000: (3, 2)}, 'unresolved excursion')
    check('cycle', {10_100: (1, 3.57)}, 'insufficient STO')
    check('cycle', {20: (1, 3.8), 45: (1, 3.8)}, 'no STO interruption')
    check('cycle', {500: (3, 2.3)}, 'V3 loss before')
    check('cycle', {72_100: (3, .2)}, 'rise before')
    check('cycle', {80_000: (3, 2.43)}, 'outside LCD')
    check('cycle', {74_100: (3, 3.299)}, 'overvoltage')
    check('cycle', {80_000: (1, 3.35)}, 'lost after enable')
    check('cycle', {330_000: (0, 324_100)}, 'short observation')
    check('cycle', {}, 'slow transition', skew=21)
    check('steady', {20: (3, 2.701)}, 'unresolved excursion')
    check('steady', {20: (1, 4.196)}, 'STO overvoltage')
    check('start', {-5: (1, 3.8)}, 'wrong initial')
    check('off', {80_000: (1, 0)}, 'weak source')
    check('off', {80_000: (2, 3.5)}, 'above STO')
    check('off', {80_000: (3, -.097)}, 'negative excursion')
    try:
        review([HEADER, '0,0,0,0,0', '5,0,0,0,0', '15,0,0,0,0'], (-.5, 5), 3, 2, 1, 'off')
    except ValueError as exc:
        require('gap' in str(exc), 'unexpected parser error')
    else:
        raise ValueError('missed capture gap')
    print('Synthetic rail capture checks passed. No board or panel measurements.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', nargs='?')
    parser.add_argument('--expect', choices=PATTERNS)
    parser.add_argument('--rails-v', type=float, nargs=2, metavar=('LOW', 'HIGH'))
    parser.add_argument('--error-mv', type=float, help='positive per-channel calibrated error bound')
    parser.add_argument('--unseen-mv', type=float, help='positive bound on missed peaks per channel')
    parser.add_argument('--time-us', type=float, help='total interval uncertainty including skew')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    inputs = (args.rails_v, args.error_mv, args.unseen_mv, args.time_us, args.expect)
    if args.self_test:
        if args.csv or any(arg is not None for arg in inputs):
            parser.error('run --self-test alone')
        self_test()
        return
    if not args.csv or None in inputs:
        parser.error('supply CSV, --expect, --rails-v, --error-mv, --unseen-mv and --time-us')
    try:
        stream, record = capture_record(args, __file__)
        with stream:
            result = review(stream, *inputs)
        result['record'] = record
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f'Rail sequence unproven: {exc}')
    sys.exit(int(result['hold']))


if __name__ == '__main__':
    main()
