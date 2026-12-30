"""W1D analytical screen for https://github.com/bddap-bot/w1/issues/4.

References for the component limits, distinct from the assumed design margins
https://www.ti.com/lit/ds/symlink/tps63900.pdf §§6.3, 6.5, 7.3.3, 8.2.2.3
https://www.ti.com/lit/ds/symlink/tps3840.pdf Electrical Characteristics
https://www.ti.com/lit/ds/symlink/tps61299.pdf Electrical Characteristics, §7.3.7
Sharp LS013B7DH03 LD-2023X05 table 6-1 and LS018B7DH02 LD-2023X08 table 6-4-1.
"""
from math import ceil, isclose, sqrt

LCD_MIN, TARGET, LCD_MAX = 2.7, 3.0, 3.3
OUT_R = 0.10
STATIC = TARGET * 0.02 + 0.025
ROOM = min(TARGET - LCD_MIN, LCD_MAX - TARGET) - STATIC
CAPS_UF = (10, 15, 22)
BASE_MA, SENSOR_UF = 40, 11.5
INRUSH_MA = ceil(SENSOR_UF * 2.3)
IR_TX_MA, WHITE_MA, IR_RX_MA, DRIVE_RESERVE_MA = 20, 5, 1, 4
D2_ON_MA = BASE_MA + IR_TX_MA + WHITE_MA + IR_RX_MA + DRIVE_RESERVE_MA
D2_SLOW_MA = D2_ON_MA + ceil(SENSOR_UF * 1.0)
D2_PEAK_MA = D2_ON_MA + INRUSH_MA
STEPS_MA = (20, BASE_MA, BASE_MA + INRUSH_MA, D2_ON_MA, D2_SLOW_MA, D2_PEAK_MA, 100, 127)
TIMES_US = (10, 25, 50)
EFFICIENCY = 0.80
TRIP_HIGH = 3.30 * 1.015
RESTART_HIGH = TRIP_HIGH + 0.225
VIN_RESERVE = 0.025
RUN_MIN = TRIP_HIGH + VIN_RESERVE
BOOST_EFFICIENCY = 0.50
BOOST_OVERHEAD = 10e-6
BOOST_START = 0.100
PATHS = (0.25, 0.5, 1.0)


def envelope(amps, uf, us):
    # Full signed charge error is bounded by step current times equivalent time.
    swing = STATIC + amps * (OUT_R + us / uf)
    return TARGET - swing, TARGET + swing


def time_limit(amps, uf):
    return uf * (ROOM / amps - OUT_R)


def cap_needed(amps, us):
    return us / (ROOM / amps - OUT_R)


def loaded(voc, ohms, watts, fixed_a=0):
    # High-voltage branch of V = Voc - R * (P / V + fixed_a).
    v = voc - ohms * fixed_a
    d = v**2 - 4 * ohms * watts
    return (v + sqrt(d)) / 2 if v > 0 and d >= 0 else None


def ocv_floor(ohms, watts, fixed_a=0):
    return RUN_MIN + ohms * (watts / RUN_MIN + fixed_a)


def combined(ma_3v, panel_uw):
    main = ma_3v / 1000 * LCD_MAX / EFFICIENCY
    if panel_uw is None:
        return main, BOOST_START
    return main + panel_uw * 1e-6 / BOOST_EFFICIENCY, BOOST_OVERHEAD


def check():
    assert D2_ON_MA < D2_SLOW_MA < D2_PEAK_MA <= 100
    assert time_limit(D2_SLOW_MA / 1000, 22) > 50
    assert 25 < time_limit(D2_PEAK_MA / 1000, 22) < 50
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
    assert loaded(3.3, 0, 0.4) == 3.3
    assert loaded(3.3, 10, 0.4) is None
    for r in PATHS:
        p = 0.1 * LCD_MAX / EFFICIENCY
        assert isclose(loaded(ocv_floor(r, p), r, p), RUN_MIN)
        for uw in (210, 400, None):
            p, extra = combined(127, uw)
            assert isclose(loaded(ocv_floor(r, p, extra), r, p, extra), RUN_MIN)
    assert loaded(3.60, 1, *combined(127, 400)) > RUN_MIN
    assert loaded(3.60, 1, *combined(127, None)) < RUN_MIN
    assert isclose(ocv_floor(1, *combined(127, None)), 3.62975, abs_tol=1e-5)


def large_panel():
    print("""
D3 only. Separate 5 V TPS612993 and 3 V TPS63900 share the protected cell.
Retain the full 3 V load budget. For the 5 V panel use Sharp's 25 C maxima
of 210 uW black hold and 400 uW full-screen 1 Hz stripes. Assume 50% boost
efficiency and 10 uA additional input overhead. At boost start substitute
100 mA cell-side current, including capacitor charging, for the whole branch.
This guard exceeds TI's roughly 80 mA average in the 0.5-1.8 V startup phase.
The 50 mA nominal input limit (38-62 mA at 3.6 V in, 5 V out) applies later.
Compare with the same run threshold. The 3 V rail is already loaded here.

3V mA  5V state   boost mA  total mA at run threshold   min Voc for R=0.25/0.5/1 ohm""")
    for ma in (100, 127):
        for state, uw in (("hold", 210), ("1 Hz", 400), ("start", None)):
            p, extra = combined(ma, uw)
            total = p / RUN_MIN + extra
            boost = total - ma / 1000 * LCD_MAX / EFFICIENCY / RUN_MIN
            floors = "  ".join(f"{ocv_floor(r, p, extra):.5f}" for r in PATHS)
            print(f"{ma:5}  {state:8}  {boost*1000:9.3f} {total*1000:12.3f}                   {floors}")
    print(f"""
At 3.60 V open circuit and 1 ohm, 127 mA on 3 V plus boost start gives
{loaded(3.60, 1, *combined(127, None)):.4f} V loaded. Shutdown is possible.
Cold start of BOTH converters is separate. Typical early peak limits are
about 500 mA and 350 mA. If both reach the pack together without filtering,
the 3.60 V source path could tolerate only {(3.60-RUN_MIN)/0.850:.3f} ohm.
Measure pulse widths, input bypass, pack limits and supervisor response.
The 5 V LCD rail still needs a 4.8-5.5 V test at VDD and VDDA.""")


def report():
    print(f"""W1D #4 analytical bounds. No measurements or converter waveform simulation.
TPS63900, 3.0 V, 2.2 uH, unrestricted input setting, 22 uF nominal.
TI specifies +/-1.5% at 1 mA, 10 uF effective, 2.2 uH. Here assume +/-2%
DC across loads plus 25 mV peak ripple and 0.10 ohm total ESR + distribution.
3 V rail target window 2.7-3.3 V from D1/D2 LCD. D3 uses a separate 5 V LCD.
Count only effective unswitched output capacitance on the 3 V rail.
Simultaneous idle-to-load and release steps, no firmware scheduling credit.
20 mA approximates +8 dBm TX, CPU and other loads (14.8 + 3.3 + 2 mA).
{BASE_MA} mA allows for disabled SoC DC/DC. The assumed {SENSOR_UF} uF sensor bank adds
{INRUSH_MA} mA at 2.3 V/ms. D2 adds {IR_TX_MA} mA IR TX held on, {WHITE_MA} mA white light,
{IR_RX_MA} mA receiver and {DRIVE_RESERVE_MA} mA drive and startup reserve. This gives
{D2_ON_MA} mA with all outputs on and {D2_PEAK_MA} mA including sensor inrush.
A hardware ramp of 1 V/ms brings the same startup case to {D2_SLOW_MA} mA.
Also screen 100 mA continuous and a 127 mA pulse. Verify peaks separately.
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
    for ma in (D2_SLOW_MA, D2_PEAK_MA, 100, 127):
        print(f"{ma} mA  ", "  ".join(
            f"{us} us -> {cap_needed(ma / 1000, us):.3f} uF" for us in TIMES_US))
    print(f"""
Cell-only, 3 V branch alone, steady equivalent including the 127 mA pulse.
Assume 80% efficiency at 3.3 V output upper limit.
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
    large_panel()
    print("""Verify actual concurrent currents, input pulses, loop response, derating,
cold/aged cell impedance, charger transitions, startup and recovery on hardware.
The bounds exclude ESL spikes, thermal limits, protection trips and cell dynamics.
Check both LCD supplies, switched sensors and supervisor at their pins.""")


if __name__ == "__main__":
    check()
    report()
