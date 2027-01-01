"""Draw W1-assembly.pdf: both faces as seen from outside, each part with its reference and first pin."""
from board import HEIGHT, WIDTH, pad_outlines, perimeter, placement

SCALE = 15.5  # points per mm
PAGE = 842, 595
GREY, RED, DARK = '.82 .84 .86', '1 .55 .50', '.10 .12 .15'


def shape(points, colour, paint='f'):
    path = ' '.join(f'{x:.2f} {y:.2f} {"l" if i else "m"}' for i, (x, y) in enumerate(points))
    return f'{colour} {"rg" if paint == "f" else "RG"} {path} h {paint}'


def label(x, y, size, words, colour=DARK, bold=True):
    left = x-.28*size*len(words)
    return f'BT {colour} rg /F{1+bold} {size:.1f} Tf {left:.2f} {y-.35*size:.2f} Td ({words}) Tj ET'


def face(side):
    sign = 1 if side == 'F' else -1

    def at(x, y):
        return PAGE[0]/2+sign*(x-WIDTH/2)*SCALE, PAGE[1]/2+(y-HEIGHT/2)*SCALE-20

    title = {'F': 'FRONT, the display side, placed as Top', 'B': 'REAR, seen from the rear, placed as Bottom'}[side]
    yield label(PAGE[0]/2, PAGE[1]-26, 13, 'W1 '+title)
    yield label(PAGE[0]/2, PAGE[1]-42, 8, 'Red marks the first pin: pad 1, a cathode K, or the + lead of J2. The break-away frame is not drawn.',
                bold=False)
    edge = [p for a, b, _ in perimeter() for p in (a, b)]
    yield shape([at(*p) for p in edge], DARK, 'S')
    boxes = {}
    for name, _, on, _, points in pad_outlines():
        ref, _, pin = name.partition('.')
        if on != side and on:
            continue
        points = [at(*p) for p in points]
        first = pin == '1' or pin == 'K'
        yield shape(points, RED if first and not ref.startswith('TP') else GREY)
        if on and not ref.startswith('TP'):
            boxes.setdefault(ref, []).extend(points)
    for ref in (r for r, where in placement().items() if where[0] == side):
        xs, ys = zip(*boxes[ref])
        box = [(min(xs)-2, min(ys)-2), (max(xs)+2, min(ys)-2), (max(xs)+2, max(ys)+2), (min(xs)-2, max(ys)+2)]
        yield '.5 w '+shape(box, '.45 .48 .52', 'S')
        size = min(12, max(4, (box[1][0]-box[0][0])/2.1))
        yield label((box[0][0]+box[1][0])/2, (box[0][1]+box[2][1])/2, size, ref)


def write(path):
    pages = ['\n'.join(face(side)).encode() for side in 'FB']
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               b'<< /Type /Pages /Count 2 /Kids [5 0 R 7 0 R] >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>']
    for i, page in enumerate(pages):
        objects.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >>'
                       b' /Contents %d 0 R >>' % (*PAGE, 6+2*i))
        objects.append(b'<< /Length %d >>\nstream\n%s\nendstream' % (len(page), page))
    out, offsets = b'%PDF-1.4\n', []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n%s\nendobj\n' % (i, body)
    table = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects)+1)
    out += b''.join(b'%010d 00000 n \n' % o for o in offsets)
    out += b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects)+1, table)
    path.write_bytes(out)
