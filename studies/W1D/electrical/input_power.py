"""D2 USB input sensitivity calculations. See power.md for qualification limits."""
from itertools import product
from math import ceil, exp, log

# T520A at 100 kHz, a doubled sensitivity and a deliberately high ESR.
# Neither the test frequency nor the factor of two bounds a cable transient.
ESR = (0, .045, .090, .200)


def clamp_us(peak, rate, delay, series, cap, esr, limit, trigger, dt=2):
    """Longest continuous U17 current limit, ignoring latch-off. Units V, V/ms, µs, Ω, µF, A."""
    # Start the ideal U17 at UVLO + delay with C13 empty. A 70 mA
    # constant load starts at the first threshold crossing and stays on.
    vc = load = duration = longest = 0
    end = max(0, (peak-2.45)*1000/rate-delay) + 5000
    for n in range(ceil(end/dt)):
        safe = min(peak, 2.45 + (delay+n*dt)*rate/1000)
        current = min(limit, (safe-vc+esr*load)/(series+esr))
        if not load and vc+esr*current >= trigger:
            load = .070
            current = min(limit, (safe-vc+esr*load)/(series+esr))
        duration = duration + dt if current == limit else 0
        longest = max(longest, duration)
        vc += (current-load)*dt/cap
    assert duration == 0 and load > 0  # simulation ran through the transient
    return longest


def startup_screen(peak, rlo, rhi, cmax, imin, imax):
    """Sweep U3 ramp and delayed U17 connection. Compare to the ideal step solution."""
    results = []
    for trigger in (3.60, 0):
        # Low series R, no ESR and a fully ramped VSAFE give the hard-step case.
        # Current leaves regulation when vc reaches peak - rlo * imin.
        analytic = cmax*(trigger/imin + (peak-rlo*imin-trigger)/(imin-.070))
        for dt in (2, 1, .5):
            hard = clamp_us(peak, 1, 20000, rlo, cmax, 0, imin, trigger, dt)
            assert abs(analytic-hard) <= dt
        corners = product((4.75, peak), (.18, 2000/3900, 1), (0, 3000, 20000),
                          (rlo, rhi+.150), (22, cmax), ESR, (imin, imax))
        durations = [clamp_us(*corner, trigger) for corner in corners]
        longest = max(durations)
        assert abs(longest-analytic) <= 2
        results.append(dict(load_on_V=trigger, sweep_max_us=longest, step_us=round(analytic, 2),
                            cases=len(durations), at_least_3ms=sum(t >= 3000 for t in durations)))
    assert not results[0]['at_least_3ms'] and results[1]['at_least_3ms']
    # Solve the hard-step duration for the earliest charger onset at Cmax
    # and for maximum capacitance with a premature 70 mA load.
    early = (peak-rlo*imin)/(imin-.070)
    onset = (early-3000/cmax)/(1/(imin-.070)-1/imin)
    return dict(samples=results, step_min_onset_V=round(onset, 3),
                immediate_load_step_max_uF=round(3000/early, 2))


def overshoot_screen(initial, aged, rlo):
    """Synthetic VLIM step with C13 already charged. No active switch or cable model."""
    # Exact R17–ESR–C response at U4.15, including the instantaneous ESR step.
    def pin(base, pulse, esr, t):
        resistance = rlo+esr
        return base+(pulse-base)*(1-rlo/resistance*exp(-t/(resistance*22)))

    assert pin(initial, 6.5, 0, 0) == initial
    assert pin(initial, 6.5, .2, 0) > initial
    results = []
    for base, pulse, esr in product((initial, aged), (6., 6.5), ESR):
        voltage = pin(base, pulse, esr, 1.2)
        results.append(dict(start_V=round(base, 4), vlim_V=pulse, esr_ohm=esr,
                            vin5_at_1p2us_V=round(voltage, 4), exceeds_abs_max=voltage > 5.5))
    assert pin(aged, 6.5, .045, 1.2) < pin(aged, 6.5, .090, 1.2) < 5.5 < pin(aged, 6.5, .200, 1.2)
    # Invert the step response to expose sensitivity to cutoff time.
    delays = []
    for esr in ESR:
        resistance = rlo+esr
        delay = max(0, -22*resistance*log(resistance/rlo*(6.5-5.5)/(6.5-aged)))
        if delay:
            assert abs(pin(aged, 6.5, esr, delay)-5.5) < 1e-10
        else:
            assert pin(aged, 6.5, esr, 0) >= 5.5
        delays.append(dict(esr_ohm=esr, time_to_abs_max_us=round(delay, 3)))
    return dict(samples=results, stress_6p5V_step=delays)


def usb_limits():
    """TI TPS25947 §6.5, §8.2.2.2. Independent resistor, leakage and comparator corners."""
    rise, fall = (1.183, 1.223), (1.076, 1.116)
    error = .001 + 60*25e-6  # 0.1% thin film, 25 ppm/K, 60 K from nominal
    leakage = (-1e-7, 1e-7)

    def trips(edges, ov, drift=error):
        spread = (1-drift, 1+drift)
        values = []
        for r,s,t,iu,io,v in product(spread, spread, spread, leakage, leakage, edges):
            a,b,c = 31600*r, 2490*s, 10000*t
            # VBUS -- a -- UV -- b -- OV -- c -- GND. Positive leakage enters U3.
            vo = v if ov else (v-b*io)*c/(b+c)
            assert .5 < vo < 1.5  # specified leakage interval
            vu = vo+b*(vo/c+io)
            values.append(vu+a*(vo/c+io+iu))
        return min(values), max(values)

    limits = dict(ovlo_static_V=trips(rise, True), ovlo_release_V=trips(fall, True),
                  uvlo_static_V=trips(rise, False), uvlo_release_V=trips(fall, False),
                  ovlo_stress_V=trips(rise, True, .005), uvlo_stress_V=trips(rise, False, .005))
    assert limits['uvlo_static_V'][1] < 4.75 < 5.15 < limits['ovlo_static_V'][0]
    assert limits['uvlo_stress_V'][1] < 4.75 < 5.15 < limits['ovlo_stress_V'][0]
    assert limits['ovlo_static_V'][1] < limits['ovlo_stress_V'][1] < 5.5
    assert 549 <= 6490*.98 < 6490*1.02 <= 6650  # ILM resistor including drift
    # TI TPS2553-1 §8.3, equations 1–3 with R14 in kΩ. Include ±2% total
    # for the programming resistor. Peak current before regulation is unknown.
    lo, hi = 133*.98, 133*1.02
    assert 20 <= lo < hi <= 210
    imin = 25230 / hi**1.016
    inom = 23950 / 133**.977
    imax = 22980 / lo**.94
    assert 70 < imin < inom < imax < 240
    peak = limits['ovlo_stress_V'][1]
    # Combine purchase tolerance with a separate ±20% temperature/life
    # sensitivity. This second factor is not a manufacturer guarantee.
    cmin, cmax = 47*.8*.8, 47*1.2*1.2
    assert cmin > 22
    # Vishay CRCW-HP, endurance at 70 °C for 8000 h includes an
    # absolute 0.10 ohm term. Allow 2% for initial tolerance and TCR.
    rlo, rhi = 3.60*.94-.10, 3.60*1.06+.10
    rc = rlo*22
    assert (2.49*.94-.10)*22 < 50  # negative control for the single-RC design target
    # e-peas table 8 compares 0→5 V, whereas one RC reaches 63.2%.
    # Ideal 5.50 V step, zero ESR, no load, no parasitic overshoot.
    rise = rc*log(5.50/(5.50-5))
    assert rlo*cmin > rc > 50 and rise > 50
    required = max(3.60,4.20+.20) + .070*(rhi+.150) + .050
    power = (imax/1000)**2*rhi
    fault = (imax/1000)*(peak-rlo*imax/1000)
    max_charge = (4.75-4.40-.050)/(rhi+.150)
    assert required < 4.75 and .070 < max_charge < .075 and power < .33
    transient = startup_screen(peak, rlo, rhi, cmax, imin/1000, imax/1000)
    pulse = overshoot_screen(limits['ovlo_static_V'][1], peak, rlo)
    return dict(u17_limit_mA=[round(i,3) for i in (imin,inom,imax)],
                u17_startup=transient, vin5_step=pulse,
                usb_stress_max_charge_mA=round(max_charge*1000,2),
                u17_regulated_11ms_mJ=round(peak*imax*.011,3),
                downstream_subtrip_W=round(fault,3),
                c13_stress_uF=[round(c,2) for c in (cmin,cmax)],
                c13_low_stress_rc_us=round(rlo*cmin,3), c13_ideal_5V_at_22uF_us=round(rise,2),
                r17_limited_mW=round(power*1000,2), r17_regulated_11ms_mJ=round(power*11,3),
                c13_reverse_uJ=round(cmax*peak**2/2,1), r17_reverse_peak_W=round(peak**2/rlo,2),
                r17_reverse_equivalent_us=round(rlo*cmax/2,2),
                usb_screen_rc_us=round(rc, 3), usb_screen_min_V=round(required, 4),
                **{name:[round(x, 4) for x in pair] for name,pair in limits.items()})
