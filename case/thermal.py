"""W5 closed-shell sensitivity study. No credit for a USB cable or airflow."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import factorized, spsolve


# U4 with R9 and R10 in hardware/circuit.py, SBOS904A tables 7-1 and 7-2.
TRIP_HOT, TRIP_COLD, HYSTERESIS = 34, 10, 5
# A soft silicone pad joins U4 and the lands around it to the pack. W/mK, half of its
# rating, for its two contacts.
PAD = 3.
# Spreading from the pad into the pack, K/W: 1/(4 a sqrt(kz kr)) for a 2 mm disc on a
# wound cell of 0.5 W/mK through and 10 along its layers.
SPREAD = 57


def screen(parts, placement, bounds, slot, island, tracks, pitch, pad=PAD, spread=SPREAD):
    """Return the worn case's hottest rear or rim point in C for each state in analysis/power.py's MODELLED."""
    lo, hi = bounds(parts['Back'])
    width, height = hi[:2]-lo[:2]
    top = bounds(parts['Lens'])[1, 2]
    thick = top-lo[2]
    sheet = hi[2]-lo[2]
    board, lcd, cell = (bounds(parts[k]) for k in ('PCB', 'Glass', 'Pack'))
    nx, ny = np.ceil([width/pitch, height/pitch]).astype(int)
    dx, dy = width/nx, height/ny
    x, y = np.meshgrid(lo[0]+dx*(np.arange(nx)+.5), lo[1]+dy*(np.arange(ny)+.5))
    area = dx*dy*1e-6
    sigma = 5.670374419e-8
    rad = 4*sigma*303.15**3
    air = 4 + .85*rad
    pet = .159
    print(f'W5 finite volume {nx} × {ny}, PET {pet} W/mK, external {air:.2f} W/m²K')

    def patch(rect):
        return ((x >= rect[0, 0]) & (x < rect[1, 0]) &
                (y >= rect[0, 1]) & (y < rect[1, 1]))

    def gap(mm):
        return 26/np.maximum(.1, mm)+.7*rad

    # Lump the thin air and through-sheet resistances into each face link.
    # Do not spread power through the routed void. Omit even the small
    # amount of FR4 left in the four rounded corners.
    hole = patch(np.reshape(slot, (2, 2)))
    on_board = patch(board) & ~hole
    assert hole.any() and (hole <= patch(board)).all()
    front = np.full(x.shape, top-sheet)
    rear = np.full(x.shape, board[0, 2]-hi[2])
    for ref in placement:
        b = bounds(parts[ref])
        if placement[ref][0] == 'F':
            front[patch(b)] = top-sheet-b[1, 2]
        else:
            rear[patch(b)] = b[0, 2]-hi[2]
    pouch_path = .0005*(cell[1, 2]-cell[0, 2])/.5
    to_cell = 1/(1/gap(rear+hi[2]-cell[1, 2])+pouch_path)
    beside = patch(np.reshape(island, (2, 2)))
    assert beside.any() and (beside <= on_board & patch(cell)).all()
    to_cell[beside] = 1/(.001*(board[0, 2]-cell[1, 2])/pad+spread*beside.sum()*dx*dy*1e-6)
    gf = gap(front)
    gf[patch(lcd)] = 1/(1/gap(lcd[0, 2])+.001*(lcd[1, 2]-lcd[0, 2])/1.0+1/gap(top-sheet-lcd[1, 2]))
    gb = gap(rear)
    pack = patch(cell)
    gb[pack] = 1/(1/gap(cell[0, 2]-hi[2])+pouch_path)
    gf, gb = (area/(1/g+sheet*.001/pet) for g in (gf, gb))
    grid = np.arange(x.size).reshape(x.shape)
    face, back = grid, grid+x.size
    pcb = np.full(grid.shape, -1)
    pcb[on_board] = 2*x.size+np.arange(on_board.sum())
    assert (pcb[hole] < 0).all()
    row, col = np.where(on_board)
    r0, r1, c0, c1 = row.min(), row.max(), col.min(), col.max()
    board_grid = pcb[on_board]
    edge = ((x < lo[0]+dx) | (x > hi[0]-dx))*dy + ((y < lo[1]+dy) | (y > hi[1]-dy))*dx
    rim = edge > 0
    wall = np.arange(rim.sum())+2*x.size+on_board.sum()
    battery = wall[-1]+1
    count = battery+1
    rows, cols = [], []
    values = []

    def link(a, b, g):
        a, b, g = (v.ravel() for v in np.broadcast_arrays(a, b, g))
        valid = (a >= 0) & (b >= 0)
        a, b, g = a[valid], b[valid], g[valid]
        rows.extend((a, b, a, b))
        cols.extend((a, b, b, a))
        values.extend((g, g, -g, -g))

    film = np.full(x.shape, sheet*.001*pet)
    copper = np.where(beside, .0008*.3+.000035*400*tracks, .000035*400)
    for plane, k in [(face, film), (back, film), (pcb, copper)]:
        link(plane[:, :-1], plane[:, 1:], 2/(1/k[:, :-1]+1/k[:, 1:])*dy/dx)
        link(plane[:-1], plane[1:], 2/(1/k[:-1]+1/k[1:])*dx/dy)
    clear = on_board & ~pack
    link(pcb[on_board], face[on_board], gf[on_board])
    link(pcb[clear], back[clear], gb[clear])
    link(battery, back[pack], gb[pack])
    under = pack & on_board
    link(pcb[under], battery, area*to_cell[under])
    # Rim exchanges heat with the stack edge across an effective 3 mm
    # air path. Half a wall height of PETG conducts to each cover.
    side = edge[rim]*thick*1e-6
    row, col = np.where(rim)
    nearest = pcb[row.clip(r0, r1), col.clip(c0, c1)]
    assert (nearest >= 0).all()
    link(nearest, wall, side/(1/gap(3)+.0007/.2))
    for cover in (face, back):
        link(cover[rim], wall, .2*.0007*edge[rim]/(thick/2))
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    matrix = coo_matrix((np.concatenate(values), (rows, cols)), shape=(count, count)).tocsr()
    assert np.allclose(matrix.sum(axis=1), 0)

    def source(ref):
        _, u, v, _ = placement[ref]
        pos = np.unravel_index(np.argmin((x-u)**2+(y-v)**2), x.shape)
        assert on_board[pos] and abs(x[pos]-u) <= dx/2 and abs(y[pos]-v) <= dy/2, ref
        return pos

    # Screening loads at 5.5 V, static, carrier, held and driven keys.
    # Allocate input watts to the dominant packages. Keep these assumptions
    # separate from the electrical analysis and test charging independently.
    modes = ('static', 'carrier', 'held', 'driven')
    n = len(modes)
    heat = np.zeros((count, n))
    for ref, watts in {'U1': .060, 'U2': .071, 'U3': .063, 'D9': .032,
                       'D10': .032, 'U13': .060, 'U14': .010, 'U4': .002}.items():
        heat[pcb[source(ref)]] += watts
    heat[board_grid] += .03/board_grid.size
    heat[pcb[source('D11')], 1:] += .012
    heat[pcb[source('U3')], 1:] += .035
    heat[pcb[source('U1')], 2:] += [.004, .023]
    # On battery the white driver runs at full current. Redirect USB
    # input losses to the two emitters and omit the charger entirely.
    portable = heat[:, -1].copy()
    portable[pcb[source('U2')]] -= .071
    portable[pcb[source('U13')]] -= .021
    for ref in ('D9', 'D10'):
        portable[pcb[source(ref)]] += .016
    for ref in ('D9', 'D10'):
        node = pcb[source(ref)]
        assert np.isclose(portable[node]-heat[node, -1], .016)
    extra = np.zeros(count)
    extra[pcb[source('U2')]] = .171
    extra[battery] = .004
    heat = np.column_stack((heat, heat+extra[:, None], portable))
    power = heat.sum(axis=0)
    assert heat.min() >= 0 and np.allclose(power, [.360, .407, .411, .430, .535, .582, .586, .605, .370])
    trip = TRIP_HOT+1.5-30
    strap = np.abs(x-board[1, 0]/2) <= 10
    sensor = pcb[source('U4')]
    labels = modes + tuple(m+' + charge' for m in modes) + ('battery driven',)
    contact = np.r_[wall, back.ravel()]
    capacity = np.empty(count)
    capacity[face] = capacity[back] = area*sheet*.001*1.6e6
    capacity[wall] = side*.0007*1.6e6
    capacity[board_grid] = area*.001*(board[1, 2]-board[0, 2])*1.8e6
    capacity[battery] = 3.
    poor = pad < PAD

    def stepper(system):
        """One second of backward Euler."""
        step = system.copy()
        step.setdiag(system.diagonal()+capacity)
        return factorized(step.tocsc())

    def permit(system, where):
        calm = where == 'in still air'
        # Bring a watch from one place into another, then plug it in at the worst
        # moment. U4 stays powered and remembers a refusal, so it permits charge
        # only once back past its hysteresis, here with its 1.5 K error against
        # us. Before, in still air, the watch ran everything for hours or for 20
        # minutes.
        solve = stepper(system)
        # A storm, a poor pad or a place beyond the required range may start charge with
        # the cell outside its own range, but never for a minute.
        strict = where != 'in a storm' and not poor

        def charge(state, inside):
            """Seconds the cell spends outside 0 to 45 C once charging."""
            for second in range(7201):
                if 0 <= inside+state[battery] <= 45:
                    return second
                state = solve(full+capacity*state)
            raise AssertionError('E1 cell stays outside its charging range')

        for outside, before, how in [(45, settled, 'after everything on for hours'), (40, settled, 'after everything on for hours'),
                                     (40, short, 'after everything on for 20 minutes'), (35, settled, 'after everything on for hours'),
                                     (60, idle, 'idle'), (0, idle, 'idle'), (-10, idle, 'idle')]:
            for inside in (0, 25) if outside > 25 else (25, 45):
                state, hot = outside-inside+before, outside > 25
                load = idle if hot else full
                assert (inside+state[sensor] >= TRIP_HOT+1.5) if hot else (inside+state[sensor] <= TRIP_COLD-1.5)
                for second in range(1, 7201):
                    state = solve(load+capacity*state)
                    if inside+state[sensor] <= TRIP_HOT-HYSTERESIS+1.5 if hot else inside+state[sensor] >= TRIP_COLD+HYSTERESIS-1.5:
                        break
                pouch = inside+state[battery]
                beyond = charge(state, inside)
                print(f'E1 {where}, from {outside} C {how} to {inside} C, charge permitted after {second} s with the '
                      f'cell at {pouch:.1f} C, {beyond} s of charge outside 0 to 45 C')
                required = {outside, inside} <= {0, 35, 40, 45} or calm and 20 <= inside <= 25
                assert second < 7200 and beyond <= (0 if strict and required else 60), 'E1 cell outside its charging range'
        # A pack too flat to run U4 makes no heat, but U4 wakes on USB without a
        # memory, so a watch plugged in just as it crosses a bare trip charges.
        for outside, inside in [(45, 0), (0, 45), (60, 25), (60, 20), (-20, 20), (-20, 25),
                                (60, 10), (60, 0), (50, 0), (-10, 45), (-20, 45)]:
            hot, state = outside > inside, outside-inside+idle
            required = {outside, inside} <= {0, 45} or calm and 20 <= inside <= 25
            for second in range(7201):
                if inside+state[sensor] <= TRIP_HOT+1.5 if hot else inside+state[sensor] >= TRIP_COLD-1.5:
                    break
                state = solve(capacity*state)
            pouch = inside+state[battery]
            beyond = charge(state, inside)
            print(f'E1 {where}, flat and unpowered from {outside} C to {inside} C, charge permitted after {second} s with the '
                  f'cell at {pouch:.1f} C, {beyond} s of charge outside 0 to 45 C')
            assert second < 7200 and beyond <= (0 if strict and required else 60), 'E1 flat cell outside its charging range'

    def open_air(film):
        system = matrix.copy()
        system.setdiag(matrix.diagonal() + film*np.r_[area*np.ones(2*x.size), np.zeros(on_board.sum()), side, 0])
        return system

    idle, driven, full = 0*heat[:, 0], heat[:, -1], heat[:, n-1]
    settled, short = spsolve(open_air(air), driven), idle
    solve = stepper(open_air(air))
    for _ in range(1200):
        short = solve(driven+capacity*short)
    # Still air, then flat-plate convection over a case this size in a light
    # breeze and a storm.
    permit(open_air(air), 'in still air')
    permit(open_air(25), 'in a breeze')
    permit(open_air(100), 'in a storm')
    if poor:
        return {}
    for name, band, rest, offset in [('free', air, air, 0), ('insulated band', 0, air, 0),
                                     ('wrist', 20, gap(3), 5)]:
        conductance = np.zeros(count)
        conductance[face] = area*air
        conductance[wall] = side*air
        conductance[back] = area*np.where(strap, band, rest)
        ambient = np.zeros(count)
        ambient[back] = offset
        system = matrix.copy()
        system.setdiag(matrix.diagonal()+conductance)
        drive = heat+(ambient*conductance)[:, None]
        rise = spsolve(system, drive)
        assert np.allclose(conductance @ (rise-ambient[:, None]), power)
        baseline = spsolve(system, ambient*conductance)
        assert baseline.min() >= -1e-6 and baseline.max() <= offset+1e-6
        print(f'W5 {name} zero-power rear/rim peak {30+baseline[contact].max():.2f} C')
        skin = rise[contact].max(axis=0)
        incremental = (rise[contact]-baseline[contact, None]).max(axis=0)/power
        u4 = rise[sensor]
        for i, p in enumerate(power):
            mode = labels[i]
            print(f'W5 {name} {mode} {p:.3f} W, rear/rim {30+skin[i]:.2f} C '
                  f'({skin[i]/p:.2f} K/W vs {13/p:.2f}, incremental {incremental[i]:.2f}), face {30+rise[face].max(axis=(0,1))[i]:.2f} C, '
                  f'U4 board {30+u4[i]:.2f} C, U4 minus cell {u4[i]-rise[battery,i]:+.2f} K, '
                  f'{"over" if skin[i]>13 else "within"} 43 C'
                  + (', cutoff expected' if n <= i < 2*n and u4[i] >= trip else ''))
        if name == 'wrist':
            assert max(skin[:n].max(), skin[-1]) <= 13, "W5 sustained wrist limit"
            peaks = {'USB, keys driven high and held': 30+skin[n-1], 'pack, everything on, keys driven': 30+skin[-1]}
            # Charge until first crossing + a further
            # second of delay. Compare sustained loads separately above.
            solve = stepper(system)
            for i in range(n):
                state = np.full(count, 5.)
                peak = state[contact].max()
                post = None
                cutoff = None
                for second in range(1, 601):
                    charging = cutoff is None or second <= cutoff+1
                    old = state
                    load = drive[:, i+n*charging]
                    applied = load.sum()-ambient @ conductance
                    assert abs(applied-power[i]-.175*charging) < 1e-8
                    state = solve(load+capacity*state)
                    current = state[contact].max()
                    peak = max(peak, current)
                    if not charging:
                        post = current if post is None else max(post, current)
                    if cutoff is None and state[sensor] >= trip:
                        cutoff = second
                        f = (trip-old[sensor])/(state[sensor]-old[sensor])
                        at_trip = old[battery]+f*(state[battery]-old[battery])
                        print(f'W5 {power[i+n]:.3f} W first hot trip at {second-1+f:.1f} s, '
                              f'U4 minus cell {trip-at_trip:+.2f} K')
                if skin[i+n] > 13:
                    assert post is not None, 'W5 requires charge cutoff'
                status = 'no trip' if cutoff is None else 'tripped at end'
                if post is not None:
                    status = f'{power[i]:.3f} W after trip, post-charge peak {30+post:.2f} C'
                assert 0 <= state.min() and peak <= 13, "W5 wrist transient limit"
                peaks['USB, charging until U4 refuses'] = 30+peak
                print(f'W5 {modes[i]} {status}, whole 600 s rear/rim peak {30+peak:.2f} C')
    print('W5 UNPROVEN. Fixed load cases, ideal sensor coupling, no junction or restart model.')
    return peaks
