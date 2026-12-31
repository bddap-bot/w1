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


def screen(sto_min, lcd_max, efficiency, main_test_ma):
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
    assert steady(source, pre*1.01, 0, overhead) > arm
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
    return dict(scope='Hypothesis only. Separate converter, controller and switched panel.',
                demand_mA=output*1000, warning_V=warning, minimum_V=vin_min,
                high_release_V=release, max_4ms_feed_uJ=round(4000*feed_w,3),
                precharge_mA=round(cold*1000,3), required_us=window,
                shutdown_uJ=round(watts*window,4), feed=paths, cold_start=starts, banks=rows)
