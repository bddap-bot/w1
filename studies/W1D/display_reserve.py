"""Independent regulated LCD supply trade study. No D2 hardware change.

All power and timing budgets are hypotheses, not measurements or guaranteed
component limits. Units are V, A, W, ohms, us, uF, uJ unless labeled otherwise.
See power.md for the proposed sequence, test limits and manufacturer evidence.
"""
from math import isclose, log, log1p, sqrt


def steady(source, ohms, watts, overhead):
    """Higher voltage root for a constant-power converter behind a resistor."""
    unloaded = source - overhead*ohms
    disc = unloaded**2 - 4*ohms*watts
    if unloaded <= 0 or disc < 0:
        return None
    v = (unloaded + sqrt(disc))/2
    assert isclose((source-v)/ohms, overhead+watts/v)
    return v


def short_time(cap, start, end, watts, path):
    """Loss of reverse isolation into a short, with fixed additional power.

    Integrate d(V²)/dt = -2*(watts + V²/path)/cap from start to end.
    Does not model a short on the local reserve itself.
    """
    return .5*cap*path*log1p((start**2-end**2)/(end**2+watts*path))


def ramp(cap, cout, arm, source, ohms, target, efficiency, overhead_w, *,
         step=125, lump=False, cut=None, track=False, dt=.5):
    """Hypothetical TPS63900 start. The glass stays disconnected throughout.

    Integrate the input bank energy with a resistive feed. Use TI's typical
    enable delay, initial 500 us phase and 100 mV steps. Compare smoothed
    charging against debiting all capacitor energy at each step's end.
    """
    count = round((target-1.8)*10)
    assert isclose(1.8+count/10, target)
    finish = 2000 + count*step + 125
    v, previous, low, at = arm, 0, arm, 0
    for i in range(1, round(finish/dt)+1):
        t = i*dt
        if t < 2000:
            u = 0 if lump else max(0, (t-1500)*1.8/500)
        else:
            n = (t-2000)/step
            u = min(target, 1.8 + (int(n) if lump else n)/10)
        feed = 0 if cut is not None and t > cut else v*(source-v)/ohms
        load = overhead_w + .003*((previous+u)/2 if track else target)/efficiency
        debit = .5*cout*(u*u-previous*previous)/efficiency
        v = sqrt(v*v+2*((feed-load)*dt-debit)/cap)
        if v < low:
            low, at = v, t
        previous = u
    return low, at, v


def startup_sweep(arm, source, ohms, target, efficiency, overhead_w, guard):
    params = (arm, source, ohms, target, efficiency, overhead_w)
    rows = []
    for cap, cout in ((68, 20), (100, 20), (150, 33), (220, 33), (220, 47)):
        for step in (100, 125, 150):
            for lump in (False, True):
                low, at, end = ramp(cap, cout, *params, step=step, lump=lump)
                fine = ramp(cap, cout, *params, step=step, lump=lump, dt=.25)
                assert abs(low-fine[0]) < .0001 and abs(end-fine[2]) < .0001
                rows.append(dict(reserve_uF=cap, output_uF=cout, step_us=step, lump=lump,
                                 minimum_V=round(low, 6), time_us=at, final_V=round(end, 6),
                                 above_guard=low > guard))
    typical = rows[2]
    assert typical['step_us'] == 125 and not typical['lump']
    assert typical['minimum_V'] < guard < typical['final_V']
    assert typical['time_us'] == 3875
    tracking = ramp(68, 20, *params, track=True)[0]
    assert tracking > guard
    # No abort action. Force completion with zero feed after source loss.
    # Source loss still has to inhibit glass enable, regardless of result.
    cuts = list(range(0, 4001, 125))
    lows = [ramp(100, 20, *params, cut=t)[0] for t in cuts]
    cost = .5*20*target**2/efficiency + 4000*(overhead_w + .003*target/efficiency)
    assert isclose(.5*100*(arm**2-lows[0]**2), cost)
    assert all(x < y for x, y in zip(lows, lows[1:]))
    assert isclose(lows[-1], ramp(100, 20, *params)[0])
    assert lows[27] < guard < lows[28]
    return dict(ramps=rows, tracking_V=round(tracking, 6),
                loss_100uF_20uF=[dict(cut_us=t, minimum_V=round(v, 6))
                                 for t, v in zip(cuts, lows)])


def screen(sto_min, lcd_max, efficiency, main_test_ma, low_rail):
    # Precharge separately. Close a parallel bypass only after precharge.
    # Keep it in circuit for normal operation. No credit for host scheduling.
    source, full = sto_min-.10, 4.20
    pre, arm = 180, 3.05
    overhead, output = .001, .010
    demand = lcd_max*output/efficiency
    trip, release = 2.50*1.015, 2.50*1.015+.125
    vin_min = 1.90
    # Stress detection by assuming 10% extra loss after the low threshold.
    # This is not a guarantee on how late a real monitor can respond.
    warning = 2.50*.985*.90
    window = 600
    watts = demand+warning*overhead
    assert source > arm > release > trip > warning > vin_min
    assert steady(source, pre*1.01, demand, overhead) is None
    ceiling = steady(source, pre*1.01, 0, overhead)
    assert ceiling > arm
    # The lowest detector threshold must still meet the arm requirement.
    # Its highest must be strictly below the precharge asymptote.
    tolerance = (ceiling-arm)/(ceiling+arm)
    assert .005 < tolerance < .015
    high = arm*1.005/.995
    assert high < ceiling < arm*1.015/.985
    arm_ms = -pre*1.01*68*log1p(-high/ceiling)/1000
    assert steady(source, pre*1.01, 0, .0013) < arm
    cold = full/(pre*.99)
    paths = []
    for bypass in (39, 47, 56):
        r = pre*bypass/(pre+bypass)
        v = steady(source, r*1.01, demand, overhead)
        assert v is not None
        low_r = r*.99
        currents = [(full-u)/low_r for u in (arm, vin_min, 0)]
        assert cold < currents[0] < currents[1] < currents[2]
        paths.append(dict(bypass_ohm=bypass, loaded_V=round(v,5),
                          above_release=v > release, above_trip=v > trip,
                          steady_mA=round(1000*(overhead+demand/v),3),
                          handoff_mA=round(1000*currents[0],3),
                          hot_reconnect_mA=round(1000*currents[1],3),
                          stuck_bypass_mA=round(1000*currents[2],3),
                          main_plus_handoff_mA=round(main_test_ma + 1000*currents[0],3)))
    assert [p['above_trip'] for p in paths] == [True, True, False]
    assert [p['above_release'] for p in paths] == [True, False, False]

    # Give no credit for incoming energy during auxiliary soft start.
    # Include the controller, regulator output and switched glass capacitors.
    # Assume a bounded total cost per joule stored, including switch losses.
    # Also compare with the largest possible steady feed at this source
    # corner, over any trajectory constrained to stay at or above release.
    # The parabola v*(source-v)/R decreases above source/2.
    run_r = pre*39/(pre+39)
    assert release > source/2
    feed_w = release*(source-release)/(run_r*1.01)
    starts = []
    for cout in (20, 33, 47):
        startup = (.5*cout*lcd_max**2 + 4000*.003*lcd_max)/efficiency + 4000*full*overhead
        need = 2*startup/(arm**2-release**2)
        assert isclose(.5*need*(arm**2-release**2), startup)
        extra = max(0, startup - .5*68*(arm**2-release**2))
        starts.append(dict(output_uF=cout, startup_uJ=round(startup,3),
                           reserve_min_uF=round(need,3), feed_needed_with_68uF_uJ=round(extra,3),
                           exceeds_4ms_feed=extra > 4000*feed_w))
    assert [s['exceeds_4ms_feed'] for s in starts] == [False, True, True]
    # Use the 39-ohm path for the short. The blocked case models a complete
    # source loss with no reverse current at all after reaching warning.
    path = .99*run_r
    rows = []
    for cap in (33, 47, 68, 100, 150, 220):
        offered = .5*cap*(warning**2-vin_min**2)
        blocked = offered/watts
        shorted = short_time(cap, warning, vin_min, watts, path)
        assert isclose(short_time(cap, warning, vin_min, 0, path), cap*path*log(warning/vin_min))
        assert isclose(short_time(cap, warning, vin_min, watts, 1e9), blocked, rel_tol=1e-6)
        assert 0 < shorted < blocked
        charging = -pre*1.01*cap*log1p(-arm/(source-pre*1.01*overhead))
        rows.append(dict(reserve_uF=cap, precharge_ms=round(charging/1000,3),
                         usable_uJ=round(offered,3), blocked_us=round(blocked,2),
                         shorted_us=round(shorted,2), hold_budget=blocked >= window,
                         short_budget=shorted >= window))
    assert [row['hold_budget'] for row in rows] == [False, True, True, True, True, True]
    assert [row['short_budget'] for row in rows] == [False, False, False, False, False, True]
    assert 150 < starts[0]['reserve_min_uF'] < 220 < starts[1]['reserve_min_uF']
    transient = startup_sweep(arm, source, run_r*1.01, lcd_max, efficiency,
                              full*overhead, release)
    # Alternative staged connection. Do not double count the switched caps
    # in the converter ramp. Assume a fully recharged bus before each step.
    glass = []
    for local in (1, 1.2):
        bus = 20
        both = low_rail*bus/(bus+2*local)
        digital = low_rail*bus/(bus+local)
        analog = low_rail*(bus+local)/(bus+2*local)
        assert both < 2.7 < digital < analog
        glass.append(dict(each_uF=local, simultaneous_V=round(both, 5),
                          digital_V=round(digital, 5), analog_V=round(analog, 5),
                          switch_input_uJ=round(2*local*lcd_max**2/efficiency, 3)))
    return dict(scope='Hypothesis only. Separate converter, controller and switched panel.',
                arm_ceiling_V=round(ceiling, 5), arm_tolerance_pct=round(tolerance*100, 5),
                precharge_68uF_high_ms=round(arm_ms, 3), transient=transient, glass=glass,
                demand_mA=output*1000, warning_V=warning, minimum_V=vin_min,
                high_release_V=release, max_4ms_feed_uJ=round(4000*feed_w,3),
                precharge_mA=round(cold*1000,3), required_us=window,
                shutdown_uJ=round(watts*window,4), feed=paths, cold_start=starts, banks=rows)
