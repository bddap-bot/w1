"""D2 USB sensitivity calculations. Values and qualification limits are in power.md."""
from itertools import product
from math import ceil, exp, isclose, log

import usb_filter

# Units throughout: V, A, µs, µF and Ω, except the ramp in V/ms.
# The T520A ESR at 100 kHz is not a bound during hot-plug.
ESR = (0, .045, .090, .200)
ABS_MAX = 5.50
INPUT_TEST = .045  # R18 upper sensitivity + 4 mA, rounded up
EARLIEST_TRIP_US = 3000  # TPS2553-1 overcurrent deglitch minimum


def ohms(part):
    value = part.value.split()[0]
    if 'R' in value:
        return float(value.replace('R', '.'))
    assert 'k' in value, value
    return 1000 * float(value.replace('k', '.'))


def clamp_us(peak, rate, delay, series, cap, esr, limit, trigger, demand, dt=2,
             *, initial_us=0, initial_A=0):
    """Longest continuous U17 current limit, ignoring latch-off."""
    # Connect at the high UVLO threshold + delay with C13 empty. Apply the
    # sink from its first crossing, even if VIN5 subsequently dips.
    vc = duration = longest = 0
    onset = None
    end = max(0, (peak-2.45)*1000/rate-delay) + 5000
    for n in range(ceil(end/dt)):
        safe = min(peak, 2.45 + (delay+n*dt)*rate/1000)
        if onset is None and vc+esr*min(limit, (safe-vc)/(series+esr)) >= trigger:
            onset = n*dt
        load = 0
        if onset is not None:
            load = initial_A if n*dt-onset < initial_us else demand
        current = min(limit, (safe-vc+esr*load)/(series+esr))
        duration = duration + dt if current == limit else 0
        longest = max(longest, duration)
        vc += (current-load)*dt/cap
    assert duration == 0 and onset is not None and n*dt-onset >= initial_us
    return longest


def startup_screen(peak, rlo, rhi, caps, imin, imax):
    """Compare each ramp sweep to the hard-step constant-current solution."""
    results = []
    cmin, cmax = caps
    assert 0 < cmin < cmax
    cutoff = peak-rlo*imin
    for demand, trigger in product((INPUT_TEST, .055, .070), (3.60, 0)):
        assert trigger < cutoff and demand < imin
        us_per_uF = trigger/imin + (cutoff-trigger)/(imin-demand)
        analytic = cmax*us_per_uF
        trip_cap = EARLIEST_TRIP_US/us_per_uF
        for dt, esr in product((2, 1, .5), ESR):
            # ESR carries the full current before load onset, then only
            # capacitor current. Compare at the internal capacitor voltage.
            start = max(0, trigger-esr*imin)
            end = cutoff-esr*(imin-demand)
            assert start < end
            expected = cmax*(start/imin + (end-start)/(imin-demand))
            hard = clamp_us(peak, 1, 20000, rlo, cmax, esr, imin, trigger, demand, dt)
            assert abs(expected-hard) <= dt
        # Numerically bracket the calculated trip boundary, independently
        # of which side the chosen capacitor falls on.
        for scale in (.99, 1.01):
            hard = clamp_us(peak, 1, 20000, rlo, scale*trip_cap, 0, imin, trigger, demand)
            assert (hard >= EARLIEST_TRIP_US) == (scale > 1)
        corners = product((4.75, peak), (.18, 2000/3900, 1), (0, 3000, 20000),
                          (rlo, rhi+.150), caps, ESR, (imin, imax))
        durations = [clamp_us(*corner, trigger, demand) for corner in corners]
        longest = max(durations)
        assert abs(longest-analytic) <= 2
        trips = sum(t >= EARLIEST_TRIP_US for t in durations)
        if abs(analytic-EARLIEST_TRIP_US) > 2:
            assert bool(trips) == (cmax > trip_cap)
        if demand == INPUT_TEST:
            # Retain 150 µs before the first possible latch in this model.
            assert not trips and max(longest, analytic) < EARLIEST_TRIP_US-150
        results.append(dict(demand_mA=round(1000*demand), load_on_V=trigger,
                            sweep_max_us=longest, step_us=round(analytic, 2),
                            step_trip_c13_uF=round(trip_cap, 3),
                            cases=len(durations), at_least_3ms=trips))
    boundary = imin - cmax*cutoff/EARLIEST_TRIP_US
    return dict(c13_sweep_uF=[round(c, 2) for c in caps], samples=results,
                immediate_trip_boundary_mA=round(boundary*1000, 3))


def cold_start(parts, peak, series, cap, limit):
    """How much extra VIN5 charge fits during one continuous U17 clamp?"""
    # VINT is internal to U4. A constant, high-tolerance C15 to the typical
    # cold-start threshold provides a scale only, not a USB load model.
    assert parts['C15'].value == '10u' and parts['C15'].nets['1'] == 'VINT'
    reference = 10*1.20*2.30  # µC
    cutoff = peak-series*limit
    rows = []
    for trigger in (0, 3.60):
        onset = cap*trigger/limit
        remaining = cap*(cutoff-trigger)
        net = limit-INPUT_TEST
        budget = (EARLIEST_TRIP_US-onset)*net-remaining
        assert budget > 0
        # Bracket the charge boundary with a 1 ms pulse entirely inside
        # the current-limited interval. Resolve the 1% margin at 0.5 µs.
        for scale in (.99, 1.01):
            width = 1000
            current = INPUT_TEST+scale*budget/width
            assert current < limit and (limit-current)*width < remaining
            step = clamp_us(peak, 1, 20000, series, cap, 0, limit, trigger,
                            INPUT_TEST, .5, initial_us=width, initial_A=current)
            assert (step >= EARLIEST_TRIP_US) == (scale > 1)
        cases = []
        for q, width, concurrent in product((reference, 2*reference), (500, 2000), (False, True)):
            # Either delay the 45 mA load until the pulse ends (allow
            # 4 mA other draw) or superimpose the pulse on the full load.
            current = q/width + (INPUT_TEST if concurrent else .004)
            assert 0 < current < limit
            first = min(width, remaining/(limit-current))
            exact = onset+first+max(0, remaining-first*(limit-current))/net
            for dt in (2, .5):
                step = clamp_us(peak, 1, 20000, series, cap, 0, limit, trigger,
                                INPUT_TEST, dt, initial_us=width, initial_A=current)
                assert abs(exact-step) <= 1.01*dt
            cases.append(dict(extra_uC=round(q, 2), duration_us=width, concurrent=concurrent,
                              clamp_us=round(exact, 2), reaches_3ms=exact >= EARLIEST_TRIP_US))
        rows.append(dict(onset_V=trigger, extra_before_trip_uC=round(budget, 3), cases=cases))
    assert sum(case['reaches_3ms'] for case in rows[0]['cases']) == 5
    assert not any(case['reaches_3ms'] for case in rows[1]['cases'])
    return dict(reference_uC=round(reference, 2), c13_uF=round(cap, 2), screens=rows)


def charge_gain(r, esr, reservoir, upstream):
    """Worst VIN5 rise per µC delivered to VSAFE, including the tail.

    From equal initial voltages, a unit charge impulse raises VSAFE by
    1/upstream. VIN5 starts at the ESR divider fraction of that step and
    settles monotonically to 1/(reservoir+upstream). In this linear RC
    model any nonnegative current waveform is a sum of such responses.
    """
    assert min(r, reservoir, upstream) > 0 and esr >= 0
    return max(1/(reservoir+upstream), esr/((r+esr)*upstream))


def charge_screen(base, r):
    """Charge at U3 OUT for a no-load fault. No assumed U3 response time."""
    # Both gain terms are largest at the smallest capacitances and lowest
    # resistance. These are design targets, not guaranteed minima.
    cap, cs = 22, 1.10
    rows = []
    for esr in ESR:
        gain = charge_gain(r, esr, cap, cs)
        ceiling = (ABS_MAX-base)/gain
        guarded = (ABS_MAX-.050-base)/gain
        assert 0 < guarded < ceiling
        # A zero-duration forced step leaves a known charge in Cs only.
        # It must attain the bound, either immediately or after settling.
        impulse = pulse_response(base, 6.5, 0, r, esr, cap, cs)
        assert round(base+(6.5-base)*cs*gain, 5) == impulse['peak_V']
        rows.append(dict(esr_mOhm=round(esr*1000), to_5p50V_uC=round(ceiling, 5),
                         to_5p45V_uC=round(guarded, 5)))
    return dict(initial_V=round(base, 6), c13_uF=cap, vsafe_uF=cs, limits=rows)


def pulse_response(base, pulse, width, r, esr, reservoir, upstream):
    """Ideal no-load VSAFE pulse, then U3 opens. U17 stays on with zero loss.

    The voltage on the ideal part of C13 cannot jump. VIN5 can, due to ESR.
    After opening, the two capacitors exchange charge through r + esr.
    """
    assert base < ABS_MAX < pulse and width >= 0 and min(r, reservoir, upstream) > 0
    assert esr >= 0
    resistance = r + esr
    vc = pulse - (pulse-base)*exp(-width/(resistance*reservoir))
    direct = vc + (pulse-vc)*esr/resistance
    final = (reservoir*vc + upstream*pulse)/(reservoir+upstream)
    # The post-cutoff difference is (pulse-vc)*exp(-t/tau). Thus VIN5
    # moves monotonically between the two endpoints, in either direction.
    tau = resistance*reservoir*upstream/(reservoir+upstream)
    peak = max(direct, final)
    # Compute the net charge needed to reach the modeled state.
    q = upstream*(pulse-base) + reservoir*(vc-base)
    assert peak <= base + q*charge_gain(r, esr, reservoir, upstream) + 1e-12
    margin = (ABS_MAX-base)*(reservoir+upstream) - q
    assert isclose(margin, (ABS_MAX-final)*(reservoir+upstream), abs_tol=1e-12)
    crossing = None
    if direct < ABS_MAX < final:
        crossing = tau*log((final-direct)/(final-ABS_MAX))
        assert isclose(final+(direct-final)*exp(-crossing/tau), ABS_MAX)
    return dict(pin_at_cutoff_V=round(direct, 5), equilibrium_V=round(final, 5),
                peak_V=round(peak, 5), reaches_abs_max=peak >= ABS_MAX,
                transfer_tau_us=round(tau, 4), net_charge_uC=round(q, 4),
                equilibrium_charge_margin_uC=round(margin, 4),
                crossing_after_cutoff_us=None if crossing is None else round(crossing, 4))


def check_charge_sharing(base, r, cap, upstream, esr):
    """Numerically reproduce both the rising and falling post-cutoff cases."""
    expected = pulse_response(base, 6.5, 1.2, r, esr, cap, upstream)
    dt = .001
    fast, slow = 6.5, base
    largest = base
    crossing = None
    for step in range(-1200, 120_001):
        current = (fast-slow)/(r+esr)
        pin = slow+esr*current
        largest = max(largest, pin)
        if pin >= ABS_MAX and crossing is None:
            crossing = step*dt
        if step >= 0:
            fast -= current*dt/upstream
        slow += current*dt/cap
    assert abs(largest-expected['peak_V']) < .00001
    assert abs(slow-expected['equilibrium_V']) < .00001
    if crossing is None:
        assert not expected['reaches_abs_max']
    elif crossing > 0:
        assert abs(crossing-expected['crossing_after_cutoff_us']) < .01
    else:
        assert expected['pin_at_cutoff_V'] >= ABS_MAX


def biased_bypass(base, r, cmin):
    """Approximate TDK C43/C44 differential capacitance between 5 and 6.5 V."""
    pulse, width, esr = 6.5, 1.2, .045
    assert 5 < base < pulse
    # Fractions read from typical curves. Interpolate each monotonically
    # over this interval only. See power.md for assumptions and sources.
    c43 = (2.2*.765, 2.2*.66)
    c44 = (.22*.81, .22*.71)
    low = .90*.85
    assert c43[1]*low > 1 and c44[1]*low >= .1
    rows = []
    for scale, cap in product((low, 1., 1.10*1.15), (22, cmin, 47)):
        def cs(v):
            x = (v-5)/(pulse-5)
            return scale*sum(a+(b-a)*x for a,b in (c43, c44))

        def charge(v):
            # Integral from v to the forced peak. Trapezoid is exact for
            # this linear approximation of C(V).
            return (pulse-v)*(cs(v)+cs(pulse))/2

        vc = pulse - (pulse-base)*exp(-width/((r+esr)*cap))
        lo, hi = vc, pulse
        for _ in range(50):
            mid = (lo+hi)/2
            if charge(mid) > cap*(mid-vc):
                lo = mid
            else:
                hi = mid
        assert isclose(charge(hi), cap*(hi-vc), abs_tol=1e-10)
        # Constant capacitances at the two endpoints bracket equilibrium.
        for v, sign in ((pulse, -1), (vc, 1)):
            fixed = (cap*vc+cs(v)*pulse)/(cap+cs(v))
            assert sign*(fixed-hi) > 0
        rows.append(dict(scale=round(scale, 4), c13_uF=round(cap,2),
                         equilibrium_V=round(hi, 5), reaches_abs_max=hi >= ABS_MAX))
    for cap in (22, round(cmin,2), 47):
        values = [row['equilibrium_V'] for row in rows if row['c13_uF']==cap]
        assert values[0] < values[1] < values[2]
    nominal = [row for row in rows if row['scale']==1]
    assert [row['reaches_abs_max'] for row in nominal] == [True, False, False]
    assert nominal[-1]['equilibrium_V'] > 5.45
    return dict(c43_low_at_6p5_uF=round(c43[1]*low, 5),
                c44_low_at_6p5_uF=round(c44[1]*low, 5), cases=rows)


def overshoot_screen(initial, stress, rlo, cmin, fast):
    """Compare VSAFE retention, ESR and delayed opening across input extremes."""
    controls = dict(before_cutoff=0, after_cutoff_only=0, below_limit=0)
    examples = []
    for base, pulse, width, esr, cap, upstream in product(
            (initial, stress), (6., 6.5), (1.2, 3.), ESR, (22, cmin, 47), fast):
        point = pulse_response(base, pulse, width, rlo, esr, cap, upstream)
        if not point['reaches_abs_max']:
            controls['below_limit'] += 1
        elif point['crossing_after_cutoff_us'] is not None:
            controls['after_cutoff_only'] += 1
        else:
            controls['before_cutoff'] += 1
        if base == stress and pulse == 6.5 and width == 1.2 and esr == .045:
            examples.append(dict(c13_uF=round(cap, 2), vsafe_uF=upstream, **point))
    assert sum(controls.values()) == 384
    assert controls == dict(before_cutoff=0, after_cutoff_only=71, below_limit=313)
    # Test the early crossing detector independently of the design sweep.
    early = pulse_response(stress, 6.5, 3, rlo, .3, 22, 1.10)
    assert early['pin_at_cutoff_V'] > ABS_MAX and early['reaches_abs_max']
    assert early['crossing_after_cutoff_us'] is None
    # Hold all parameters fixed except VSAFE capacitance. Looking only at
    # VIN5 at switch opening would falsely accept the second case.
    low, high = [pulse_response(stress, 6.5, 1.2, rlo, .045, cmin, c) for c in (1.72, 2.4)]
    assert low['pin_at_cutoff_V'] == high['pin_at_cutoff_V'] < ABS_MAX
    assert not low['reaches_abs_max'] and high['crossing_after_cutoff_us'] > 0
    check_charge_sharing(stress, rlo, cmin, 2.40, .045)
    check_charge_sharing(stress, rlo, 47, 1.10, .200)
    # Solve for the VSAFE capacitance at which final voltage reaches 5.5 V.
    # Zero ESR maximizes transferred charge for a fixed pulse.
    def max_bypass(width, cap, target=ABS_MAX):
        vc = 6.5-(6.5-stress)*exp(-width/(rlo*cap))
        cs = cap*(target-vc)/(6.5-target)
        assert pulse_response(stress, 6.5, width, rlo, 0, cap, cs)['equilibrium_V'] == target
        return round(cs, 4)

    # At the C13 floor even the combined minimum bypass at U3/U17
    # is too large for 50 mV reserve in the 1.2 µs pulse.
    assert max_bypass(1.2, 22, 5.45) < 1.10 < max_bypass(3, 22) < 1.72
    assert not pulse_response(stress, 6.5, 3, rlo, 0, 22, 1.10)['reaches_abs_max']
    assert pulse_response(stress, 6.5, 3, rlo, 0, 22, 1.72)['reaches_abs_max']
    return dict(outcomes=controls, charge_budget=charge_screen(stress, rlo),
                biased_vsafe=biased_bypass(stress, rlo, cmin),
                vsafe_6p5V_1p2us_45mOhm=examples,
                vsafe_limit_at_22uF_for_5p45V_1p2us_uF=max_bypass(1.2, 22, 5.45),
                vsafe_limit_at_cmin_zero_esr_uF=max_bypass(1.2, cmin),
                vsafe_limit_at_22uF_zero_esr_uF={'1.2us': max_bypass(1.2, 22),
                                                  '3us': max_bypass(3, 22)})


def current_limit(r14):
    # TI TPS2553-1 §8.5.1, equations 1–3 with R14 in kΩ. Include ±2% total
    # for the programming resistor. Peak current before regulation is unknown.
    lo, hi = r14*.98, r14*1.02
    assert 15 <= lo < hi <= 232
    imin = 25230 / hi**1.016
    inom = 23950 / r14**.977
    imax = 22980 / lo**.94
    return imin, inom, imax


def hp_limits(r):
    # Vishay CRCW-HP. Include the 0.10 Ω term at 8000 h and 70 °C.
    return r*.94-.10, r*1.06+.10


def ovlo_loading(corners, rise):
    """Additional leakage at OV, beyond both pin leakages and ladder drift."""
    bus, ceiling = 5.15, ABS_MAX-.050
    injection, shunt, bleed = [], [], []
    for (a,b,c,iu,io),vo in product(corners, rise):
        # Eliminate UV. At the threshold the tap is fixed at vo.
        trip = vo*(1+(a+b)/c) + a*iu + (a+b)*io
        assert bus < trip < ceiling
        injection.append((trip-bus)/(a+b))
        shunt.append((bus-vo)/injection[-1])  # leakage from VBUS to OV
        bleed.append((a+b)*vo/(ceiling-trip))  # loading from OV to GND
        # Independent node voltage with a parallel bridge across the
        # upper or lower part of the ladder. Straddle each threshold.
        def tap(supply, top=0, bottom=0):
            i = supply*(1/(a+b)+top) - a*iu/(a+b) - io
            return i/(1/(a+b) + 1/c + top + bottom)

        for scale in (.99, 1.01):
            assert (tap(bus, top=1/(scale*shunt[-1])) > vo) == (scale < 1)
            assert (tap(ceiling, bottom=1/(scale*bleed[-1])) < vo) == (scale < 1)
    assert 10e6 < max(shunt) < 30e6 and 100e3 < max(bleed) < 1e6
    return dict(to_5p15V_injected_nA=round(1e9*min(injection), 3),
                to_5p15V_from_VBUS_MOhm=round(max(shunt)/1e6, 4),
                to_5p45V_to_GND_kOhm=round(max(bleed)/1000, 3))


def ovlo_history(corners, rise, fall, uv_max, expected_rise):
    """TPS259474L §7.3.3. Settled plateaus at J2, not a transient model.

    Preserve one resistor, pin leakage and comparator realization across
    the entire sequence. Count endpoint cases, not probabilities. Start
    below the OV threshold, with no overcurrent or thermal latch.
    """
    peaks = (5.15, 5.20, 5.25, 5.40, 5.50)
    returns = (5., 4.90, 4.75, 4.60)
    assert uv_max < min(returns)
    records = []
    for (a, b, c, iu, io), hi, lo in product(corners, rise, fall):
        # Solve for OV at fixed VBUS, checking independently against
        # the thresholds calculated in the reverse direction below.
        offset = a*iu + (a+b)*io

        def pin(bus):
            vo = (bus-offset)*c/(a+b+c)
            assert .5 < vo < 1.5
            return vo

        def sweep(values):
            blocked = False
            for v in values:
                level = pin(v)
                if level >= hi:
                    blocked = True
                elif level < lo:
                    blocked = False
                yield blocked

        trip, release = (v*(1+(a+b)/c)+offset for v in (hi, lo))
        assert release < 5 < trip
        assert list(sweep((5., 5.50, 5., 4.60, 5.))) == [False, True, True, False, False]
        states = []
        for peak in peaks:
            chain = list(sweep((5., peak, *returns)))
            assert not chain[0] and chain[1] == (peak >= trip)
            assert chain[2:] == [chain[1] and v >= release for v in returns]
            states.append(chain[2:])
        records.append((trip, release, states))

    assert len(records) == 128
    trips, releases = zip(*(r[:2] for r in records))
    assert all(isclose(v, w) for v, w in zip((min(trips), max(trips)), expected_rise))
    off = [[sum(r[2][i][j] for r in records) for j in range(len(returns))]
           for i in range(len(peaks))]
    assert off == [[0, 0, 0, 0], [48, 44, 24, 0], [64, 52, 24, 0],
                   [112, 96, 48, 0], [128, 104, 48, 0]]
    return dict(cases=len(records), release_V=[round(v, 6) for v in (min(releases), max(releases))],
                peak_V=peaks, return_V=returns, still_off=off)


def divider_floor(rise, drift, peak, path, fast):
    """Smallest possible worst high trip at each required low trip.

    Drop leakage and allow any real positive resistance ratio. Independent
    tolerances act on both legs, in opposite directions at the two corners.
    """
    vmin, vmax = rise
    skew = (1+drift)/(1-drift)

    def bound(bus):
        ratio = (bus/vmin - 1)*skew  # minimum nominal (R12+R13)/R15
        assert isclose(vmin*(1+ratio/skew), bus)
        return vmax*(1+ratio*skew)

    floor = bound(5.15)
    assert 0 < peak-floor < .0041 and bound(5.25) > ABS_MAX
    assert vmax*5.50/vmin > ABS_MAX  # even exact resistors
    # Take the limit from below at the high trip. The forced VSAFE
    # sensitivity can still fail even with zero resistance error.
    exact = vmax*5.15/vmin
    pulse = pulse_response(exact, 6.5, 3, path, 0, 22, max(fast))
    assert pulse['pin_at_cutoff_V'] < ABS_MAX < pulse['equilibrium_V']
    return dict(exact_resistors_5p15_V=round(exact, 6), forced_step=pulse,
                ideal_5p15_V=round(floor, 6), ideal_5p25_V=round(bound(5.25), 6),
                improvement_ceiling_mV=round(1000*(peak-floor), 3))


def usb_limits(parts):
    """TI TPS25947 §6.5, §8.2.2.2. Independent resistor, leakage and comparator corners."""
    rise, fall = (1.183, 1.223), (1.076, 1.116)
    error = .001 + 60*25e-6  # 0.1% thin film, 25 ppm/K, 60 K from nominal
    leakage = (-1e-7, 1e-7)

    ladder = [ohms(parts[ref]) for ref in ('R12','R13','R15')]

    stress = .005

    def corners(drift):
        spread = (1-drift, 1+drift)
        for r,s,t,iu,io in product(spread, spread, spread, leakage, leakage):
            yield ladder[0]*r, ladder[1]*s, ladder[2]*t, iu, io

    def trips(edges, ov, drift=error):
        values = []
        for (a,b,c,iu,io),v in product(corners(drift), edges):
            # VBUS -- a -- UV -- b -- OV -- c -- GND. Positive leakage enters U3.
            vo = v if ov else (v-b*io)*c/(b+c)
            assert .5 < vo < 1.5  # specified leakage interval
            vu = vo+b*(vo/c+io)
            values.append(vu+a*(vo/c+io+iu))
        return min(values), max(values)

    limits = dict(ovlo_static_V=trips(rise, True), ovlo_release_V=trips(fall, True),
                  uvlo_static_V=trips(rise, False), uvlo_release_V=trips(fall, False),
                  ovlo_stress_V=trips(rise, True, stress), uvlo_stress_V=trips(rise, False, stress))
    assert limits['uvlo_static_V'][1] < 4.75 < 5.15 < limits['ovlo_static_V'][0]
    assert limits['uvlo_stress_V'][1] < 4.75 < 5.15 < limits['ovlo_stress_V'][0]
    assert limits['ovlo_static_V'][1] < limits['ovlo_stress_V'][1] < 5.5
    loading = ovlo_loading(corners(stress), rise)
    history = ovlo_history(corners(stress), rise, fall, limits['uvlo_stress_V'][1],
                           limits['ovlo_stress_V'])
    # Solve the same ladder for applied VBUS instead of comparator voltage.
    ov = [(v-a*iu-(a+b)*io)*c/(a+b+c)
          for (a,b,c,iu,io),v in product(corners(stress), (4.75,6.50))]
    assert .5 < min(ov) < max(ov) < 1.5
    r16 = ohms(parts['R16'])
    assert 549 <= r16*.98 < r16*1.02 <= 6650  # ILM resistor including drift
    imin, inom, imax = current_limit(ohms(parts['R14'])/1000)
    assert 70 < imin < inom < imax < 240
    peak = limits['ovlo_stress_V'][1]
    # Combine purchase tolerance with a separate ±20% temperature/life
    # sensitivity. This second factor is not a manufacturer guarantee.
    initial_low, initial_high = 47*.8, 47*1.2
    cmin, cmax = initial_low*.8, initial_high*1.2
    # KEMET T52X humidity criterion (p. 6, footnote 1 excludes T520A
    # from the alternate limits). Apply to initial capacitance separately.
    humidity = (initial_low*.95, initial_high*1.35)
    assert cmin > 22
    # Vishay CRCW-HP, endurance at 70 °C for 8000 h includes an
    # absolute 0.10 ohm term. Allow 2% for initial tolerance and TCR.
    r17 = ohms(parts['R17'])
    rlo, rhi = hp_limits(r17)
    rc = rlo*22
    assert (2.49*.94-.10)*22 < 50  # negative control for the single-RC design target
    # e-peas table 8 compares 0→5 V, whereas one RC reaches 63.2%.
    # Ideal 5.50 V step, zero ESR, no load, no parasitic overshoot.
    rise_us = rc*log(5.50/(5.50-5))
    assert rlo*cmin > rc > 50 and rise_us > 50
    # e-peas §6.8. Current is delivered to STO. Input draw can be higher.
    # +20% current, -.5% resistor and 4 mA other draw are test assumptions.
    r18 = ohms(parts['R18'])
    assert 370 < r18 < 3700
    nominal = 50/r18
    stressed = nominal*1.20/.995
    assert .0135 < nominal < stressed < .135 and stressed + .004 < INPUT_TEST
    required = max(3.60,4.20+.20) + INPUT_TEST*(rhi+.150) + .050
    power = (imax/1000)**2*rhi
    fault = (imax/1000)*(peak-rlo*imax/1000)
    max_charge = (4.75-4.40-.050)/(rhi+.150)
    assert 4.75-required > .080 and .055 < max_charge < .070 and power < .8*.33
    transient = startup_screen(peak, rlo, rhi, (22, cmax), imin/1000, imax/1000)
    humid = startup_screen(peak, rlo, rhi, humidity, imin/1000, imax/1000)
    # Minimum target, approximate biased pair, labels and high sensitivity.
    fast = (1.10, 1.72, 2.42, 2.42*1.10*1.15)
    pulse = overshoot_screen(limits['ovlo_static_V'][1], peak, rlo, cmin, fast)
    candidate = usb_filter.screen(peak, fast, ESR, INPUT_TEST, (rlo, rhi), hp_limits(2.7),
                                  current_limit(124)[0]/1000, humidity[1])
    return dict(usb_nominal_mA=round(nominal*1000,3), usb_cc_stress_mA=round(stressed*1000,3),
                usb_total_test_mA=round(INPUT_TEST*1000), usb_headroom_mV=round((4.75-required)*1000,2),
                ovlo_history=history, divider_only_floor=divider_floor(rise, stress, peak, rlo, fast),
                ladder_at_5V_uA=round(5e6/sum(ladder),2), ovlo_loading=loading,
                ov_pin_4p75_to_6p50_V=[round(v,5) for v in (min(ov),max(ov))],
                u17_limit_mA=[round(i,3) for i in (imin,inom,imax)],
                unpopulated_usb_filter=candidate,
                u17_startup=transient, u17_startup_humidity=humid, vin5_step=pulse,
                u17_cold=cold_start(parts, peak, rlo, humidity[1], imin/1000),
                usb_stress_max_charge_mA=round(max_charge*1000,2),
                u17_regulated_11ms_mJ=round(peak*imax*.011,3),
                downstream_subtrip_W=round(fault,3),
                c13_stress_uF=[round(c,2) for c in (cmin,cmax)],
                c13_low_stress_rc_us=round(rlo*cmin,3), c13_ideal_5V_at_22uF_us=round(rise_us,2),
                r17_limited_mW=round(power*1000,2), r17_regulated_11ms_mJ=round(power*11,3),
                c13_reverse_uJ=round(cmax*peak**2/2,1), r17_reverse_peak_W=round(peak**2/rlo,2),
                r17_reverse_equivalent_us=round(rlo*cmax/2,2),
                c13_humidity_reverse_uJ=round(humidity[1]*peak**2/2,1),
                r17_humidity_reverse_equivalent_us=round(rlo*humidity[1]/2,2),
                usb_screen_rc_us=round(rc, 3), usb_screen_min_V=round(required, 4),
                **{name:[round(x, 4) for x in pair] for name,pair in limits.items()})
