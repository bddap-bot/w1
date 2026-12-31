"""Screen one D2 panel-surrogate capture at J1, never certify hardware.

Keep the final clear alone with at least 6 us idle before selection. Use
the last independently verified powered sample before the start of
supply removal as time zero. Include a resolved fall of both supplies.
See ../display.md for probe references, uncertainty bounds and exclusions.
"""
import argparse
import csv
from collections import deque
import json
from math import isfinite
import sys

from scope import capture_record, read_trace, require


SIGNALS = ('SCS', 'SCLK', 'SI', 'DISP', 'EXTCOMIN')
HEADER = 'time_us,VDD_V,VDDA_V,' + ','.join(name+'_V' for name in SIGNALS) + ',clipped'


def transitions(rows, name, margin, skew):
    """Enclose each edge from the last proven old level to the first new one.

    Use the narrower DC bands for timing. This can reject edges that meet
    the 10 to 90 percent limit. Never interpolate across an unknown state.
    """
    index = 3 + SIGNALS.index(name)
    initial = high = None
    edges = []
    last = None
    for i, row in enumerate(rows):
        t, vdd, value = row[0], row[1], row[index]
        require(value >= margin and value + 2*margin <= vdd,
                f'{name} outside guarded supply bounds at {t} us')
        level = False if value + margin <= .1 else True if value - 2*margin >= vdd-.1 else None
        if i == 0:
            require(level is not None, f'{name} starts indeterminate')
            high = initial = level
        elif level is None:
            continue
        elif level != high:
            require(t-last+skew <= .050, f'{name} cannot bound edge to 50 ns near {t} us')
            edges.append((last, t))
            high = level
        else:
            require(last == rows[i-1][0], f'{name} unresolved excursion near {t} us')
        last = t
    require(last == rows[-1][0] and not high, f'{name} must finish low')
    return initial, edges


def supply_order(rows, margin, skew):
    """Check VDD against VDDA and the five controls over overlapping intervals.

    For each digital supply sample interval use the smaller endpoint and
    the largest competing endpoint of any interval within the skew bound.
    The unseen-peak allowance still has to cover intersample excursions.
    A sliding maximum keeps this linear even on high-rate captures.
    """
    peak = deque()
    index = 0
    for a, b in zip(rows, rows[1:]):
        while index < len(rows) and (not index or rows[index-1][0] < b[0]+skew):
            other = max(rows[index][2:])
            while peak and peak[-1][1] <= other:
                peak.pop()
            # A sample can bound either adjacent interval.
            end = rows[min(index+1, len(rows)-1)][0]
            peak.append((end, other))
            index += 1
        while peak[0][0] < a[0]-skew:
            peak.popleft()
        require(min(a[1], b[1]) >= peak[0][1] + 2*margin,
                f'cannot bound VDDA and controls below VDD including skew near {a[0]} us')


def falling_interval(rows, index, name, margin):
    """Bracket one terminal 2.7 V crossing without interpolating."""
    start = rows[0][0]
    end = None
    for t, *signals in rows:
        v = signals[index]
        if v - margin >= 2.7:
            require(end is None, f'nonterminal {name} dip at {t} us')
            start = t
        elif v + margin < 2.7:
            if end is None:
                end = t
        else:
            require(end is None, f'nonterminal {name} dip at {t} us')
    require(end is not None, f'include a resolved {name} fall below range')
    return start, end


def review(lines, rails, error_mv, unseen_mv, time_ns):
    require(isfinite(time_ns) and time_ns > 0, 'provide a positive interval uncertainty in ns')
    skew = time_ns / 1000  # total interval error including channel and trigger skew
    rows, step = read_trace(lines, HEADER, rails, error_mv, unseen_mv)
    require(step <= .005000001, 'require at least 200 MS/s')
    margin = (error_mv + unseen_mv) / 1000
    cut = next((i for i, row in enumerate(rows) if row[0] == 0), None)
    require(cut is not None and 0 < cut < len(rows)-1, 'mark last fully powered sample at zero')
    powered = rows[:cut+1]
    for t, vdd, vdda, *_ in powered:
        require(2.7 + margin <= min(vdd, vdda) and max(vdd, vdda) <= 3.3 - margin,
                f'rail outside guarded range before removal at {t} us')
        require(vdd - vdda >= 2*margin, f'cannot establish VDD >= VDDA at {t} us')
    removal = rows[cut:]
    for t, vdd, vdda, *controls in removal[1:]:
        require(min(controls) >= margin and max(controls) <= .1 - margin,
                f'controls must stay low after cutoff at {t} us')
        require(min(vdd, vdda) >= -margin and max(vdd, vdda) <= 3.3 - margin,
                f'unexpected rail excursion after cutoff at {t} us')
    # A single rail can rebound before the other has even left regulation.
    digital = falling_interval(removal, 0, 'VDD', margin)
    analog = falling_interval(removal, 1, 'VDDA', margin)
    lead = digital[0]-analog[1]-skew
    require(lead >= 0, 'digital-first or unresolved supply fall order')
    supply_order(rows, margin, skew)
    fallen = digital[1]
    require(rows[-1][0]-fallen-skew >= 1,
            'include at least 1 us with both supplies below range')

    traces = {name: transitions(powered, name, margin, skew) for name in SIGNALS}

    def exact(name, high, count):
        first, edges = traces[name]
        require(first == high and len(edges) == count, f'unexpected {name} start or edge count')
        return edges

    select, release = exact('SCS', False, 2)
    clocks = exact('SCLK', False, 32)
    up, down = exact('SI', False, 2)
    (blank,) = exact('DISP', True, 1)
    rising = clocks[::2]
    require(select[0] - rows[0][0] - skew >= 6, 'insufficient SCS idle before T5')
    require(clocks[0][0] - select[1] - skew >= 6, 'SCS setup')
    require(release[0] - clocks[-1][1] - skew >= 2, 'SCS hold')
    require(up[0] >= select[1] + skew and release[0] >= down[1] + skew, 'SI outside SCS')
    widths = [b[0]-a[1]-skew for a, b in zip(clocks, clocks[1:])]
    require(min(widths) >= .40455, 'SCLK high or low time')
    periods = list(zip(rising, rising[1:]))
    require(min(b[0]-a[1]-skew for a, b in periods) >= 1/1.1, 'SCLK frequency')
    t7 = max(2., max(b[1]-a[0]+skew for a, b in periods))
    require(blank[0]-release[1]-skew >= t7, 'DISP fell before T7')

    word = 0
    for start, end in rising:
        # No SI transition may overlap the guarded sample aperture.
        left, right = start-.227-skew, end+.525+skew
        require(right <= up[0] or left >= down[1] or (left >= up[1] and right <= down[0]),
                'SI setup or hold')
        word = (word << 1) | int(left >= up[1] and right <= down[0])
    require(word == 0x2000, f'expected T5 20 00, saw {word:04x}')

    high, ext = traces['EXTCOMIN']
    require(sum(start-skew <= release[1] and end+skew >= select[0] for start, end in ext) <= 1,
            'multiple possible inversion edges during SCS')
    since = rows[0][0]
    for start, end in ext:
        if high:
            require(start-since-skew >= 2, 'short or unresolved EXTCOMIN high')
        high = not high
        since = end
    if ext:
        require(since + skew <= blank[0], 'EXTCOMIN still active at DISP release')
    last_low = max(edges[-1][1] for _, edges in traces.values() if edges)
    hold = -last_low - skew
    require(hold >= 30, 'less than 30 us proven low before supply removal')
    return dict(scope='one terminal clear and removal only', clear_hex=f'{word:04x}',
                max_step_ns=step*1000, guarded_min_pulse_ns=min(widths)*1000,
                t7_required_us=t7, t6_lower_us=hold, extcomin_edges=len(ext),
                first_both_below_range_us=fallen, analog_lead_lower_us=lead,
                vdd_crossing_us=digital, vdda_crossing_us=analog)


def synthetic(fault=None):
    """5 ns samples. Time and every voltage are invented for this test."""
    yield HEADER
    select = -82000
    first = -74000
    for ns in range(-90000, 3010, 5):
        if fault == 'gap' and ns == -130:
            continue
        t = ns if fault != 'duplicate' or ns != -130 else ns-5
        # Resolve the analog fall ahead of digital. Stop with enough
        # remaining voltage to resolve both differences at the probes.
        vdd, vdda = 3.02, 3.00
        if ns > 0 and fault != 'flat':
            vdda -= .37*min(1, ns/500)
            vdd -= .37*min(1, max(0, ns-100)/500)
            if fault in ('digital_first', 'together'):
                vdd = 2.65
                vdda = 3.00 if fault == 'digital_first' and ns == 5 else 2.63
            if fault == 'skew':
                # VDDA stays at least 20 mV below VDD at each sample. Steep
                # edges overlap after including timing uncertainty.
                vdd, vdda = (3.02, 2.63) if ns <= 10 else (2.65, 2.63)
            if fault == 'late_skew' and ns >= 800:
                vdd, vdda = 1.95, 1.93
            if fault == 'analog_restart' and ns == 480:
                vdda = 2.71
            if fault == 'digital_restart' and ns == 950:
                vdd = 2.70
            if fault == 'reversal' and ns == 900:
                vdda = 2.68
            if fault == 'input_overdrive' and ns >= 1000:
                vdda = .02
                if ns >= 1100:
                    vdd = .05
        if fault == 'dip' and ns == -15100:
            vdda = 2.68
        if fault == 'order' and ns == -8200:
            vdda = 3.018
        if fault == 'bounce' and ns == 1900:
            vdd, vdda = 3.02, 3.00
        scs = (select if fault != 'setup' else -78000) <= ns < (-39000 if fault != 'hold' else -42000)
        clock = first <= ns < first+32000 and (ns-first) % 2000 < 1000
        if fault == 'lost' and first <= ns < first+1000:
            clock = False
        if fault == 'narrow' and first+300 <= ns < first+1000:
            clock = False
        si = -71000 <= ns < -69000
        if fault == 'order_bit':
            si = -65000 <= ns < -63000
        if fault == 'data_hold':
            si = -71000 <= ns < -69600
        if fault == 'data_setup':
            si = -70100 <= ns < -69000
        disp = ns < {'t6': -30000, 't7': -37500}.get(fault, -35000)
        ext = ns < (-38000 if fault == 't7' else -36000)
        if fault == 'late_ext':
            ext = ns < -34000
        if fault == 'extra':
            ext = ns < -67000 or -63000 <= ns < -36000
        if fault == 'runt':
            ext = -37000 <= ns < -36000
        if fault == 'drive' and ns == 500:
            si = True
        values = [2.99 if high else .02 for high in (scs, clock, si, disp, ext)]
        if fault == 'input_overdrive' and ns == 1400:
            values[1] = .08
        if fault == 'slew' and -35000 <= ns <= -34945:
            values[3] = 1.5
        if fault == 'glitch' and ns == -2000:
            values[1] = .13
        if fault == 'level' and ns < -36000:
            values[4] = 2.88
        if fault == 'nan' and ns == -5:
            values[1] = float('nan')
        clipped = int(fault == 'clip' and ns == -1200)
        yield ','.join(map(str, [t/1000, vdd, vdda, *values, clipped]))


def self_test():
    def screen(fault):
        return review(synthetic(fault), (-.5, 4), 3, 2, 2)

    result = screen(None)
    require(result['clear_hex'] == '2000' and 34.99 < result['t6_lower_us'] < 35,
            'wrong clear or T6 interval')
    require(.107 < result['analog_lead_lower_us'] < .109, 'wrong supply crossing margin')
    require(screen('skew')['analog_lead_lower_us'] > 0, 'missed resolved step')
    try:
        review(synthetic('skew'), (-.5, 4), 3, 2, 6)
    except ValueError as exc:
        require('fall order' in str(exc), f'unexpected timing rejection: {exc}')
    else:
        raise ValueError('missed unresolved rail order under larger skew')
    # Each failure must trip its intended check.
    faults = {
        'gap': 'cadence', 'duplicate': 'strictly', 'clip': 'clipped', 'nan': 'non-finite',
        'dip': 'rail outside', 'flat': 'resolved VDD fall', 'order': 'VDD >= VDDA',
        'digital_first': 'fall order', 'together': 'fall order',
        'analog_restart': 'nonterminal VDDA', 'digital_restart': 'nonterminal VDD',
        'late_skew': 'below VDD including skew', 'reversal': 'below VDD including skew',
        'input_overdrive': 'below VDD including skew',
        'bounce': 'nonterminal', 'setup': 'SCS setup', 'hold': 'SCS hold',
        'lost': 'SCLK start', 'narrow': 'SCLK high', 'order_bit': 'expected T5',
        'data_hold': 'SI setup', 'data_setup': 'SI setup', 't6': '30 us', 't7': 'T7',
        'late_ext': 'EXTCOMIN still', 'extra': 'inversion edges', 'runt': 'EXTCOMIN high',
        'drive': 'controls must stay low', 'slew': '50 ns', 'glitch': 'unresolved',
        'level': 'EXTCOMIN starts indeterminate',
    }
    for name, reason in faults.items():
        try:
            screen(name)
        except ValueError as exc:
            require(reason in str(exc), f'unexpected {name} rejection: {exc}')
        else:
            raise ValueError(f'missed synthetic LCD fault: {name}')
    print(f'Synthetic LCD cutoff screen rejected {len(faults)+1} faults. No hardware evidence.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csv', nargs='?')
    parser.add_argument('--rails-v', type=float, nargs=2, metavar=('LOW', 'HIGH'))
    parser.add_argument('--error-mv', type=float, help='positive per-channel calibrated error bound')
    parser.add_argument('--unseen-mv', type=float, help='positive bound on missed peaks per channel')
    parser.add_argument('--time-ns', type=float, help='total interval uncertainty including skew')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    inputs = (args.rails_v, args.error_mv, args.unseen_mv, args.time_ns)
    if args.self_test:
        if args.csv or any(arg is not None for arg in inputs):
            parser.error('run --self-test alone')
        self_test()
        return
    if not args.csv or None in inputs:
        parser.error('supply CSV, --rails-v, --error-mv, --unseen-mv and --time-ns')
    try:
        stream, record = capture_record(args, __file__)
        with stream:
            result = review(stream, *inputs)
        result['record'] = record
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f'LCD shutdown unproven: {exc}')


if __name__ == '__main__':
    main()
