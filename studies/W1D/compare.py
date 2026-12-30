"""Draw the two strict-fit variants at a common scale from their front meshes."""

def plate(variants):
    svg = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1240 622" width="1240" height="622"
 role="img" aria-label="W1D compact and wide watch faces shown at the same scale">
<rect width="1240" height="622" rx="18" fill="#101c20"/>
<g font-family="DejaVu Sans, sans-serif" fill="#ecf4ed">
<text x="54" y="56" font-size="31" font-weight="bold">W1  /  How much of the watch is screen?</text>
<text x="1186" y="53" text-anchor="end" fill="#bde78c" font-size="16" letter-spacing="2">REV D   /   FIT STUDY</text>
<path stroke="#354b50" d="M54 85H1186 M54 548H1186"/>
<text x="54" y="593" font-size="18" fill="#abc3c1">Same scale  ·  Body dimensions in mm  ·  Strap and cable removed</text>
<path stroke="#bde78c" stroke-width="2" d="M1086 580v12m0-6h100m0-6v12"/>
<text x="1068" y="592" font-size="17" text-anchor="end" fill="#bde78c">10 mm</text>''']
    for code, x, pixels in [('D1', 288, '128 × 128'), ('D3', 884, '303 × 230')]:
        v = next(item for item in variants if item['id']==code)
        w, h, d = (v[i] for i in ('width', 'height', 'depth'))
        svg.append(f'<g transform="translate({x} 285) scale(10 -10)">')
        svg.append(f'<rect x="{-w/2}" y="{-h/2}" width="{w}" height="{h}" rx="2.6" '
                   'fill="#287071" stroke="#679596" stroke-width=".15"/>')
        svg.append(f'<rect x="{.8-w/2}" y="{.8-h/2}" width="{w-1.6}" height="{h-1.6}" '
                   'rx="1.16" fill="#0c181a"/>')
        parts = {p['name']:p for p in v['parts']}
        for name in ('LCD module', 'Active area', 'Clock artwork', 'Edge foil', 'Solar carrier',
                     'SolarBIT', 'Cells', 'Cell fingers', 'Bus bars'):
            part = parts[name]
            vertices = part['vertices']
            z = max(pt[2] for pt in vertices)
            path = []
            for face in part['faces']:
                pts = [vertices[i] for i in face]
                if all(p[2]==z for p in pts):
                    path.append('M'+'L'.join(f'{a:g} {b:g}' for a,b,_ in pts)+'Z')
            svg.append(f'<path fill="{part["color"]}" d="{"".join(path)}"/>')
            if name == 'Active area':
                ax, ay = (max(c)-min(c) for c in list(zip(*vertices))[:2])
        pct = 100*ax*ay/(w*h)
        svg.append(f'''</g>
<g text-anchor="middle">
<text x="{x}" y="492" font-weight="bold" font-size="24">{v["name"]}  /  {w:g} × {h:g} × {d:g}</text>
<text x="{x}" y="525" font-size="20" fill="#bde78c">{pixels} pixels    ·    {pct:.1f}% active area</text></g>''')
    return '\n'.join(svg)+'</g></svg>'
