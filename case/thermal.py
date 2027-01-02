"""W5 closed-shell sensitivity study. No credit for a USB cable or airflow."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import factorized, spsolve


def screen(parts, placement, bounds, slot, pitch=1.0):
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

    for plane, conductivity in [(face, sheet*.001*pet), (back, sheet*.001*pet),
                                (pcb, .000035*400)]:
        link(plane[:, :-1], plane[:, 1:], conductivity*dy/dx)
        link(plane[:-1], plane[1:], conductivity*dx/dy)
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
    strap = np.abs(x-board[1, 0]/2) <= 10
    sensor = pcb[source('U4')]
    labels = modes + tuple(m+' + charge' for m in modes) + ('battery driven',)
    contact = np.r_[wall, back.ravel()]
    capacity = np.empty(count)
    capacity[face] = capacity[back] = area*sheet*.001*1.6e6
    capacity[wall] = side*.0007*1.6e6
    capacity[board_grid] = area*.001*(board[1, 2]-board[0, 2])*1.8e6
    capacity[battery] = 3.
    reports = 0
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
            reports += 1
            mode = labels[i]
            print(f'W5 {name} {mode} {p:.3f} W, rear/rim {30+skin[i]:.2f} C '
                  f'({skin[i]/p:.2f} K/W vs {13/p:.2f}, incremental {incremental[i]:.2f}), face {30+rise[face].max(axis=(0,1))[i]:.2f} C, '
                  f'U4 board {30+u4[i]:.2f} C, U4 minus cell {u4[i]-rise[battery,i]:+.2f} K, '
                  f'{"over" if skin[i]>13 else "within"} 43 C'
                  + (', cutoff expected' if n <= i < 2*n and u4[i]>=11.5 else ''))
        if name == 'free':
            # Plug in a whole watch brought into 25 C from elsewhere. U4 warms
            # first under full load and cools first with none. Allow its 1.5 K
            # error, and no help from its hysteresis at power-up. REQUIREMENTS.md
            # asks for 0 to 45 C. The outer pair shows what lies beyond.
            step = system.copy()
            step.setdiag(system.diagonal()+capacity)
            solve = factorized(step.tocsc())
            idle, full = 0*heat[:, 0], heat[:, n-1]
            for start, load, permit, limit in [(0, full, 8.5, 0), (45, idle, 41.5, 45),
                                               (-10, full, 8.5, 0), (-10, idle, 8.5, 0), (60, idle, 41.5, 45)]:
                state, sign = np.full(count, start-25.), np.sign(25-start)
                for second in range(1, 7201):
                    state = solve(load+capacity*state)
                    if sign*(25+state[sensor]-permit) >= 0:
                        break
                pouch = 25+state[battery]
                inside = sign*(pouch-limit) >= 0
                print(f'E1 plugged in at {start} C, {load.sum():.2f} W, charge permitted after {second} s with the '
                      f'cell at {pouch:.1f} C, {"within" if inside else "BEYOND"} {limit} C')
                assert second < 7200 and (inside or not 0 <= start <= 45), 'E1 cell outside its charging range'
        if name == 'wrist':
            assert max(skin[:n].max(), skin[-1]) <= 13, "W5 sustained wrist limit"
            # 1 s backward Euler. Charge until first crossing + a further
            # second of delay. Compare sustained loads separately above.
            step = system.copy()
            step.setdiag(system.diagonal()+capacity)
            solve = factorized(step.tocsc())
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
                    if cutoff is None and state[sensor] >= 11.5:
                        cutoff = second
                        f = (11.5-old[sensor])/(state[sensor]-old[sensor])
                        at_trip = old[battery]+f*(state[battery]-old[battery])
                        print(f'W5 {power[i+n]:.3f} W first hot trip at {second-1+f:.1f} s, '
                              f'U4 minus cell {11.5-at_trip:+.2f} K')
                if skin[i+n] > 13:
                    assert post is not None, 'W5 requires charge cutoff'
                status = 'no trip' if cutoff is None else 'tripped at end'
                if post is not None:
                    status = f'{power[i]:.3f} W after trip, post-charge peak {30+post:.2f} C'
                assert 0 <= state.min() and peak <= 13, "W5 wrist transient limit"
                print(f'W5 {modes[i]} {status}, whole 600 s rear/rim peak {30+peak:.2f} C')
    print('W5 UNPROVEN. Fixed load cases, ideal sensor coupling, no junction or restart model.')
    return reports
