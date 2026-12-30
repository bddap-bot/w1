"""W1D analytical screen for https://github.com/bddap-bot/w1/issues/4.

References for the component limits, distinct from the assumed design margins
https://www.ti.com/lit/ds/symlink/tps63900.pdf §§6.3, 6.5, 7.3.3, 8.2.2.3
https://www.ti.com/lit/ds/symlink/tps3840.pdf Electrical Characteristics
Sharp LS013B7DH03 LD-2023X05 table 6-1.
"""
from math import ceil, isclose, sqrt

LCD_MIN, TARGET, LCD_MAX = 2.7, 3.0, 3.3
OUT_R = 0.10
STATIC = TARGET * 0.02 + 0.025
ROOM = min(TARGET - LCD_MIN, LCD_MAX - TARGET) - STATIC
TARGET_UF = 33
CAPS_UF = (10, 15, 22, TARGET_UF)
BASE_MA = 40
BUS_OHMS = (10000, 2200)  # MCU and switched side, 1% each
SENSOR_UF, STRESS_UF = 7, 11.5  # rounded bank including tolerance, then oversized trial
ALS_MA = 1  # VEML3328 table on page 3, basic characteristics


def bus_current_ma():
    return 2 * 1000 * LCD_MAX * sum(1/(r*.99) for r in BUS_OHMS)


def sensor_bank_uf(parts):
    # Include the compass reference capacitor even though it charges indirectly.
    refs = {ref for ref,p in parts.items() if ref.startswith('C') and 'SENS' in p.nets.values()}
    assert refs == {'C28','C31','C32','C34','C35','C36','C37','C38'}
    nominal = 0
    for ref in sorted(refs | {'C33'}):
        value = parts[ref].value.split()[0]
        nominal += float(value[:-1])/1000 if value.endswith('n') else float(value.replace('u','.'))
    return nominal



INRUSH_MA = ceil(SENSOR_UF * 2.3)
IR_TX_MA, WHITE_MA, IR_RX_MA, DRIVE_RESERVE_MA = 20, 5, 1, 4
# A 3.3 V edge through R45 at -1% gives 3.33 mA in the capacitive model.
SOUNDER_MA = ceil(1000 * LCD_MAX / (1000 * .99))
D2_ON_MA = BASE_MA + SOUNDER_MA + ALS_MA + ceil(bus_current_ma()) + IR_TX_MA + WHITE_MA + IR_RX_MA + DRIVE_RESERVE_MA
D2_SLOW_MA = D2_ON_MA + ceil(SENSOR_UF * 1.0)
D2_PEAK_MA = D2_ON_MA + INRUSH_MA
STRESS_SLOW_MA = D2_ON_MA + ceil(STRESS_UF)
STRESS_FAST_MA = D2_ON_MA + ceil(STRESS_UF * 2.3)
STEPS_MA = (20, BASE_MA, BASE_MA + INRUSH_MA, D2_ON_MA, D2_SLOW_MA, STRESS_SLOW_MA,
            D2_PEAK_MA, 100, STRESS_FAST_MA, 127)
TIMES_US = (10, 25, 50)
EFFICIENCY = 0.80
TRIP_HIGH = 3.30 * 1.015
RESTART_HIGH = TRIP_HIGH + 0.225
VIN_RESERVE = 0.025
RUN_MIN = TRIP_HIGH + VIN_RESERVE
PATHS = (0.25, 0.5, 1.0)


def biased_uf(nominal, volts, loss):
    """Interpolate approximate TDK graph readings from power.md, without extrapolation."""
    for (a, low), (b, high) in zip(loss, loss[1:]):
        if a <= volts <= b:
            percent = low + (high-low)*(volts-a)/(b-a)
            return nominal*(1-percent/100)
    raise ValueError(f'No DC bias data for {volts} V')


def converter_caps(v3):
    # Typical percentage loss. C19 sees STO, C20 and C21 see the same output.
    return (biased_uf(10, 4.13, [(4,17),(5,24)]),
            biased_uf(47, v3, [(2.50,42),(3.15,51),(4,62)]),
            biased_uf(100, v3, [(2,28),(3.15,51),(4,62)]))


def envelope(amps, uf, us):
    # Full signed charge error is bounded by step current times equivalent time.
    swing = STATIC + amps * (OUT_R + us / uf)
    return TARGET - swing, TARGET + swing


def time_limit(amps, uf):
    return uf * (ROOM / amps - OUT_R)


def cap_needed(amps, us):
    return us / (ROOM / amps - OUT_R)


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
    assert STRESS_FAST_MA > 100 and time_limit(STRESS_SLOW_MA / 1000, 22) < 50
    assert D2_ON_MA < D2_SLOW_MA < D2_PEAK_MA <= 100
    assert time_limit(D2_SLOW_MA / 1000, 22) > 50
    assert 25 < time_limit(D2_PEAK_MA / 1000, 22) < 50
    # Include 127 mA as a stress pulse. More capacitance changes the real
    # converter dynamics, so this is a charge budget, not a stability proof.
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
    assert parts['R45'].value == '1k' and set(parts['R45'].nets.values()) == {'PIEZO','BUZZ'}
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
20 mA approximates +8 dBm TX, CPU and other loads (14.8 + 3.3 + 2 mA).
{BASE_MA} mA allows for disabled SoC DC/DC. Add {ALS_MA} mA for U12 and
{bus_current_ma():.3f} mA rounded up for both bus lines held low across both domains.
{sensor_bank_uf(parts):.2f} uF nominal plus a 20% allowance rounded to {SENSOR_UF} uF adds
{INRUSH_MA} mA at 2.3 V/ms. D2 adds {IR_TX_MA} mA IR TX held on, {WHITE_MA} mA white light,
{IR_RX_MA} mA receiver, {DRIVE_RESERVE_MA} mA drive and startup reserve and {SOUNDER_MA} mA for BZ1. This gives
{D2_ON_MA} mA with all outputs on and {D2_PEAK_MA} mA including sensor inrush.
A hardware ramp of 1 V/ms brings the same startup case to {D2_SLOW_MA} mA.
Also screen 100 mA continuous and a 127 mA pulse. Verify peaks separately.
At {STRESS_UF} uF the corresponding slow/fast steps are {STRESS_SLOW_MA}/{STRESS_FAST_MA} mA.
The fast stress case EXCEEDS the 100 mA qualification target.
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
    for ma in STEPS_MA[4:]:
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
    print("""Verify actual concurrent currents, input pulses, loop response, derating,
cold/aged cell impedance, charger transitions, startup and recovery on hardware.
The bounds exclude ESL spikes, thermal limits, protection trips and cell dynamics.
Check both LCD supplies, switched sensors and supervisor at their pins.""")


if __name__ == "__main__":
    check()
    report()
