"""Shared raw capture checks for W1 D2 oscilloscope screens."""
import csv
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from math import isfinite
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def capture_record(args, analyzer):
    """Hash exactly the bytes being parsed. Never export a user's file path."""
    raw = Path(args.csv).read_bytes()
    code = [Path(analyzer), Path(__file__)]
    record = dict(csv_sha256=sha256(raw).hexdigest(), csv_bytes=len(raw),
                  code_sha256={p.name: sha256(p.read_bytes()).hexdigest() for p in code},
                  settings={k: v for k, v in vars(args).items()
                            if k not in ('csv', 'self_test') and v is not None})
    return TextIOWrapper(BytesIO(raw), encoding='utf-8-sig', newline=''), record


def read_trace(lines, header, rails, error_milli, unseen_milli, *, max_step_us=.01):
    """Uncertainties in milliunits of the measured channel, added linearly."""
    require(all(isfinite(v) and v > 0 for v in (error_milli, unseen_milli)),
            'supply finite positive measurement and unseen peak bounds')
    low, high = rails
    require(isfinite(low) and isfinite(high) and low < high, 'invalid scope rails, give low then high')
    margin = (error_milli+unseen_milli)/1000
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
            raise ValueError(f'row {n}: missing or invalid time or reading') from None
        require(isfinite(t), f'row {n}: non-finite time')
        for name, v in zip(fields[1:-1], values):
            require(isfinite(v), f'row {n}: non-finite {name}')
            require(low+margin < v < high-margin, f'row {n}: {name} too close to or beyond scope rails')
        samples.append((t, *values))

    require(len(samples) >= 3, 'empty or incomplete capture')
    time = [row[0] for row in samples]
    steps = [b-a for a, b in zip(time, time[1:])]
    require(min(steps) > 0, 'time must increase strictly')
    require(max(steps) <= max_step_us+1e-9, f'gap or undersampling, maximum step {max_step_us} µs')
    require(max(steps) <= 1.05*min(steps), 'sample cadence varies by over 5%, check for missing rows')
    return samples, max(steps)
