"""Shared raw capture checks for W1 D2 oscilloscope screens."""
import csv
from math import isfinite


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
