"""Sensitivity to added resistance between the USB sense point and C11.

Not populated. All units V, A, µF, µs and Ω unless indicated. See power.md.
"""
from itertools import product
from math import exp, sqrt


def step(base, source, width, series, c11, bypass, path, esr, cap):
    """U3 and U17 on without loss until U3 isolates C11 at width."""
    # States relative to source are the fast node and the ideal part of
    # C13. The state derivative is [[a,b],[c,-c]] times those states.
    fast, r = c11+bypass, path+esr
    a, b, c = -(1/series+1/r)/fast, 1/(r*fast), 1/(r*cap)
    mid = (a-c)/2
    half = sqrt((a+c)**2/4 + b*c)
    slow, quick = mid+half, mid-half
    assert quick < slow < 0

    def at_open(slope):
        mix = (slope-quick)/(slow-quick)
        return source + (base-source)*(mix*exp(slow*width)+(1-mix)*exp(quick*width))

    safe, vc = at_open(a+b), at_open(0)
    pin = vc + esr*(safe-vc)/r
    # Both states rise until opening. Only the bypass still feeds C13
    # afterwards. VIN5 moves monotonically to the shared voltage.
    settled = (bypass*safe+cap*vc)/(bypass+cap)
    return safe, vc, pin, settled


def check_step(args):
    """Check the driven interval with 1 ns forward steps and charge balance."""
    base, source, width, series, c11, bypass, path, esr, cap = args
    safe = vc = base
    charge = 0
    dt = .001
    for _ in range(round(width/dt)):
        incoming = (source-safe)/series
        link = (safe-vc)/(path+esr)
        charge += incoming*dt
        safe += (incoming-link)*dt/(c11+bypass)
        vc += link*dt/cap
    carried = charge-c11*(safe-base)
    expected = step(*args)
    assert abs(safe-expected[0]) < .0001 and abs(vc-expected[1]) < .0001
    assert abs(base+carried/(cap+bypass)-expected[3]) < .00002


def screen(base, bypasses, esrs, load, routed, proposed, limit, cap_high):
    """Compare the input resistance needed for transients to the DC budget."""
    # Illustrative fuse DCR and 1.5 Ω resistor. Foldback can be sustained
    # below the 200% clearing test. C11 shorts bypass both switches.
    low = 1.095*.75*.90 + 1.5*.94-.10
    high = 1.095*1.25*1.10 + 1.5*1.06+.10
    pre_high = 1.5*1.06+.10
    fault = .49**2*pre_high
    assert sqrt(.33/pre_high) < .49 < 2*.25 and fault > .33
    # No-load step at J2. Use the PMIC capacitance floor for C13.
    def worst(path, series, source, width, c11):
        cases = ((base, source, width, series, c11, cs, path, esr, 22)
                 for cs, esr in product(bypasses, esrs))
        return max((max(step(*args)[2:]), args) for args in cases)

    def dc_ceiling(path_high):
        # Extra 1 mA at the filter, 50 mV miscellaneous path loss.
        return (4.75-4.40-.050-load*(path_high+.150))/(load+.001)

    reports = []
    for name, (path, path_high) in [('routed_values', routed), ('lower_r17', proposed)]:
        rows = []
        for source, width in [(6.5, 1.2), (6.5, 3), (6.5, 5), (8.6, 3)]:
            def peak(series, c11=2.5):
                return worst(path, series, source, width, c11)[0]

            lo, hi = .1, 20.
            assert peak(lo) > 5.45 > peak(hi)
            for _ in range(32):
                mid = (lo+hi)/2
                if peak(mid) >= 5.45:
                    lo = mid
                else:
                    hi = mid
            value, args = worst(path, low, source, width, 2.5)
            check_step(args)
            rows.append(dict(J2_V=source, duration_us=width, for_5p45V_ohm=round(hi, 5),
                             pin_at_open_V=round(step(*args)[2], 5), peak_V=round(value, 5),
                             smaller_c11_peak_V=round(peak(low, .9), 5)))
        reports.append(dict(path=name, dc_max_ohm=round(dc_ceiling(path_high), 5),
                            cases=rows))
    assert dc_ceiling(routed[1]) < low < high < dc_ceiling(proposed[1])
    assert worst(proposed[0], low, 6.5, 3, 2.5)[0] < 5.45 < worst(proposed[0], low, 6.5, 3, .9)[0]
    assert worst(proposed[0], low, 6.5, 5, 2.5)[0] > 5.45
    assert worst(proposed[0], low, 8.6, 3, 2.5)[0] > 5.50
    # Ideal hard step with no upstream droop. Exclude any extra cold-start draw.
    trip_us = cap_high*(base-proposed[0]*limit)/(limit-load)
    return dict(series_ohm=[round(x, 6) for x in (low, high)], paths=reports,
                lower_r17_step_us=round(trip_us, 2),
                lower_r17_reverse_A=round(base/proposed[0], 3),
                pre_490mA_mW=round(fault*1000, 2),
                pre_at_330mW_mA=round(1000*sqrt(.33/pre_high), 2))
