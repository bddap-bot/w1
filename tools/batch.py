"""Fill site/batch.html from the price, stock, parts and case lists."""
import csv
import html
import re
import subprocess
import tempfile
from math import ceil
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FAB = ROOT/'hardware/fab'
# Digi-Key and Adafruit list prices on 1 January 2027, by quantity.
DISPLAY = {1: 12.39, 10: 9.60, 100: 7.97}
PACK = {1: 5.95, 10: 5.36}
SHIPPING = 50  # allowance for the shops in the case list, one parcel each


def rows(name):
    with (FAB/name).open() as f:
        return list(csv.DictReader(f))


def tier(prices, count):
    return prices[max(n for n in prices if n <= count)]


def case(count):
    """The case guide's basket. It buys straps and filters singly and the rest in packages that do five."""
    basket = re.search(r'\| Item \| Buy \| USD \|\n.*?\n(.*?)\n\| \*\*B6', (ROOT/'case/README.md').read_text(), re.S).group(1)
    total = 0
    for line in basket.splitlines():
        _, buy, cost = [cell.strip() for cell in line.strip('|').rsplit('|', 2)]
        total += float(cost)*(count/5 if buy.startswith('Five') else ceil(count/5))
    return total


def table(head, body, foot=()):
    def line(cells, tag='td'):
        return '<tr>'+''.join(f'<{tag}>{cell}</{tag}>' for cell in cells)+'</tr>'
    return (f'<div class="wide"><table><thead>{line(head, "th")}</thead><tbody>{"".join(map(line, body))}</tbody>'
            f'<tfoot>{"".join(map(line, foot))}</tfoot></table></div>')


def prices():
    board = {row['USD']: row for row in rows('price.csv')}
    sizes = [int(key.split()[0]) for key in board['Delivered'] if key.endswith('assembled')]
    lines = {'Assembled board, freight and US duty paid': [float(board['Delivered'][f'{n} assembled']) for n in sizes],
             'Display': [n*tier(DISPLAY, n) for n in sizes], 'Battery': [n*tier(PACK, n) for n in sizes],
             'Case materials and strap': [case(n) for n in sizes], 'Shipping from the shops, allowance': [SHIPPING]*len(sizes)}
    each = [sum(column)/n for n, column in zip(sizes, zip(*lines.values()))]
    return table(['US$ a watch', *[f'{n} made' for n in sizes]],
                 [[name, *[f'{v/n:.2f}' for v, n in zip(values, sizes)]] for name, values in lines.items()],
                 [['Each watch', *[f'{v:.0f}' for v in each]], ['The whole batch', *[f'{v*n:,.0f}' for v, n in zip(each, sizes)]]])


def parts():
    stock = {row['Order code']: row for row in rows('stock.csv')}
    body = []
    for row in rows('W1-BOM.csv'):
        code, refs = row['JLCPCB Part #'], row['Designator'].split(',')
        live = stock[code]
        body.append([html.escape(', '.join(refs)), len(refs), html.escape(row['Comment']),
                     f'{html.escape(row["Manufacturer"])} <a href="https://jlcpcb.com/partdetail/{code}">{html.escape(row["Manufacturer Part Number"])}</a>',
                     *[f'{each:.2f}' if each >= .005 else 'under 0.01' for each in
                       (float(live[f'USD for {n} boards'])/n for n in (5, 50))]])
    return table(['Reference', 'Each', 'What', 'Part', 'US$ at 5', 'US$ at 50'], body)


def render(out):
    """The bare board as it arrives, out of its frame."""
    for side in 'top', 'bottom':
        with tempfile.TemporaryDirectory() as folder:
            shot = Path(folder)/'board.png'
            subprocess.run(['kicad-cli', 'pcb', 'render', '--side', side, '-w', '2400', '--height', '2000', '-o', shot,
                            ROOT/'hardware/W1.kicad_pcb'], check=True, stdout=subprocess.DEVNULL)
            with Image.open(shot) as image:
                w, h = image.size
                page = Image.new('RGBA', image.size, '#edf2f0')
                page.alpha_composite(image.convert('RGBA'))
                page.convert('RGB').crop((int(w*.235), int(h*.258), int(w*.765), int(h*.742))).save(out/f'bare-{side}.png')


def write(pages, rev, dimensions, style):
    render(pages/'board')
    read = next(key for key in rows('stock.csv')[0] if key.startswith('read '))[5:15]
    text = (ROOT/'site/batch.html').read_text()
    for key, value in {'STYLE': style, 'DIMENSIONS': dimensions, 'PRICES': prices(), 'PARTS': parts(), 'READ': read, 'REV': rev}.items():
        text = text.replace(f'__{key}__', value)
    (pages/'batch.html').write_text(text)
    return text
