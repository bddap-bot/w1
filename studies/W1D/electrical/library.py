"""Project-local KiCad footprint library for the D2 layout generator."""
import re

from schematic import OUT


def pattern(line):
    """Normalize one footprint in the generator's single-line KiCad dialect."""
    # Strip instance metadata and net assignments. The footprint-local
    # geometry starts with the attribute list, even for board-only features.
    head, geometry = line.split('(attr ', 1)
    name, side = re.match(r'\(footprint "W1D:(\w+)" \(layer "([FB])\.Cu"\)', head).groups()
    angle = int(re.search(r'\(at [\d.]+ [\d.]+(?: (-?\d+))?\)', head)[1] or 0)
    geometry = re.sub(r'\((?:net|uuid) "[^"]+"\)', '', geometry)
    geometry = geometry.replace('"B.', '"F.')

    def local(match):
        kind,x,y,rotation = match.groups()
        # KiCad flips library pads and graphics around the local X axis.
        # Library pads here are always aligned with their parent footprint.
        if kind == 'at':
            assert int(rotation or 0) == angle, name
        else:
            assert rotation is None
        x,y = float(x),float(y)
        if side == 'B' and kind in ('at','xy'):
            y = -y
        return f'({kind} {x or 0:.6f} {y or 0:.6f})'

    geometry = re.sub(r'\((at|start|end|xy) ([-.\d]+) ([-.\d]+)(?: (-?\d+))?\)', local, geometry)
    return name, (f'(footprint "{name}" (version 20260206)(generator "w1d")(layer "F.Cu")\n'
                  f'(property "Reference" "REF**" (at 0 0)(layer "F.Fab")(hide yes)(effects (font (size .5 .5))))\n'
                  f'(property "Value" "{name}" (at 0 0)(layer "F.Fab")(hide yes)(effects (font (size .5 .5))))\n'
                  f'(attr {geometry}\n')


def write_library(text):
    patterns = {}
    for line in text.splitlines():
        if line.startswith('(footprint '):
            name, data = pattern(line)
            assert patterns.setdefault(name, data) == data, f'Inconsistent instances of {name}'
    assert len(patterns) and text.count('(footprint ') == text.count('\n(footprint ')
    folder = OUT/'W1D.pretty'
    folder.mkdir(exist_ok=True)
    for name, data in patterns.items():
        (folder/f'{name}.kicad_mod').write_text(data)
    (OUT/'fp-lib-table').write_text(
        '(fp_lib_table (version 7)(lib (name "W1D")(type "KiCad")'
        '(uri "${KIPRJMOD}/W1D.pretty")(options "")(descr "D2 draft patterns")))\n')
    print(len(patterns), 'project footprint definitions.')
