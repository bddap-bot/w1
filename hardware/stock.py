"""Read live stock and price for every order code: python3 hardware/stock.py

Writes hardware/fab/stock.csv and price.csv. Fails if the assembly house holds
less than three orders of five boards (B3) of any part.
"""
import csv
import datetime
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from board import pad_outlines
from circuit import ITEMS, PARTS
from fab import OUT

URL = 'https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList/v2'
BOARDS = 15
FEES = 'https://jlcpcb.com/help/article/pcb-assembly-price'
QUOTE = 'https://cart.jlcpcb.com/quote'
# Assembled: boards made, their price and the freight. Read from the quote page on 1 January 2027
# for 72 x 72 boards with ORDER.md's options, sent to the US.
ORDERS = {2: (5, 26.25, 25.54), 5: (5, 26.25, 25.54), 10: (10, 32.85, 25.54), 20: (20, 57.85, 25.54), 50: (50, 80.65, 30.43)}
DUTY = .375  # https://jlcpcb.com/help/article/us-tariff-policy-faq, PCB and SMT from 31 December 2026
HIDDEN_JOINTS = {'BMD-340', 'DLH0010A', 'TDFN-8_2x2', 'LGA-12_2x2', 'HLGA-10_2x2', 'VEML3328', 'LGA-5_3.5x2.65_Mic',
                 'VSOP38338', 'DPY0002A'}


def fetch(item):
    body = json.dumps({'keyword': item.lcsc, 'currentPage': 1, 'pageSize': 20}).encode()
    request = urllib.request.Request(URL, body, {'content-type': 'application/json', 'user-agent': 'Mozilla/5.0'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as r:
                found = json.load(r)['data']['componentPageInfo']['list'] or []
            return next(p for p in found if p['componentCode'] == item.lcsc)
        except (OSError, StopIteration, TypeError):
            if attempt == 3:
                raise
            time.sleep(2**attempt)


def cost(part, count):
    count = max(count+part['lossNumber'], part['leastPatchNumber'] or 1)
    tier = [p for p in part['componentPrices'] if p['startNumber'] <= count]
    return count*min(p['productPrice'] for p in tier or part['componentPrices'])


def xray(count):
    return count*next(each for most, each in [(10, 1.64), (50, .82), (200, .49), (500, .33), (1000, .25)] if count <= most)


def price(parts):
    """Cost lines in USD for each order size."""
    joints = sum(bool(side) and not name.startswith('TP') for name, _, side, _, _ in pad_outlines())
    hidden = sum(p.item.footprint in HIDDEN_JOINTS for p in PARTS.values())
    lines = [('Bare boards, at least five', lambda n: ORDERS[n][1], QUOTE), ('Via holes of 0.20 mm, 110 CNY', lambda n: 16, QUOTE),
             ('Parts', parts.get, 'stock.csv'),
             ('Setup, two faces', lambda n: 51.12, FEES), ('Stencils, two faces', lambda n: 16.42, FEES),
             (f'Loading {len(ITEMS)} part reels', lambda n: 1.53*len(ITEMS), FEES),
             (f'Placing {joints} joints a board, at least $0.48', lambda n: n*max(.48, .0016*joints), FEES),
             (f'X-ray of {hidden} parts a board', lambda n: xray(n*hidden), FEES),
             ('Fixtures, packing and placement confirmation', lambda n: 8.21*(2 if n < 30 else 3)+.50+.45, FEES)]
    rows = [(name, *[cost(n) for n in ORDERS], source) for name, cost, source in lines]
    goods = [sum(column) for column in zip(*[r[1:-1] for r in rows])]
    rows.append(('Before freight and duty', *goods, ''))
    rows.append(('Freight, UPS Express Saver', *[freight for _, _, freight in ORDERS.values()], QUOTE))
    rows.append((f'US duty, {DUTY:.1%} of the goods', *[DUTY*g for g in goods], 'https://jlcpcb.com/help/article/us-tariff-policy-faq'))
    total = [g*(1+DUTY)+freight for g, (_, _, freight) in zip(goods, ORDERS.values())]
    rows.append(('Delivered', *total, ''))
    rows.append(('Delivered, per assembled board', *[t/n for t, n in zip(total, ORDERS)], ''))
    return rows


def main():
    items = list(ITEMS.values())
    with ThreadPoolExecutor(6) as pool:
        found = list(pool.map(fetch, items))
    short, total, rows = [], dict.fromkeys(ORDERS, 0), []
    for item, part in zip(items, found):
        each = sum(p.item is item for p in PARTS.values())
        if part['stockCount'] < BOARDS*each:
            short.append(item.mpn)
        for boards in ORDERS:
            total[boards] += cost(part, boards*each)
        rows.append([item.lcsc, item.mpn, part['componentModelEn'], part['componentLibraryType'], each, BOARDS*each,
                     part['stockCount'], *[f'{cost(part, b*each):.2f}' for b in ORDERS]])
    now = datetime.datetime.now(datetime.timezone.utc)
    with (OUT/'stock.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['Order code', 'Part number', 'House part number', 'Library', 'Per board', 'Needed', 'In stock',
                    *[f'USD for {b} boards' for b in ORDERS], f'read {now:%Y-%m-%d %H:%M} UTC'])
        w.writerows(rows)
    wrong = [row[0] for row in rows if row[1] != row[2]]
    if wrong:
        print('ANOTHER PART under', *wrong)
    priced = price(total)
    with (OUT/'price.csv').open('w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(['USD', *[f'{b} assembled' for b in ORDERS], 'Source'])
        for name, *costs, source in priced:
            w.writerow([name, *[f'{c:.2f}' for c in costs], source])
            print(f'{name:52}', *[f'{c:9.2f}' for c in costs])
    if short:
        print('SHORT:', *short)
    if short or wrong:
        sys.exit(1)
    print(f'all {len(rows)} order codes in stock for {BOARDS} boards')


if __name__ == '__main__':
    main()
