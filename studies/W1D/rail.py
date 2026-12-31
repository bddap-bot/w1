"""W1D analytical screen for https://github.com/bddap-bot/w1/issues/4.

References for the component limits, distinct from the assumed design margins
https://www.ti.com/lit/ds/symlink/tps63900.pdf §§6.3, 6.5, 7.3.3, 8.2.2.3
https://www.ti.com/lit/ds/symlink/tps3840.pdf Electrical Characteristics
Sharp LS013B7DH03 LD-2023X05 table 6-1 and figure 6-2-2.
"""
from math import ceil, isclose, sqrt

import display_reserve

LCD_MIN, TARGET, LCD_MAX = 2.7, 3.0, 3.3
OUT_R = 0.10
STATIC = TARGET * 0.02 + 0.025
ROOM = min(TARGET - LCD_MIN, LCD_MAX - TARGET) - STATIC
TARGET_UF = 33
CAPS_UF = (10, 15, 22, TARGET_UF)
# Simultaneous test allowances in mA. Do not interpret as measured maxima.
BASE_MA, SENSOR_MA, ALS_MA, LCD_MA = 45, 4, 1, 3
IR_TX_MA, WHITE_MA, IR_RX_MA, DRIVE_RESERVE_MA = 20, 5, 1, 4
BUS_OHMS = (10000, 2200)  # Each side of the switched sensor bus.
MOTION_OHMS, RGB_OHMS = 10000, 2200
SENSOR_UF, IR_UF, STRESS_UF = 7, .30, 11.5
# R2–R4 are the three keys. SD_SW is driven by the microphone.
GPIO_PULLS = (5, 6, 7, 22, 29, 31, 35, 40, 41, 53, 54)
PULLS = (*GPIO_PULLS, 2, 3, 4, 32)


def short_ma(ohms):
    """V3 upper limit and 1% low resistor. Ignore all pin and LED drops."""
    return 1000 * LCD_MAX / (.99 * ohms)


def bus_current_ma():
    return 2 * sum(map(short_ma, BUS_OHMS))


def all_buses_ma():
    return bus_current_ma() + 2 * short_ma(MOTION_OHMS)


def gpio_ma(rgb_ohms):
    # Either side may sink I²C. Assign both buses to U1 at the same time.
    return (3 * short_ma(rgb_ohms) + all_buses_ma() + short_ma(1000)
            + len(GPIO_PULLS) * short_ma(100000))


def check_loads(parts):
    # A reset assertion stops normal execution. No attached debugger or AUX loads.
    def values(numbers, value):
        for number in numbers:
            ref = f'R{number}'
            assert parts[ref].value.split()[0] == value, ref

    values(PULLS, '100k')
    values((37,), '1M')
    values((26, 27, 49, 50), '10k')
    values((42, 43, 44, 51, 52), '2k2')
    values((45,), '1k')
    assert (MOTION_OHMS, RGB_OHMS) == BUS_OHMS == (10000, 2200)
    assert {ref for ref,p in parts.items() if ref.startswith('C') and
            set(p.nets.values()) & {'IR3','IR_FILT'}} == {'C42'}
    assert parts['C42'].value == '220n' and .22 * 1.20 <= IR_UF
    assert sensor_bank_uf(parts) * 1.20 <= SENSOR_UF
    assert gpio_ma(RGB_OHMS) < 15 < gpio_ma(1000)


def sensor_bank_uf(parts):
    # Include the compass reference capacitor even though it charges indirectly.
    refs = {ref for ref,p in parts.items() if ref.startswith('C') and 'SENS' in p.nets.values()}
    assert refs == {'C28','C31','C32','C34','C35','C36','C37','C38'}
    return sum(nominal_uf(parts[ref]) for ref in sorted(refs | {'C33'}))


def nominal_uf(part):
    value = part.value.split()[0]
    if value.endswith('n'):
        return float(value[:-1])/1000
    assert value.count('u') == 1, part
    return float(value.replace('u','.'))


def direct_caps(parts, net):
    """Count all fitted bypasses, whether the external peripheral is present or not."""
    result = {}
    for ref, part in parts.items():
        if ref.startswith('C') and net in part.nets.values():
            assert set(part.nets.values()) == {net, 'GND'}, (ref, part)
            result[ref] = nominal_uf(part)
    return result


RGB_MA = ceil(3 * short_ma(RGB_OHMS))
PULL_MA = ceil(len(PULLS) * short_ma(100000) + short_ma(1000000))
SOUNDER_MA = ceil(short_ma(1000))
D2_ON_MA = (BASE_MA + SENSOR_MA + ALS_MA + LCD_MA + RGB_MA + PULL_MA
            + ceil(all_buses_ma()) + SOUNDER_MA + IR_TX_MA + WHITE_MA
            + IR_RX_MA + DRIVE_RESERVE_MA)
INRUSH_MA = ceil((SENSOR_UF + IR_UF) * 2.3)
D2_SLOW_MA = D2_ON_MA + ceil(SENSOR_UF + IR_UF)
D2_PEAK_MA = D2_ON_MA + INRUSH_MA
STRESS_SLOW_MA = D2_ON_MA + ceil(STRESS_UF + IR_UF)
STRESS_FAST_MA = D2_ON_MA + ceil((STRESS_UF + IR_UF) * 2.3)
STEPS_MA = (20, BASE_MA, D2_ON_MA, 100, D2_SLOW_MA, STRESS_SLOW_MA,
            D2_PEAK_MA, STRESS_FAST_MA, 127)
TIMES_US = (10, 25, 50)
EFFICIENCY = 0.80
TRIP_HIGH = 3.30 * 1.015
RESTART_HIGH = TRIP_HIGH + 0.225
VIN_RESERVE = 0.025
RUN_MIN = TRIP_HIGH + VIN_RESERVE
PATHS = (0.25, 0.5, 1.0)
STO_TEST_MA = 160


def converter_input_ma(load_ma):
    # Steady equivalent only. Does not bound switch peaks or startup.
    return load_ma * LCD_MAX / EFFICIENCY / RUN_MIN


def biased_uf(nominal, volts, loss):
    """Interpolate approximate TDK graph readings from power.md, without extrapolation."""
    for (a, low), (b, high) in zip(loss, loss[1:]):
        if a <= volts <= b:
            percent = low + (high-low)*(volts-a)/(b-a)
            return nominal*(1-percent/100)
    raise ValueError(f'No DC bias data for {volts} V')


# Approximate differential capacitance losses from the TDK plots in power.md.
OUTPUT_CAPS = {
    'C20': (47, [(0,0),(1.25,12),(2,31),(2.50,42),(3.15,51),(4,62)]),
    'C21': (100, [(0,0),(1,5.5),(2,28),(3.15,51),(4,62)]),
}


def converter_caps(v3):
    cin = biased_uf(10, 4.13, [(4,17),(5,24)])
    return cin, *(biased_uf(uf, v3, loss) for uf, loss in OUTPUT_CAPS.values())


def curve_integral(samples):
    """Integrate dQ = C(V) dV and dE = V dQ in uC and uJ.

    For piecewise-linear differential capacitance the trapezoid rule for
    charge and Simpson's rule for energy are exact on each interval.
    """
    assert len(samples) >= 2
    q = e = 0.
    for (left, a), (right, b) in zip(samples, samples[1:]):
        assert 0 <= left < right and min(a, b) > 0
        width = right-left
        q += width*(a+b)/2
        e += width*(left*a+(left+right)*(a+b)+right*b)/6
    return q, e


def storage_reserve(caps):
    """Panel dark, pack absent. Vary only C16 to isolate the effect of bias."""
    assert caps['C16'] == 47
    rest = caps['C17'] + caps['C19']
    # Murata GRM188R60J476ME15 typical graph. See power.md.
    curve = [(3.30, 13.5), (3.50, 12.5), (4.00, 11), (4.13, 10.5)]
    q, e = curve_integral([(v, c+rest) for v, c in curve])
    lo, hi = curve[0][0], curve[-1][0]
    # Independent constant-capacitance bounds and mean discharge voltage.
    assert (hi-lo)*(rest+10.5) < q < (hi-lo)*(rest+13.5)
    assert lo < e/q < (lo+hi)/2
    return q, e


def ramp_cost(caps, volts):
    """Charge the direct V3 bank, applying bias curves to C20 and C21."""
    rest = sum(uf for ref,uf in caps.items() if ref not in OUTPUT_CAPS)
    q, e = rest*volts, .5*rest*volts**2
    for ref,(nominal,curve) in OUTPUT_CAPS.items():
        assert caps[ref] == nominal and 0 < volts <= curve[-1][0]
        ends = [v for v,_ in curve if v < volts] + [volts]
        dq, de = curve_integral([(v, biased_uf(nominal, v, curve)) for v in ends])
        q += dq
        e += de
    return q, e


def envelope(amps, uf, us):
    # Full signed charge error is bounded by step current times equivalent time.
    swing = STATIC + amps * (OUT_R + us / uf)
    return TARGET - swing, TARGET + swing


def time_limit(amps, uf):
    return uf * (ROOM / amps - OUT_R)


def cap_needed(amps, us):
    return us / (ROOM / amps - OUT_R)


def display_shutdown():
    """Optimistic lower bounds for loss of U6 output during a load step.

    Keep the simultaneous load, including C20/C21 ESR and distribution.
    No extra regulator charge, early warning or credit for load shedding.
    This cannot predict the actual rail, controller latency or panel state.
    """
    ma, prior = max(STEPS_MA), max(TIMES_US)
    a = ma / 1000
    floor, _ = envelope(a, TARGET_UF, prior)
    remaining = max(0., time_limit(a, TARGET_UF)-prior)
    # Guard against using the full discharge interval a second time.
    assert isclose(remaining, max(0., (floor-LCD_MIN)*TARGET_UF/a))

    # 500 kHz, 8 us setup, 3 hold and 8 deselected. One two-byte
    # clear, or finish a selected 20-byte line first. T6 is independent.
    def selected(count):
        return 8 + count*8/.5 + 3

    clear = selected(2)
    line = selected(20)+8
    # Keep DISP high for T7 (one SCLK period) after deselection.
    # The planned path requests extra clear guards, RTC STOP and T6.
    # Even this minimum excludes waiting for a fresh inversion tick.
    t7 = 1 / .5
    # nRF adapter wraps the hardware pulse in the BSP's setup and hold
    # waits. Allow 1 us after STOP and 3 to drain PPI before SHUTDOWN.
    pulse = 16 + 2*8/.5 + 12  # TIMER3 START through COMPARE2
    planned = 30 + 8 + 1 + pulse + 3 + 3 + 8 + 30 + 64 + 35
    budgets = dict(controls_low_only=30, ideal_clear_and_low=clear+t7+30,
                   finish_line_clear_and_low=line+clear+t7+30,
                   planned_after_tick_min=planned)
    cases = {}
    for name, duration in budgets.items():
        needed = cap_needed(a, prior+duration)
        assert isclose(envelope(a, needed, prior+duration)[0], LCD_MIN)
        assert envelope(a, .99*needed, prior+duration)[0] < LCD_MIN
        cases[name] = dict(after_loss_us=duration, effective_uF=round(needed,3),
                           insufficient=remaining < duration)
    return dict(stress_mA=ma, prior_deficit_us=prior, target_uF=TARGET_UF,
                initial_V=round(floor,6), remaining_us=round(remaining,4),
                lower_bounds=cases)


def isolated_display(csto, full, trip, charge_a):
    """Counterfactual LDO and independent LCD controller, not fitted.

    Units V, A, us, uF, uC, uJ. Constant capacitances. For a linear
    regulator at least one input coulomb is needed per output coulomb.
    For the main switching regulator use the most favorable energy per
    input coulomb, not the supervisor threshold voltage.
    """
    start, amps, deadline = 2.90, .010, 600
    room = start - amps*OUT_R - LCD_MIN
    load = amps*deadline
    minimum = load/room
    assert isclose(start - amps*OUT_R - load/minimum, LCD_MIN)
    # Charged STO, USB present, no pack current, no solar. Start both
    # rails from zero. Ignore all loads and conversion losses at startup.
    released = csto*(full-trip)
    main = .5*TARGET_UF*TARGET**2/full
    rows = []
    for us in (2000, 4000):
        total = released + us*charge_a
        upper = (total-main)/start
        assert isclose(upper*start+main, total)
        rows.append(dict(deadline_us=us, offered_uC=round(total,3),
                         lcd_upper_uF=round(upper,3), overlap=upper >= minimum))
    cases = []
    for cap in (minimum, 33, 47):
        surplus = cap*room - load
        earliest = max(0, (main+cap*start-released)/charge_a)
        assert isclose(main+cap*start, released+earliest*charge_a)
        cases.append(dict(effective_uF=round(cap,3), lcd_start_uC=round(cap*start,3),
                          spare_shutdown_uC=round(surplus,3), earliest_us=round(earliest,1)))
    assert 30.15 < minimum < 30.16 and 26.96 < rows[0]['lcd_upper_uF'] < 26.97
    assert [row['overlap'] for row in rows] == [False, True]
    assert cases[1]['spare_shutdown_uC'] == .567 and cases[2]['spare_shutdown_uC'] == 3.353
    assert 2000 < cases[0]['earliest_us'] < cases[-1]['earliest_us'] < 4000
    return dict(main_minimum_uC=round(main,3), shutdown_min_uF=round(minimum,3),
                startup_bounds=rows, trial_banks=cases)


def regulated_display():
    return display_reserve.screen(RUN_MIN, LCD_MAX, EFFICIENCY, STO_TEST_MA, TARGET-STATIC)


def loaded(voc, ohms, watts):
    # High-voltage branch of V = Voc - R * P / V.
    d = voc**2 - 4 * ohms * watts
    return (voc + sqrt(d)) / 2 if voc > 0 and d >= 0 else None


def ocv_floor(ohms, watts):
    return RUN_MIN + ohms * watts / RUN_MIN


def check():
    assert isclose(biased_uf(10, 4.5, [(4,17),(5,24)]), 7.95)
    assert all(0 < top < mid < low for low,mid,top in
               zip(*(converter_caps(v)[1:] for v in (LCD_MIN,TARGET,LCD_MAX))))
    assert D2_ON_MA <= 100 < D2_SLOW_MA < D2_PEAK_MA <= STRESS_FAST_MA <= 127
    assert STRESS_SLOW_MA > D2_SLOW_MA
    assert converter_input_ma(max(STEPS_MA)) + 1 < STO_TEST_MA  # 1 mA for other STO loads
    assert time_limit(D2_ON_MA / 1000, 22) < 50
    # Preserve the failing 22 uF control. The 33 uF target is a charge
    # budget only, not proof of converter stability.
    assert max(cap_needed(i / 1000, 50) for i in STEPS_MA) < TARGET_UF
    assert isclose(time_limit(0.100, 22), 45.1)
    assert isclose(cap_needed(0.100, 25), 25 / 2.05)
    for ma in STEPS_MA:
        a = ma / 1000
        for uf in CAPS_UF:
            us = time_limit(a, uf)
            lo, hi = envelope(a, uf, us)
            assert isclose(lo, LCD_MIN) and isclose(hi, LCD_MAX)
            assert isclose(cap_needed(a, us), uf)
            assert envelope(a, uf, us + 1)[0] < LCD_MIN
            assert envelope(a, uf, us - 1)[1] < LCD_MAX
    shutdown = display_shutdown()
    # Keep the failed 33 uF case visible. Passing the ordinary step cannot
    # qualify shutdown. Update these expectations when changing hardware.
    assert 2.56 < shutdown['remaining_us'] < 2.57
    cases = shutdown['lower_bounds']
    assert all(c['insufficient'] for c in cases.values())
    assert 78.46 < cases['ideal_clear_and_low']['effective_uF'] < 78.48
    assert cases['ideal_clear_and_low']['after_loss_us'] == 75
    assert cases['finish_line_clear_and_low']['after_loss_us'] == 414
    assert cases['planned_after_tick_min']['after_loss_us'] == 242
    assert 183.30 < cases['planned_after_tick_min']['effective_uF'] < 183.32
    assert loaded(3.3, 0, 0.4) == 3.3
    assert loaded(3.3, 10, 0.4) is None
    for r in PATHS:
        for ma in STEPS_MA:
            p = ma / 1000 * LCD_MAX / EFFICIENCY
            assert isclose(loaded(ocv_floor(r, p), r, p), RUN_MIN)


def display_bias(parts):
    currents = []
    for ref, net, duty in [('R6', 'LCD_DISP', 1), ('R7', 'LCD_VCOM', 0.5)]:
        resistor = parts[ref]
        assert set(resistor.nets.values()) == {net, 'GND'}
        value = resistor.value.split()[0]
        ohms = float(value[:-1]) * {'k': 1e3, 'M': 1e6}[value[-1]]
        currents.append(1e6 * TARGET * duty / ohms)
    return currents


def report():
    from electrical.design import design

    _, parts = design()
    check_loads(parts)
    assert set(parts['R45'].nets.values()) == {'PIEZO','BUZZ'}
    disp, vcom = display_bias(parts)
    days = .150 * 3.7 * .9 / ((disp + vcom) * 1e-6 * TARGET * 24)
    print(f"""LCD bias at {TARGET:.1f} V with DISP high and EXTCOMIN at 50% duty.
R6 {disp:.2f} uA, R7 {vcom:.2f} uA. Two pulls alone {days:.1f} days at
150 mAh, 3.7 V, 90% conversion. Excludes all other loads and solar.
""")
    assert [parts[ref].value for ref in ('C19','C20','C21')] == ['10u','47u','100u']
    print("TDK candidate estimates from power.md. Typical curves only. No qualification.")
    print("Screen multiplies separate bias, low tolerance and temperature factors.")
    cin = converter_caps(TARGET)[0]
    print(f"C19 at 4.13 V approx. {cin:.1f} uF, {cin*.9*.85:.1f} uF with -10% and -15%.")
    print("V3 V   C20 uF  C21 uF  pair uF   -20% and -15%   further -5% assumed")
    for v in (LCD_MIN, TARGET, LCD_MAX):
        _,c20,c21 = converter_caps(v)
        pair = c20+c21
        screen = pair*.8*.85
        print(f"{v:.1f}  {c20:7.1f} {c21:7.1f} {pair:8.1f} {screen:15.1f} {screen*.95:19.1f}")
    print(f"Verify at least {TARGET_UF} uF across bias, lot, temperature and life before release.\n")
    print(f"""W1D #4 analytical bounds. No measurements or converter waveform simulation.
TPS63900, 3.0 V, 2.2 uH, unrestricted input setting, {TARGET_UF} uF effective target.
TI specifies +/-1.5% at 1 mA, 10 uF effective, 2.2 uH. Here assume +/-2%
DC across loads plus 25 mV peak ripple and 0.10 ohm total ESR + distribution.
3 V rail target window 2.7-3.3 V from the D2 LCD.
Count only effective unswitched output capacitance on the 3 V rail.
Simultaneous idle-to-load and release steps, no firmware scheduling credit.
20 mA is a light-load comparison. U1 with LDO gets {BASE_MA} mA.
Add {SENSOR_MA} mA sensors and microphone, {ALS_MA} mA U12, {LCD_MA} mA display,
{all_buses_ma():.3f} mA rounded up for all six I2C pull-ups held low,
{PULL_MA} mA other pulls, {RGB_MA} mA RGB and {SOUNDER_MA} mA BZ1.
GPIO subtotal {gpio_ma(RGB_OHMS):.3f} mA before dynamic logic and edge effects.
Allow {IR_TX_MA} mA IR TX held on, {WHITE_MA} mA white light, {IR_RX_MA} mA receiver
and {DRIVE_RESERVE_MA} mA drive and startup reserve. Total {D2_ON_MA} mA.
SENS {sensor_bank_uf(parts):.2f} uF and IR 0.22 uF plus 20% rounded to
{SENSOR_UF} + {IR_UF} uF give simultaneous steps {D2_SLOW_MA}/{D2_PEAK_MA} mA
at 1/2.3 V/ms. At {STRESS_UF} + {IR_UF} uF the steps are {STRESS_SLOW_MA}/{STRESS_FAST_MA} mA.
Startup exceeds the 100 mA sustained test level. Exercise repeated switching
and 127 mA steps. No safe repetition rate or peak duration is established.
Equivalent us = worst accumulated deficit or surplus charge / load step,
including loop latency and current ramp. Durations below are hypothetical.
3 V load = 3.0 +/- (0.085 + step_A * (0.10 + equivalent_us / effective_uF)).

 mA  uF  limit_us   10 us range V    25 us range V    50 us range V""")
    for ma in STEPS_MA:
        a = ma / 1000
        for uf in CAPS_UF:
            print(f"{ma:3} {uf:3} {time_limit(a, uf):9.2f}", end="")
            for us in TIMES_US:
                lo, hi = envelope(a, uf, us)
                flag = "*" if lo < LCD_MIN or hi > LCD_MAX else " "
                print(f"   {lo:.3f}-{hi:.3f}{flag}", end="")
            print()
    print("* exceeds 3 V target range. Effective uF required by the step alone")
    for ma in STEPS_MA[2:]:
        print(f"{ma} mA  ", "  ".join(
            f"{us} us -> {cap_needed(ma / 1000, us):.3f} uF" for us in TIMES_US))
    shutdown = display_shutdown()
    print(f"""
LCD shutdown at {shutdown['stress_mA']} mA after {shutdown['prior_deficit_us']} us equivalent deficit.
At {TARGET_UF} uF, {shutdown['initial_V']:.6f} V leaves {shutdown['remaining_us']:.4f} us to {LCD_MIN} V.
Minimum effective capacitance including prior deficit. No detection or CPU overhead.""")
    for name, case in shutdown['lower_bounds'].items():
        flag = 'SHORTFALL' if case['insufficient'] else 'requires timing proof'
        print(f"{name:29} {case['after_loss_us']:5.1f} us {case['effective_uF']:8.3f} uF  {flag}")
    trial = regulated_display()
    print(f"""
Unfitted independent LCD supply, 180 ohm precharge then parallel bypass.
{trial['required_us']} us shutdown requires {trial['shutdown_uJ']:.3f} uJ in this screen.
Minimum source corner, 39 ohm bypass, at most {trial['max_4ms_feed_uJ']:.3f} uJ in 4 ms above release.
Reserve uF    Precharge ms    Isolated us    Shorted us""")
    for row in trial['banks']:
        print(f"{row['reserve_uF']:10} {row['precharge_ms']:15.3f} "
              f"{row['blocked_us']:14.2f} {row['shorted_us']:13.2f}")
    for row in trial['cold_start']:
        print(f"{row['output_uF']} uF output: {row['startup_uJ']:.3f} uJ startup, "
              f"{row['reserve_min_uF']:.3f} uF input with no credit for feed")
    print(f"Precharge ceiling {trial['arm_ceiling_V']:.4f} V, arm threshold error must be "
          f"under {trial['arm_tolerance_pct']:.4f}% before other allowances")
    for row in trial['transient']['ramps']:
        if row['step_us'] == 125 and not row['lump']:
            print(f"{row['reserve_uF']}/{row['output_uF']} uF ramp minimum "
                  f"{row['minimum_V']:.4f} V at {row['time_us']} us, final {row['final_V']:.4f} V")
    print(f"""
Cell-only, 3 V branch alone, steady equivalent including the 127 mA pulse.
Assume 80% efficiency at 3.3 V output upper limit.
At the run boundary, {max(STEPS_MA)} mA on V3 takes {converter_input_ma(max(STEPS_MA)):.2f} mA at VIN.
Check STO tracks at {STO_TEST_MA} mA. Check startup and switching peaks separately.
R includes cell, protection and interconnect. TPS3840PL33 senses loaded VIN.
Falling 3.30 V +/-1.5%, hysteresis 175-225 mV. Reserve 25 mV input ripple.
Running requires VIN above {RUN_MIN:.4f} V DC across tolerance.
For restart allow above {RESTART_HIGH + VIN_RESERVE:.4f} V DC at supervisor before startup.
* indicates risk of shutdown. Low VIN entries extrapolate with EN still high.
 mA   ohm  min Voc    loaded V at open circuit 3.20 / 3.30 / 3.50 / 4.13 V""")
    for ma in STEPS_MA[2:]:
        p = ma / 1000 * LCD_MAX / EFFICIENCY
        for r in PATHS:
            print(f"{ma:3}  {r:.2f}  {ocv_floor(r, p):7.4f}", end="")
            for voc in (3.2, 3.3, 3.5, 4.13):
                v = loaded(voc, r, p)
                print(f"         {v:.4f}{'*' if v <= RUN_MIN else ' '}", end="")
            print()
        print(f"At the run boundary the converter draws {1000*p/RUN_MIN:.1f} mA.")
    print("""Verify actual concurrent currents, input pulses, loop response, derating,
cold/aged cell impedance, charger transitions, startup and recovery on hardware.
The bounds exclude ESL spikes, thermal limits, protection trips and cell dynamics.
Check both LCD supplies, switched sensors and supervisor at their pins.""")


if __name__ == "__main__":
    check()
    report()
