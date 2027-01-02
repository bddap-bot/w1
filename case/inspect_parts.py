"""Assembly annotations. Stock and operations follow the case kit in README.md."""
import watch
import circuit


def case_info(name, mesh, solid):
    x, y, z = mesh.extents.round(3)
    thickness = z
    if name.startswith('Keeper '):
        stock = 'Clear urethane · Wrap a Tegaderm strip over the cap'
        thickness = watch.FILM
    elif name.startswith(('Cap ', 'Stem ')) and not name.startswith('Stem bond'):
        stock = 'PETG · Print face down' if name.startswith('Cap ') else 'PETG · Trim the stem blank'
        thickness = x
    elif name.startswith('Cushion '):
        stock = 'Scotch 410H · Gauge compressed height and force'
        thickness = x
    elif name == 'Heat pad':
        stock = 'Soft silicone · Cut from a TG-A6200 thermal pad'
    elif name.startswith('Pack pad'):
        stock = 'Scotch 410H · Build up with 61395 on both faces'
    elif name.endswith('skin') or name in ('Keys', 'Optics'):
        stock = 'Clear urethane · Cut a Tegaderm patch'
        thickness = min(x, y, z)
    elif name.endswith('bond') or name.startswith(('LCD pad', 'Stem bond')):
        stock = 'tesa 61395 · Cut from tape'
        thickness = min(x, y, z)
    elif name.startswith('Standoff'):
        stock = 'PET · Laminate sheet offcuts with 61395'
    elif name == 'Lining':
        stock = 'Scotch 410H · Trim foam tape to fit'
        thickness = x
    elif name in ('Lens', 'Back', 'Guard', 'Collar'):
        stock = 'Clear PET · Score and snap Dura-Lar sheet'
        thickness = min(x, y, z)
    elif name in ('Red', 'Black'):
        stock = 'Insulated wire · Dress the supplied pack lead'
        end = next(face for face in solid.Faces() if face.geomType() == 'PLANE')
        thickness = round(2 * end.Edges()[0].radius(), 3)
    else:
        stock = {
            'Frame': 'PETG · Print with the rails down',
            'Mic boot': 'Foam · Punch 410H and add 61395 end rings',
            'Stopper': 'Silicone · Trim Adafruit 4993 dust plug',
            'Filter': 'PTFE · Supplied with SF2',
            'SF2': 'PBT · Clip feet and lap Sensirion filter cap',
            'PCB': 'FR-4 · Fabricate from the board plots',
            'Glass': 'Reflective memory LCD · Buy Sharp LS013B7DH03',
            'Tail': 'Flexible circuit · Supplied with LCD',
            'Pack': 'Lithium polymer pouch · Buy Adafruit 1570',
            'PH': 'Nylon · JST plug supplied with pack',
            'USB': 'Overmoulded plug · Supply a USB-C cable',
        }[name]
        if name == 'Stopper':
            thickness = x
    return dict(role=stock, dimensions=f'{x:g} × {y:g} × {z:g} mm',
                thickness=f'{thickness:g} mm')


def catalog(meshes, solids):
    kit = (watch.ROOT/'case/README.md').read_text()
    for material in ('Dura-Lar', 'Tegaderm', '61395', '410H', '4993', 'SF2', 'TG-A6200', 'PETG'):
        assert material in kit and any(material in stock for stock in watch.COST), material
    for purchase in ('Sharp LS013B7DH03', 'Adafruit 1570'):
        assert purchase in kit, purchase
    endpoints = circuit.nets()
    info = {}
    for ref, mesh in meshes.items():
        if ref not in circuit.PARTS:
            info[ref] = case_info(ref, mesh, solids[ref])
            continue
        part = circuit.PARTS[ref]
        item = part.item
        side, _, _, rotation = watch.P[ref]
        info[ref] = dict(role=part.role, maker=item.maker, mpn=item.mpn, value=item.value,
                         package=item.package, code=item.lcsc, side=side, rotation=rotation,
                         pins=[[pad, pin, part.nets[pad]] for pad, pin in part.pins.items()])
    assert circuit.PARTS.keys() <= info.keys()
    return dict(parts=info, nets=endpoints)
