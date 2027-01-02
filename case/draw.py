"""Orthographic assembly pictures and actual intersections through the seals."""
import cv2
import numpy as np
import shapely
import trimesh
from PIL import Image, ImageChops, ImageDraw, ImageFont

from watch import ACTIVE, OUT, P, LCD_SIDE, WINDOW, closed, face_ports, charging

CENTRE = (20.5, 17)
FIELD = (56, 48)
SCALE = 26
INK = '#182f37'
GOLD = '#efb951'
COLORS = {
    'Frame': '#435965', 'Back': '#304551', 'Lens': '#9ccbd1', 'Pack': '#c9d2ce',
    'Glass': '#a5b4b1', 'Tail': '#dd963d', 'PCB': '#27766b', 'PH': '#f3e5bd',
    'Red': '#ed5139', 'Black': '#242937', 'USB': '#888ea6', 'Stopper': '#80679d',
    'Filter': '#de4f77', 'SF2': '#53628b', 'Guard': '#91afbd', 'Collar': '#9ccbd1',
    'Lining': '#ed9872', 'Keys': '#ff375b', 'Optics': '#ff375b',
    'D9': GOLD, 'D10': GOLD, 'D11': '#bc567b', 'D12': '#52e5dc',
    'D8': '#391e43', 'U11': '#758c91', 'BZ1': '#545960',
}


def color(name):
    if name.startswith('Cap '):
        return '#eda54e'
    if name.startswith('Stem '):
        return '#b97429'
    if name.startswith('Cushion '):
        return '#57cfa5'
    if name.endswith('skin') or name.startswith('Keeper '):
        return '#ff375b'
    if name.startswith('J'):
        return '#abb2bd'
    if name.startswith('SW'):
        return GOLD
    if name.endswith(('bond', 'boot')) or 'pad' in name or name.startswith('Standoff'):
        return '#f08a4c'
    return COLORS.get(name, INK)


def raster(mesh, points, z, normals, rgb, pixels, depth, ids=None, index=0, glaze=False):
    for tri, normal in zip(mesh.faces, normals):
        if normal[2] < 1.e-6:
            continue
        a, b, c = points[tri]
        u, v = b-a, c-a
        det = u[0]*v[1]-u[1]*v[0]
        if abs(det) < 1e-8:
            continue
        x0, y0 = np.floor(points[tri].min(axis=0)).astype(int)
        x1, y1 = np.ceil(points[tri].max(axis=0)).astype(int)
        y, x = np.ogrid[y0:y1, x0:x1]
        t = ((x-a[0])*v[1]-(y-a[1])*v[0])/det
        s = ((y-a[1])*u[0]-(x-a[0])*u[1])/det
        za, zb, zc = z[tri]
        d = za+t*(zb-za)+s*(zc-za)
        old = depth[y0:y1, x0:x1]
        mask = (s >= -1e-6) & (t >= -1e-6) & (t+s <= 1.000001) & (d > old)
        old[mask] = d[mask]
        light = .64+.36*abs(normal[2])+.22*normal[1]-.2*normal[0]
        tile = pixels[y0:y1, x0:x1]
        shade = np.clip(rgb*light, 0, 255)
        if glaze:
            shade = .70*tile[mask]+.30*shade
        tile[mask] = shade
        if ids is not None:
            ids[y0:y1, x0:x1][mask] = index


def artwork(pen, project, scale):
    x, y = project(ACTIVE)
    r = LCD_SIDE*scale/2
    pen.rounded_rectangle((x-r, y-r, x+r, y+r), 26, '#b6c7bd', '#13242b', 7)
    pen.text((x, y-55), '10:08', INK, font=ImageFont.load_default(201), anchor='mm')
    pen.text((x, y+120), 'W   1', INK, font=ImageFont.load_default(51), anchor='mm')


def clear_layer(name):
    if name.endswith('skin') or name.startswith('Keeper ') or name in ('Keys', 'Optics'):
        return 2
    return int(name in ('Lens', 'Back', 'Guard', 'Collar'))


def views(meshes):
    # Project triangles with a depth buffer. The sample LCD markings
    # are artwork on planar faces, excluded from the fit solids.
    for key, axes, centre, dims in [
        ('front', (0, 1, 2), CENTRE, FIELD),
        ('back', (0, 1, 2), CENTRE, FIELD),
        ('wiring', (0, 1, 2), CENTRE, FIELD),
        ('side', (1, 2, 0), (17, -2.35), (48, 16)),
        ('west', (1, 2, 0), (17, -2.35), (48, 16)),
        ('north', (0, 2, 1), (20.5, -2.35), (56, 16)),
        ('south', (0, 2, 1), (20.5, -2.35), (56, 16)),
    ]:
        reverse = key in ('back', 'wiring', 'west', 'south')
        direction = -1 if reverse else 1
        scale = SCALE
        width, height = np.array(dims)*scale
        depth = np.full((height, width), -np.inf)
        pixels = np.full((height, width, 3), (237, 242, 240), dtype=np.uint8)

        def project(p):
            return (np.asarray(p)-centre)*[scale*(-1 if key in ('back', 'wiring', 'west', 'north') else 1), -scale]+[width/2, height/2]

        for name in sorted(closed(meshes), key=clear_layer):
            mesh = meshes[name]
            if key == 'wiring' and name in ('Back', 'Rear bond'):
                continue
            points = project(mesh.vertices[:, axes[:2]])
            z = mesh.vertices[:, axes[2]]*direction
            hue = '#9fcdd4' if clear_layer(name) else color(name)
            rgb = np.array(list(bytes.fromhex(hue[1:])))
            normals = mesh.face_normals[:, axes]*[1, 1, direction]
            raster(mesh, points, z, normals, rgb, pixels, depth, glaze=clear_layer(name))
            if key == 'front' and name == 'Glass':
                image = Image.fromarray(pixels)
                artwork(ImageDraw.Draw(image), project, scale)
                pixels = np.array(image)
        if key == 'side':
            # Raking light to show shallow finger marks in an orthographic view.
            for name, mesh in meshes.items():
                if name.startswith('Cap '):
                    front = mesh.bounds[1, 0]
                    pixels[np.isclose(depth, front-.35, atol=.001)] = (148, 87, 38)
        image = Image.fromarray(pixels)
        image.resize((width//2, height//2), Image.Resampling.LANCZOS).save(OUT/(key+'.png'))


def sections(meshes):
    cuts = [('Window', 0, ACTIVE[0], 30), ('Left seam', 1, 25, 1),
            ('USB', 1, P['J1'][2], 1), ('Charging', 1, P['J1'][2], 1),
            ('Debug', 0, P['J4'][1], 2)]
    cuts.extend((name, 0, x, y) for name, (x, y, _) in face_ports().items())
    cuts.extend([('Fold', 1, P['J3'][2], 26), ('PH', 0, P['J2'][1], 14),
                 ('Pack', 0, 25, 27), ('Stops', 2, -1.8, 40)])
    for name in ['SW1', 'SW2', 'SW3', 'SW4', 'D8', 'D9', 'D10', 'D11']:
        axis = int(name in ('SW1', 'SW2', 'SW3'))
        cuts.append((name, axis, P[name][axis+1], 40 if axis else 18 if name == "D8" else 31))
    page = Image.new('RGB', (4*600, 5*540), '#ffffff')
    for i, (label, axis, at, horizontal) in enumerate(cuts):
        tile = Image.new('RGB', (1200, 1080), '#ecf2f1')
        centre = np.array([horizontal, P['SW2'][2] if axis == 2 else -2.65])
        projection = [i for i in range(3) if i != axis]
        group = charging(meshes) if label == 'Charging' else closed(meshes)
        for name, m in group.items():
            if not m.bounds[0, axis] < at < m.bounds[1, axis]:
                continue
            plane = np.eye(3)[axis]
            lines = trimesh.intersections.mesh_plane(m, plane, plane*(at+.0001))
            if not len(lines):
                continue
            paths = shapely.polygonize(shapely.linestrings(lines[:, :, projection].round(5)))
            mask = Image.new('1', tile.size)
            for polygon in paths.geoms:
                points = (np.asarray(polygon.exterior.coords)-centre)*[80, -80]+[600, 593]
                loop = Image.new('1', tile.size)
                ImageDraw.Draw(loop).polygon(list(map(tuple, points)), fill=1)
                mask = ImageChops.logical_xor(mask, loop)
            tile.paste(color(name), mask=mask)
        pen = ImageDraw.Draw(tile)
        if label == "Stops":
            pen.rectangle((0, 0, 1200, 100), "#ecf2f1")
        pen.text((40, 20), f"{label}   {'xyz'[axis]} = {at:.2f}", INK, font=ImageFont.load_default(54))
        pen.text((822, 40), '2 mm', INK, font=ImageFont.load_default(40))
        pen.line((980, 64, 1140, 64), INK, 10)
        if label in ('Mic', 'SW4'):
            # Locate the boot and the switch on two nearly coincident cuts.
            y = face_ports()['Mic'][1] if label == 'Mic' else P['SW4'][2]
            x = int(600 + 80*(y-horizontal))
            pen.line((x, 1008, x, 1025), INK, 6)
            pen.text((x, 1030), label, INK, font=ImageFont.load_default(40), anchor='mt')
        page.paste(tile.resize((596, 536), Image.Resampling.LANCZOS), (600*(i%4), 540*(i//4)))
    page.save(OUT/'sections.png')


def render(meshes):
    # A face-on transparent sheet should retain most of the board colour.
    for name in ('Lens', 'Back'):
        assert clear_layer(name) == 1
    views(meshes)
    studio(meshes)
    sections(meshes)


def pattern(parts):
    from watch import LEFT, RIGHT, SOUTH, NORTH, W, H, bounds, board, FILM

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="166mm" height="171mm" viewBox="0 0 166 171">',
           '<style>text{font:3px sans-serif}g{fill:none;stroke:#111;stroke-width:.12}</style>',
           '<path d="M10 8h50" stroke="black" stroke-width=".3"/><text x="64" y="9">50 mm · print at 100%</text>']
    for title, dx, dy in [('Lens · blue = leave clear', 12, 52), ('Board · orange = pads', 96, 52),
                          ('Pack · through board', 12, 102), ('Back · trim to frame', 96, 102)]:
        svg.append(f'<text x="{dx}" y="{dy+8}">{title}</text><g transform="translate({dx} {dy}) scale(1 -1)">')
        guide = ' stroke="#15889a" stroke-dasharray="1 .5"' if title.startswith(("Board", "Pack")) else ""
        svg.append(f'<rect{guide} x="{LEFT}" y="{SOUTH}" width="{RIGHT-LEFT}" height="{NORTH-SOUTH}" rx="1.5"/>')
        if title.startswith('Lens'):
            x, y = ACTIVE
            svg.append(f'<rect x="{x-WINDOW/2}" y="{y-WINDOW/2}" width="{WINDOW}" height="{WINDOW}" stroke="blue"/>')
            for ref in ('D12', 'U11', 'D8'):
                (x, y, _), (u, v, _) = bounds(parts[ref])
                svg.append(f'<rect x="{x-.4}" y="{y-.4}" width="{u-x+.8}" height="{v-y+.8}" stroke="blue"/>')
            for x, y, r in face_ports().values():
                svg.append(f'<circle cx="{x}" cy="{y}" r="{r}"/>')
        if title.startswith(('Board', 'Pack')):
            svg.append(f'<rect{guide} width="{W}" height="{H}"/>')
            a, b, c, d = board.TAIL_SLOT
            svg.append(f'<rect x="{a}" y="{b}" width="{c-a}" height="{d-b}" rx="{board.SLOT_CORNER}"/>')
            for name, s in parts.items():
                if name in P and (P[name][0] == 'F') == title.startswith('Board'):
                    (x, y, _), (u, v, _) = bounds(s)
                    svg.append(f'<rect x="{x}" y="{y}" width="{u-x}" height="{v-y}" stroke="#94aea9"/>')
                if name.startswith(('Standoff', 'LCD pad', 'Glass') if title.startswith('Board') else ('Pack',)):
                    (x, y, _), (u, v, _) = bounds(s)
                    stroke = '#e26416' if name not in ('Pack', 'Glass') else '#15889a'
                    svg.append(f'<rect x="{x}" y="{y}" width="{u-x}" height="{v-y}" stroke="{stroke}"/>')
        svg.append('</g>')
    for i, name in enumerate(('Keys', 'Optics', 'USB skin', 'Debug skin', 'Reset skin', 'Guard')):
        size = np.diff(bounds(parts[name]), axis=0)[0]
        w, h = sorted(size, reverse=True)[:2]
        x, y = 9+i%3*51, 115+i//3*17
        svg.append(f'<text x="{x}" y="{y}">{name}</text><g><rect x="{x}" y="{y+2}" width="{w}" height="{h}"/>')
        if name == 'Guard':
            svg.append(f'<circle cx="{x+w/2}" cy="{y+2+h/2}" r=".85"/>')
        svg.append('</g>')
    for x, name in [(130, 'Mic skin'), (149, 'Sound skin')]:
        radius = parts[name].BoundingBox().xlen/2
        svg.append(f'<text x="{x-6}" y="132">{name}</text>'
                   f'<g><circle cx="{x}" cy="138" r="{radius}"/></g>')
    _, width, height = np.ptp(bounds(parts['Keeper 1']), axis=0)
    length = 2*height - np.ptp(bounds(parts['Cap 1']), axis=0)[2] + 2*(np.ptp(bounds(parts['Keeper 1']), axis=0)[0]-FILM)
    svg.append(f'<text x="130" y="115">Keeper ×3</text><g><rect x="130" y="117" width="{length}" height="{width}"/></g>')
    svg.extend(['<text x="9" y="149">Cut lens, back, patches and guard on black lines. Punch black circles.</text>',
                '<text x="9" y="155">Dashed teal = placement guides. Solid teal = glass and pack.</text>',
                '<text x="9" y="161">Grey = parts. Cut three keepers. All views look through the front.</text>'])
    (OUT/'pattern.svg').write_text('\n'.join(svg+['</svg>']))


def separation(name):
    """Pull the kit apart in Z. Leave the switches and sockets on the PCB."""
    if name in ('Lens', 'Front bond', 'Mic skin', 'Sound skin', 'SF2', 'Filter', 'Vent bond'):
        return 59
    if name in ('Glass', 'Tail') or name.startswith('LCD pad'):
        return 36
    if name in P or name in ('PCB', 'Mic boot') or name.startswith('Standoff'):
        return 17
    if name in ('Back', 'Rear bond'):
        return -47
    if name in ('Pack', 'Red', 'Black', 'PH') or name.startswith(('Pack pad', 'Heat pad')):
        return -26
    return 0


def studio(meshes):
    """Oblique views of the same meshes, with an illustrative satin finish."""
    parts = closed(meshes)
    names = [''] + list(parts)
    for key, direction in [('perspective', (.55, -.72, 1)), ('reverse', (-.62, -.75, -1)),
                           ('exploded', (.58, -1, .38))]:
        spread = key == 'exploded'
        eye = direction/np.linalg.norm(direction)
        right = np.cross([0, 0, 1 if eye[2] > 0 else -1], eye)
        right /= np.linalg.norm(right)
        camera = np.array([right, np.cross(eye, right), eye]).T
        vertices = {n: (m.vertices+[0, 0, separation(n) if spread else 0]) @ camera
                    for n, m in parts.items()}
        all_points = np.concatenate(list(vertices.values()))
        centre = (all_points.min(axis=0)+all_points.max(axis=0))/2
        width = 2560
        size = np.ptp(all_points, axis=0)
        scale = width*.86/size[0]
        height = int(size[1]*scale+width*.18)

        def screen(points):
            return ((points-centre)[:, :2]*[scale, -scale]+[width/2, height/2]).astype('f')

        ids = np.zeros((height, width), dtype=np.uint8)
        assert len(names) <= 256
        depth = np.full(ids.shape, -np.inf, dtype='f')
        # Isolated clear sheets in the exploded view transmit the studio backdrop.
        background = (237, 242, 240)
        pixels = np.full((height, width, 3), background, dtype=np.uint8)
        def project_art(n):
            w, h = np.array(FIELD)*SCALE
            tex = Image.new('RGB', (w, h), color(n))
            pitch = np.array([SCALE, -SCALE])
            origin = CENTRE - np.array([w, h])/2/pitch
            artwork(ImageDraw.Draw(tex), lambda p: (p-origin)*pitch, SCALE)
            target = np.array([[0, 0], [w, 0], [0, h]], dtype='f')
            z = parts[n].bounds[1, 2]+(separation(n) if spread else 0)
            surface = np.column_stack((target/pitch+origin, np.full(3, z)))
            uv = cv2.getAffineTransform(target, screen(surface @ camera))
            return cv2.warpAffine(np.asarray(tex), uv, (width, height))

        for n in sorted(parts, key=clear_layer):
            m, v = parts[n], vertices[n]
            hue = '#87cbc9' if clear_layer(n) else color(n)
            rgb = np.array(list(bytes.fromhex(hue[1:])))
            raster(m, screen(v), v[:, 2].astype('f'), m.face_normals @ camera,
                   rgb, pixels, depth, ids, names.index(n), clear_layer(n))
            if n == 'Glass' and key != 'reverse':
                glass = ids == names.index(n)
                art = project_art(n)
                pixels[glass] = art[glass]

        # Check what survived occlusion in the finished projection.
        layers = {'perspective': ['Lens', 'Cap 2'], 'reverse': ['Back', 'USB skin'],
                  'exploded': ['Lens', 'Glass', 'PCB', 'Frame', 'Pack', 'Back']}
        positions = []
        for n in layers[key]:
            rows = np.where(ids == names.index(n))[0]
            assert len(rows) > 4000, (key, n)
            positions.append(rows.mean())
        if key == 'exploded':
            assert np.all(np.diff(positions) > height*.08), positions

        # Short contact shadows, bright edges and a diffused reflection.
        solid = (ids != 0).astype('f')
        shadow = cv2.resize(solid, (width//8, height//8), interpolation=cv2.INTER_AREA)
        shadow = cv2.GaussianBlur(shadow, (0, 0), 6)
        shadow = np.roll(cv2.resize(shadow, (width, height)), (40, 22), axis=(0, 1))
        depth[ids == 0] = depth[ids != 0].min()-2
        edge = cv2.morphologyEx(ids, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
        sheen = cv2.GaussianBlur(edge.astype('f'), (7, 7), 1.3)*45
        for step in (4, 18, 54):
            other = np.roll(depth, (step, step//2), axis=(0, 1))
            shade = np.clip((other-depth)*scale/step-1.8, 0, 1)
            small = cv2.resize(shade, (width//4, height//4), interpolation=cv2.INTER_AREA)
            blurred = cv2.GaussianBlur(small, (0, 0), step*.07)
            sheen -= cv2.resize(blurred, (width, height))*9
        rng = np.random.default_rng(1)
        for a in range(0, height, 128):
            rows = slice(a, a+128)
            y, x = np.ogrid[a:min(height, a+128), :width]
            slope = x/width+y/height*.48
            highlight = 22*np.exp(-((slope-.58)/.28)**2)+9*np.exp(-((slope-.32)/.1)**2)
            noise = rng.normal(0, 2.6, highlight.shape)
            z = (height/2-y)/scale*camera[2, 1]+(depth[rows]-centre[2])*eye[2]+centre @ camera[2]
            grain = (ids[rows] == names.index('Frame'))*4*np.cos(2*np.pi*z/.15)
            light = sheen[rows]+highlight+noise+grain
            plate = pixels[rows]+light[:, :, None]
            bg = background-shadow[rows, :, None]*68
            pixels[rows] = np.clip(np.where(solid[rows, :, None], plate, bg), 0, 255)
        image = Image.fromarray(pixels).resize((1920, round(height*.75)), Image.Resampling.LANCZOS)
        image.save(OUT/(key+'.png'))
