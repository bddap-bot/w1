"""DC sensitivity of the drilled copper. See ../power.md for assumptions."""
from math import isclose

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve


SHEET = 1.25  # trial mΩ per square on every layer
BARREL = 2.0  # trial mΩ from top to bottom
NETS = {'STO', 'GND', 'V3', 'SENS', 'IR3', 'IR_FILT', 'VBUS', 'VSAFE', 'VLIM', 'VIN5'}


def sheet(mask, pitch, rings, plane=None):
    """Tile a 10 µm plot. Coalesce only solid squares in plane interiors."""
    h, w = mask.shape
    rows, cols = h//pitch, w//pitch
    tiles = mask.reshape(rows, pitch, cols, pitch)
    occupied = tiles.any(axis=(1, 3))
    if plane is not None:
        solid = plane.reshape(tiles.shape).all(axis=(1, 3))
    node = np.arange(occupied.size).reshape(occupied.shape)
    size = np.ones_like(node)
    # Keep the first row of tiles around voids fine for contacts and necks.
    for step in (() if plane is None else (2, 4, 8)):
        nr, nc = rows//step, cols//step
        if not nr or not nc:
            break
        interior = solid[:nr*step, :nc*step].reshape(nr, step, nc, step).all(axis=(1, 3))
        ok = np.zeros_like(interior)
        ok[1:-1, 1:-1] = (interior[1:-1, 1:-1] & interior[:-2, 1:-1] & interior[2:, 1:-1]
                          & interior[1:-1, :-2] & interior[1:-1, 2:])
        if not ok.any():
            break
        i, j = np.nonzero(ok)
        y = i[:, None, None]*step + np.arange(step)[:, None]
        x = j[:, None, None]*step + np.arange(step)
        node[y, x] = node[i*step, j*step, None, None]
        size[y, x] = step

    # An ideal equipotential ring at the barrel on each individual layer.
    for index, (y, x) in enumerate(rings):
        i, j = y//pitch, x//pitch
        assert mask[y, x].all() and (size[i, j] == 1).all()
        assert (node[i, j] < occupied.size).all()
        node[i, j] = occupied.size + index
    _, inverse = np.unique(node[occupied], return_inverse=True)
    node[occupied] = inverse
    node[~occupied] = -1

    # Faces use only copper shared by the two cells on the original grid.
    # Number of squares = centre spacing / shared length.
    edges = []
    for blocks, ids, span in ((tiles, node, size), (tiles.transpose(2, 3, 0, 1), node.T, size.T)):
        width = (blocks[1:, 0] & blocks[:-1, -1]).sum(axis=2)
        a, b = ids[1:], ids[:-1]
        live = (width > 0) & (a != b)
        assert (a[live] >= 0).all() and (b[live] >= 0).all()
        length = .5*pitch*(span[1:][live] + span[:-1][live])
        edges.append((a[live], b[live], width[live] / (SHEET*length)))
    return node, edges


def solve(count, edges, probes, expected, cases):
    """Current in mA, conductance in 1/mΩ. Return pin potentials in mV."""
    a, b, g = (np.concatenate(arrays) for arrays in zip(*edges))
    assert np.all(g > 0) and np.all(a != b)
    i, j = np.concatenate([a, b]), np.concatenate([b, a])
    graph = coo_matrix((np.tile(g, 2), (i, j)), shape=(count, count)).tocsr()
    n, group = connected_components(graph, directed=False)
    # Pin one node per independent net. No artificial conductance to ground.
    refs = {}
    for pin, net in expected.items():
        v = probes[pin]
        assert group[refs.setdefault(net, v)] == group[v], ('mesh open', net, pin)
    assert n == len(refs) == len(set(group[list(refs.values())])), 'mesh short or loose copper'
    live = np.ones(count, dtype=bool)
    live[list(refs.values())] = False
    lap = -graph
    lap.setdiag(np.asarray(graph.sum(axis=1)).ravel())
    rhs = np.zeros((count, len(cases)))
    for col, transfers in enumerate(cases):
        for source, sink, ma in transfers:
            assert expected[source] == expected[sink] and ma > 0, (source, sink)
            rhs[probes[source], col] += ma
            rhs[probes[sink], col] -= ma
    uv = np.zeros_like(rhs)
    uv[live] = spsolve(lap[live][:, live].tocsc(), rhs[live]).reshape(-1, len(cases))
    # Check at every vertex including the omitted references.
    np.testing.assert_allclose(lap @ uv, rhs, rtol=0, atol=1e-7)
    loss = np.sum(g[:, None]*(uv[a] - uv[b])**2, axis=0)
    np.testing.assert_allclose(loss, np.sum(rhs*uv, axis=0), rtol=1e-8)
    return [{pin: float(uv[v, col]/1000) for pin, v in probes.items()} for col in range(len(cases))]


def check_solver():
    # A 16-square coupon with uniform edge electrodes on two layers.
    # Link the far ends in series through one barrel. Then halve the width.
    for pitch in (4, 5):
        for width in (20, 40):
            mask = np.ones((width, 640), dtype=bool)
            y = np.arange(width)
            terminals = [(y, y*0), (y, y*0+639)]
            ids, edges = sheet(mask, pitch, terminals)
            n = ids.max()+1
            left, right = ids[0, 0], ids[0, -1]
            link = [(np.array([right]), np.array([right+n]), np.array([1/BARREL]))]
            graph = edges + [(a+n, b+n, g) for a, b, g in edges] + link
            pins = {'lo': left+n, 'hi': left}
            v, = solve(2*n, graph, pins, dict.fromkeys(pins, 'test'), [[('hi', 'lo', 100)]])
            exact = .1*(2*SHEET*(640-pitch)/width + BARREL)
            assert isclose(v['hi']-v['lo'], exact, abs_tol=1e-9)
            if width == 40:
                # Artificially coarsen even this narrow strip. Bound the
                # resulting bias on this coupon only, not on the PCB.
                plane, mixed = sheet(mask, pitch, terminals, plane=mask)
                taps = {'hi': plane[0, 0], 'lo': plane[0, -1]}
                u, = solve(plane.max()+1, mixed, taps, dict.fromkeys(taps, 'test'), [[('hi', 'lo', 100)]])
                ratio = (u['hi']-u['lo']) / (.1*SHEET*(640-pitch)/width)
                assert .96 < ratio < 1, ratio
            try:
                solve(2*n, graph[:-1], pins, dict.fromkeys(pins, 'test'), [[('hi', 'lo', 100)]])
            except AssertionError as error:
                assert error.args[0][0] == 'mesh open'
            else:
                raise AssertionError('lost barrel passed')


def module_pads(alternate):
    # Raytac rev K §2.5. U1.32 is USB VBUS tied low, not a return.
    return ('U1.30', 'U1.1') if alternate else ('U1.28', 'U1.33')


def demand(source, alternate=False):
    """One static snapshot. Ignore conduction through unlisted device pins."""
    out, ground = (('U6.6', 'U6.8') if source == 'pack' else (source+'.1', source+'.2'))
    # Stress two current distributions instead of assuming equipotential pads.
    radio, ret = module_pads(alternate)
    lcd, common = ('J1.5', 'J1.1') if alternate else ('J1.4', 'J1.2')
    loads = [
        (radio, ret, 46), (radio, 'BZ1.2', 4), ('D4.1', ret, 5),
        (lcd, common, 3), ('U7.14', 'U7.12', 1),
        ('R38.1', 'Q3.2', 20), ('R39.1', 'Q4.2', 5), ('U14.5', 'U14.2', 4),
        ('R26.2', ret, .5), ('R27.2', ret, .5), ('R49.2', ret, .5), ('R50.2', ret, .5),
        ('U8.1', ret, 3), ('U8.1', 'C28.2', 28), ('U15.1', 'C42.2', 1),
        ('U15.1', 'U16.6', 1),
    ]
    sensors = [('U10.9', 'U10.8'), ('U11.10', 'U11.8'), ('U12.4', 'U12.1'), ('M1.5', 'M1.3')]
    loads += [('U8.1', pin, 1) for _, pin in sensors]
    assert sum(ma for _, _, ma in loads) == 127
    flow = [(out, pin, ma) for pin, _, ma in loads]
    flow += [(pin, ground, ma) for _, pin, ma in loads]
    # Use pin 6 on the TPS22918, never the quick-discharge pin.
    flow += [('U8.6', pin, 1) for pin, _ in sensors]
    flow += [('U8.6', 'C28.1', 28), ('U8.6', 'R51.2', 1.5), ('U8.6', 'R52.2', 1.5),
             ('U15.6', 'R36.1', 2), ('R36.2', 'U16.2', 1), ('R36.2', 'C42.1', 1)]
    if source == 'pack':
        flow += [('J3.2', 'U6.10', 160), ('U6.8', 'J3.4', 160)]
    return flow


def usb(side, ma):
    # Single-contact stress. No credit for the shell or other VBUS contact.
    return [('J2.'+side+'9', 'U3.5', ma), ('U3.6', 'U17.6', ma), ('U17.1', 'R17.1', ma),
            ('R17.2', 'U4.15', ma), ('U4.36', 'J2.'+side+'12', ma)]


def scenarios():
    for source in ('pack', 'C20', 'C21'):
        for alt in (False, True):
            yield source+('_far' if alt else '_near'), demand(source, alt)
    for side in 'AB':
        # Separate path stress and a running watch with 33 mA of USB assist.
        yield 'port_'+side, usb(side, 70)
        charge = usb(side, 45) + [('U4.13', 'J3.2', 33), ('J3.4', 'U4.36', 33)]
        yield 'charge_'+side, charge
        yield 'assist_'+side, demand('pack') + charge


def check_terminals(parts, model):
    """A strap can share the right net and still be the wrong injection point."""
    assert (model['sto_trace_test_mA'], model['all_on_mA'], model['usb_total_test_mA'],
            model['display_shutdown_screen']['stress_mA']) == (160, 98, 45, 127)
    roles = {
        'U1': 'VDD VDDH GND', 'U3': 'IN OUT', 'U4': '5V_IN STO GND',
        'U6': 'VIN VOUT GND', 'U7': 'VDD GND', 'U8': 'VIN VOUT', 'U15': 'VIN VOUT',
        'U10': 'VDD GND', 'U11': 'VDD GND', 'U12': 'VDD GND', 'U14': 'VCC GND',
        'U16': 'VS GND', 'U17': 'IN OUT', 'M1': 'VDD GND', 'Q3': 'S', 'Q4': 'S',
        'J1': 'VDD VDDA VSS VSSA', 'J2': 'A9 B9 A12 B12', 'J3': 'POS NEG',
        'BZ1': 'B', 'D4': 'A',
    }

    def allowed(pin):
        ref, pad = pin.split('.')
        return ref[0] in 'RC' or parts[ref].pins[pad] in roles[ref].split()

    used = {pin for _, flow in scenarios() for a, b, _ in flow for pin in (a, b)}
    for pin in used:
        assert allowed(pin), ('invalid current terminal', pin)
    for good, wrong in [('U1.33', 'U1.32'), ('U6.8', 'U6.2'), ('U8.6', 'U8.5'),
                        ('U17.6', 'U17.4'), ('J3.4', 'J3.1'), ('J1.4', 'J1.3')]:
        ref, pad = good.split('.')
        assert parts[ref].nets[pad] == parts[ref].nets[wrong.split('.')[1]]
        assert good in used and not allowed(wrong), (good, wrong)
    print('DC load terminals match circuit roles and reject six same-net substitutions')


def measurements(case, v):
    """Positive values mean a reduction in voltage unless a difference is named."""
    def d(a, b):
        return v[a]-v[b]

    def drop(a, b, c, e):
        return d(a, c)+d(e, b)

    result = {}
    kind, suffix = case.split('_')
    if kind in ('port', 'charge', 'assist'):
        ground = 'J2.'+suffix+'12'
        copper = (d('J2.'+suffix+'9', 'U3.5')+d('U3.6', 'U17.6')
                  +d('U17.1', 'R17.1')+d('R17.2', 'U4.15'))
        result.update(usb_supply=copper, usb_return=d('U4.36', ground),
                      usb_total=copper+d('U4.36', ground))
        if kind == 'port':
            return result
        result.update(u4_minus_pack=drop('U4.13', 'U4.36', 'J3.2', 'J3.4'))
    if kind in ('pack', 'assist', 'charge'):
        result.update(ntc_return_minus_u4=d('J3.1', 'U4.36'))
    if kind == 'charge':
        return result
    if kind in ('pack', 'assist'):
        feed, ground = 'U6.6', 'U6.8'
        result.update(pack_supply=d('J3.2', 'U6.10'), pack_return=d(ground, 'J3.4'),
                      pack_total=drop('J3.2', 'J3.4', 'U6.10', ground),
                      u5_minus_u6=drop('U5.2', 'U5.3', 'U6.10', ground))
    else:
        feed, ground = kind+'.1', kind+'.2'
    radio, ret = module_pads(suffix == 'far')
    result.update(mcu=drop(feed, ground, radio, ret),
                  lcd_digital=drop(feed, ground, 'J1.4', 'J1.2'),
                  lcd_analog=drop(feed, ground, 'J1.5', 'J1.1'),
                  light=drop(feed, ground, 'U8.1', 'U12.1')+d('U8.6', 'U12.4'),
                  mic=drop(feed, ground, 'U8.1', 'M1.3')+d('U8.6', 'M1.5'),
                  ir=drop(feed, ground, 'U15.1', 'U16.6')+d('U15.6', 'R36.1')+d('R36.2', 'U16.2'))
    return result


class Mesh:
    def __init__(self, pitch):
        self.pitch = pitch
        self.edges = []
        self.count = 0
        self.pins = {}
        self.barrels = None

    def add(self, mask, points, rings, plane):
        grid, edges = sheet(mask, self.pitch, rings, plane)
        self.edges.extend((a+self.count, b+self.count, g) for a, b, g in edges)
        for pin, (x, y) in points.items():
            node = grid[y//self.pitch, x//self.pitch]
            assert node >= 0 and pin not in self.pins
            self.pins[pin] = node+self.count
        here = np.array([grid[y[0]//self.pitch, x[0]//self.pitch] for y, x in rings])+self.count
        if self.barrels is not None:
            self.edges.append((self.barrels, here, np.full(len(here), 5/BARREL)))
        self.barrels = here
        self.count += grid.max()+1

    def run(self, expected):
        trials = dict(scenarios())
        volts = solve(self.count, self.edges, self.pins, expected, list(trials.values()))
        return {case: measurements(case, v) for case, v in zip(trials, volts)}


class Distribution:
    """Consume the same isolated islands probed in the connectivity check."""
    def __init__(self, expected, barrels, pixel):
        check_solver()
        self.expected = {pin: net for pin, net in expected.items() if net in NETS and pin != 'U4.EP'}
        self.names = expected | barrels
        self.meshes = [Mesh(4), Mesh(5)]
        self.rings = []
        for hole, net in barrels.items():
            if net in NETS:
                x, y = pixel(*hole)
                phi = np.arange(16)*np.pi/8
                self.rings.append((y+np.rint(15*np.sin(phi)).astype(int),
                                   x+np.rint(15*np.cos(phi)).astype(int)))

    def add(self, ids, groups, pads, plane_net):
        keep = np.zeros(len(groups)+1, dtype=bool)
        for island, members in groups.items():
            keep[island] = self.names.get(members[0]) in NETS
        mask = keep[ids]
        plane = None
        if plane_net is not None:
            # A hierarchy of unequal squares introduces transverse current
            # across fine/coarse boundaries. Keep all traces uniform, even
            # those on the V3 layer. Coarsen only the continuous plane.
            main = max((k for k in groups if self.names.get(groups[k][0]) == plane_net),
                       key=lambda k: len(groups[k]))
            plane = ids == main
        # Ignore the package centre over the drilled thermal via. Pin 36
        # alone is the U4 ground probe. The whole paddle still conducts.
        points = {pin: xy for pin, xy in pads if pin in self.expected}
        for mesh in self.meshes:
            mesh.add(mask, points, self.rings, plane)

    def report(self):
        fine, coarse = (mesh.run(self.expected) for mesh in self.meshes)
        delta = max(abs(value-coarse[case][k]) for case, row in fine.items() for k, value in row.items())
        for case, row in fine.items():
            print('DC copper mV', case, {k: round(val, 3) for k, val in row.items()})
        print('DC mesh sizes', [int(mesh.count) for mesh in self.meshes], 'largest change mV', round(delta, 4))
        assert delta < .20, ('review mesh sensitivity', delta)
        # Regression alarms for the trial stack only. Repeat physical
        # qualification even if both discretizations agree within budget.
        for results in (fine, coarse):
            for name, row in results.items():
                if 'pack_total' in row:
                    assert 0 < row['u5_minus_u6'] < 7 and 0 < row['pack_total'] < 11, name
                if 'ntc_return_minus_u4' in row:
                    assert abs(row['ntc_return_minus_u4']) < .25, name
                if 'usb_total' in row:
                    assert 0 < row['usb_total'] < 18, name
                if 'lcd_digital' in row:
                    assert max(abs(row[k]) for k in ('lcd_digital', 'lcd_analog')) < 2, name
                    assert max(abs(row[k]) for k in ('mcu', 'light', 'mic', 'ir')) < 3, name
            for side in 'AB':
                # Use the same contacts in both states. The drop through
                # shared copper changes sign as the watch starts drawing.
                assert results['assist_'+side]['u4_minus_pack'] < 0 < results['charge_'+side]['u4_minus_pack']
        return dict(sheet_mOhm=SHEET, via_mOhm=BARREL, pitch_um=[40, 50],
                    grid_change_mV=round(delta, 4),
                    drop_mV={c: {k: round(x, 4) for k, x in row.items()} for c, row in fine.items()})
