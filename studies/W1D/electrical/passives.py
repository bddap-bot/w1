"""Independent checks on the electrical fields of D2 passive order codes.

Only the currently reviewed families and formats are supported. Exact suffixes
still need the BOM match. These checks do not establish DC bias, stock or fit.
"""
import re


def marked(digits):
    """Last digit gives a base-ten exponent (pF or ohms)."""
    return int(digits[:-1]) * 10**int(digits[-1])


def scaled(label, exponents):
    """Read the schematic's decimal marker into integer pF or milliohms."""
    m = re.fullmatch(r'([0-9]+)([pnuRkM])([0-9]*)', label)
    assert m and m[2] in exponents and len(m[3]) <= exponents[m[2]], label
    return int(m[1]+m[3].ljust(exponents[m[2]], '0'))


def resistor(ref, label, package, maker, code):
    if package in ('R_0402', 'R_0402_CC', 'ERA2A', 'ERA2A_PMIC'):
        if package.startswith('ERA'):
            prefix = 'ERA2AEB'
            n = 3 if ref in ('R13', 'R18') else 4
        else:
            prefix, n = 'ERJ2RKF', 4
        m = re.fullmatch(prefix+r'([1-9][0-9]+)X', code)
        assert maker == 'Panasonic' and m and len(m[1]) == n
        milliohms = marked(m[1])*1000
    elif package == 'CPF0402':
        assert maker == 'TE Connectivity' and code == 'CPF0402B133KE1'
        milliohms = 133_000_000
    else:
        assert maker == 'Vishay'
        if package == 'TNPW0402':
            m = re.fullmatch(r'TNPW0402([0-9]{1,3}K[0-9]{0,2})BEED', code)
        else:
            assert package == 'R_0603_HP'
            m = re.fullmatch(r'CRCW0603([0-9]R[0-9]{2})FKEAHP', code)
        assert m and len(m[1]) == 4
        milliohms = scaled(m[1].replace('K', 'k'), {'k': 6, 'R': 3})
    assert milliohms == scaled(label, {'M': 9, 'k': 6, 'R': 3})


# Metric body and nominal thickness in hundredths of a mm.
SIZES = {
    **dict.fromkeys(('C1005', 'C1005_X7R', 'C_GRM15', 'C_GRM15_C0G', 'C_0402_Xtal'), ('1005', 50)),
    **dict.fromkeys(('C_0603_Input', 'C_GRM18', 'C_GRM18_X7R'), ('1608', 80)),
    'C_0805': ('2012', 125), 'C_1206': ('3216', 160), 'C3216X5R1A107M160AC': ('3216', 160),
}


def ceramic(label, package, criteria, maker, code):
    if maker == 'TDK':
        m = re.fullmatch(r'C([0-9]{4})(C0G|X5R|X7R)(1[ACHV])([0-9]{3})([JKM])([0-9]{3})([AB])[ABC]', code)
        assert m
        size, dielectric, volts, pf, tolerance, thickness, tape = m.groups()
        assert tape == ('B' if size == '1005' else 'A')
    else:
        assert maker == 'Murata'
        m = re.fullmatch(r'GRM(155|188)(5C|R6|Z7)(0J|1[ACH])([0-9]{3})([JKM])[A-Z][0-9]{2}D', code)
        assert m
        body, temp, volts, pf, tolerance = m.groups()
        size, thickness = {'155': ('1005', 50), '188': ('1608', 80)}[body]
        dielectric = {'5C': 'C0G', 'R6': 'X5R', 'Z7': 'X7R (Murata)'}[temp]
    assert package in SIZES and SIZES[package] == (size, int(thickness))
    assert marked(pf) == scaled(label, {'p': 0, 'n': 3, 'u': 6})
    rating = {'0J': '6.3', '1A': '10', '1C': '16', '1V': '35', '1H': '50'}[volts]
    percent = {'J': 5, 'K': 10, 'M': 20}[tolerance]
    assert criteria.split(' / ')[:3] == [dielectric, f'{rating} V', f'{percent}%']


def verify(ref, value, footprint, criteria, maker, code):
    label = value.split()[0]
    package = footprint.removeprefix('W1D:')
    try:
        if ref.startswith('R'):
            resistor(ref, label, package, maker, code)
        elif ref == 'C13':
            assert package == 'T520_A' and maker == 'KEMET'
            assert code == label == 'T520A476M010ATE045'
        else:
            ceramic(label, package, criteria, maker, code)
            if ref == 'C15':
                # The same nominal 10 uF in ME15 is not bias-qualified for VINT.
                assert code == 'GRM155R60J106ME44D'
    except AssertionError as exc:
        raise AssertionError((ref, value, footprint, criteria, maker, code)) from exc


def audit(positions):
    """Use the exported fields. Inject wrong reels without changing the design."""
    def check(ref, reel):
        verify(ref, *positions[ref][:3], *reel)

    reels = {ref: row[3:] for ref, row in positions.items()}
    for ref, reel in reels.items():
        check(ref, reel)
    # Every different R/C reel in the design, even outside its footprint group.
    distinct = sorted(set(reels.values()))
    trials = [(ref, other) for ref, reel in reels.items() for other in distinct if other != reel]
    trials.extend([
        ('C15', ('Murata', 'GRM155R60J106ME15D')),  # bias risk with same nominal fields
        ('C11', ('TDK', 'C1608X5R1A475K080AC')),  # lower rating
        ('C43', ('TDK', 'C1608X5R1A225K080AC')),  # dielectric
        ('C19', ('TDK', 'C2012X7R1A106M125AC')),  # tolerance
        ('C20', ('TDK', 'C2012X5R1A476M160AC')),  # thickness
        ('C7', ('Murata', 'GRM1555C1H562JA01D')),  # decade
        ('R10', ('Panasonic', 'ERJ2RKF5102X')),
        ('R17', ('Vishay', 'CRCW06034R30FKEA')),
        ('R23', ('Vishay', 'TNPW040230K0FEED')),
    ])
    for ref, wrong in trials:
        try:
            check(ref, wrong)
        except AssertionError:
            continue
        raise AssertionError(('Accepted passive substitution', ref, wrong))
    print(f'Checked {len(reels)} R/C positions and rejected {len(trials)} wrong-reel trials.')
