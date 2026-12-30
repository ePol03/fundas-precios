"""Crea salida/{ja,en,zh}.json con los precios de cada carta en céntimos de euro (en vale también para las españolas).
cm: Cardmarket (guía pública). id: su producto en Cardmarket. tcg: TCGplayer, a través de tcgcsv.com, pasado a euros.
tid: su producto en TCGplayer (en las japonesas es la propia clave). TCGplayer no tiene cartas chinas.
ct-{ja,en,es,zh}.json: CardTrader, [precio, ficha]: el anuncio más barato en Near Mint, en el idioma de la carta y de un vendedor
de la UE. Necesita la clave de su API en CARDTRADER_TOKEN; sin ella no se tocan esos archivos.
h/{ja,en,zh}-{0..15}.json: historial de Cardmarket, un valor por día de «days»; vacío: igual que el anterior; 0: sin precio.
g/{ja,en}-{0..15}.json: lo mismo, con los precios de TCGplayer. Empieza en 2024 con lo que hay en historial-tcg/ (lo crea historial_tcg.py).
ant (en los archivos de cada idioma): lo que valían el día anterior del historial las cartas que han cambiado.
Un número negativo significa que no hay ventas recientes y es el precio más bajo de quien la vende."""
import concurrent.futures, datetime, json, math, os, pathlib, statistics, sys, time, urllib.error, urllib.request
HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / 'salida'

def get(url):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'FundasPrecios/1.0'}), timeout=60) as r:
                return json.loads(r.read())
        except Exception:
            if n == 3: raise
            time.sleep(2 + 4 * n)

def averages(g, k=''):
    a = [g[n + k] for n in ('avg1', 'avg7', 'avg30') if g.get(n + k)]
    # Una venta suelta a menos de la quinta parte de lo normal es un error, no un precio.
    return [v for v in a if v >= statistics.median(a) / 5]

def excess(ids):
    """Cuánto se pasa la tendencia, según lo que vale la carta: [(log del precio, parte que sobra)]."""
    points = []
    for low, high in (0, 1), (1, 5), (5, 20), (20, 50), (50, 100), (100, 300), (300, 1e9):
        cards = [(g['trend'], statistics.median(g[n] for n in ('avg1', 'avg7', 'avg30'))) for g in map(GUIDE.get, set(ids.values()))
                 if g and low <= (g.get('trend') or -1) < high and g['trend'] > 0 and all(g.get(n) for n in ('avg1', 'avg7', 'avg30'))]
        if len(cards) >= 40:
            points.append((math.log(statistics.median(t for t, _ in cards)), min(.4, max(0, 1 - statistics.median(m / t for t, m in cards)))))
    return points

def discount(points, trend):
    x = math.log(trend)
    if not points or x <= points[0][0]: return points[0][1] if points else 0
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1: return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]

def cents(g, points=()):
    for k in ('', '-holo'):
        trend, avg = g.get('trend' + k), g.get('avg30' + k) or g.get('avg7' + k) or g.get('avg' + k)
        # En cartas que casi no se venden, la tendencia de Cardmarket a veces cae a céntimos sin sentido.
        value = avg if avg and (not trend or trend < avg / 5) else trend
        if value:
            # Lo más barato entre la tendencia, ya sin lo que se suele pasar, y las medias de 1, 7 y 30 días.
            return round(min([value * (1 - discount(points, value))] + averages(g, k)) * 100) or 1
    low = g.get('low') or g.get('low-holo')
    return -round(low * 100) if low else 0

def cardmarket(ids):
    points = excess(ids)
    print('   la tendencia se pasa', [(round(math.exp(x), 2), f'{y:.1%}') for x, y in points], flush=True)
    p = {card: cents(GUIDE[i], points) for card, i in ids.items() if i in GUIDE}
    return {k: v for k, v in p.items() if v}

def tcgplayer(category):
    """Precio de cada producto: el de la versión normal; una con ventas gana a otra sin ellas."""
    base, out = f'https://tcgcsv.com/tcgplayer/{category}', {}
    for g in get(base + '/groups')['results']:
        time.sleep(.1)
        for i, v in market(get(f"{base}/{g['groupId']}/prices")['results'], RATE).items(): out[i if category == 3 else str(i)] = v
    return out

def market(rows, rate):
    best = {}
    for r in rows:
        v, kind = r['marketPrice'] or -(r['lowPrice'] or 0), r['subTypeName']
        rank = (v > 0, '1st' not in kind, 'Reverse' not in kind, kind == 'Normal')
        if v and rank > best.get(r['productId'], ((),))[0]: best[r['productId']] = (rank, v)
    return {i: round(v / rate * 100) or 1 for i, (_, v) in best.items()}

def write(name, least, **data):
    for k, n in least.items():
        if len(data[k]) < n: raise SystemExit(f'{name}: solo {len(data[k])} precios en {k}, no se guarda')
    OUT.mkdir(exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    (OUT / f'{name}.json').write_text(json.dumps({'date': now, **data}, separators=(',', ':')), encoding='utf-8')
    print(name, {k: len(v) for k, v in data.items()}, flush=True)

EU = set('AT BE BG HR CY CZ DK EE FI FR DE GR EL HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE'.split())

def trader(path):
    key = os.environ.get('CARDTRADER_TOKEN') or (HERE.parent / 'build' / 'cardtrader.txt').read_text('utf-8-sig')
    for n in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request('https://api.cardtrader.com/api/v2/' + path, headers={'Authorization': 'Bearer ' + key.strip(), 'User-Agent': 'FundasPrecios/1.0'}), timeout=90) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if n == 5 or e.code not in (429, 500, 502, 503, 504): raise
            time.sleep(min(30, int(e.headers.get('Retry-After') or 2 + 3 * n)))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if n == 5: raise
            time.sleep(2 + 3 * n)

def many(work, items):
    with concurrent.futures.ThreadPoolExecutor(5) as pool: return list(pool.map(work, items))

def lowest(offers, language):
    good = []
    for o in offers:
        h = o['properties_hash']
        if h.get('pokemon_language') == language and h.get('condition') == 'Near Mint' and o['user'].get('country_code') in EU and o['price']['currency'] == 'EUR' \
                and o['quantity'] > 0 and (o.get('bundle_size') or 1) == 1 and not (h.get('signed') or h.get('altered') or o.get('graded')):
            # Primero las normales: la versión reverse o de primera edición es otra carta.
            good.append((bool(h.get('pokemon_reverse')) + bool(h.get('first_edition')), o['price']['cents']))
    return min(good)[1] if good else 0

def cardtrader(links, known):
    languages = {'en': 'en', 'es': 'es', 'ja': 'jp', 'zh': 'zh-CN', 'tw': 'zh-TW'}  # tw: las de Taiwán, cuya clave empieza así
    def one(expansion):
        found = trader(f'marketplace/products?expansion_id={expansion}')
        return {int(card): {l: lowest(offers, code) for l, code in languages.items()} for card, offers in found.items()}
    best = {}
    for part in many(one, links['ctsets']): best.update(part)
    for l, least in ('en', 12000), ('es', 6000), ('ja', 12000), ('zh', 5000):
        p = {}
        for card, i in links['ct']['en' if l == 'es' else l].items():
            v, ref = best.get(i, {}).get('tw' if card.startswith('tw.') else l, 0), max((abs(x.get(card, 0)) for x in known['en' if l == 'es' else l]), default=0)
            # Anuncios de relleno (10.000 € por una carta corriente): no son un precio.
            if v > 5000 and (v > 5 * ref if ref else v > 100000): v = 0
            p[card] = [v, i]
        if sum(v > 0 for v, _ in p.values()) < least: raise SystemExit(f'ct-{l}: muy pocos precios, no se guarda')
        write(f'ct-{l}', {}, p=p)
        print('   con precio', sum(v > 0 for v, _ in p.values()), flush=True)

PARTS = 16
part = lambda card: sum(map(ord, card)) % PARTS  # app.js hace la misma cuenta

def keep(days):
    """Días que se guardan: todos los de 40 días; hasta 200, el último de cada semana y de cada mes; después, el último de cada mes."""
    last = datetime.date.fromisoformat(days[-1])
    week, month = {}, {}
    for d in days: week[datetime.date.fromisoformat(d).isocalendar()[:2]] = d; month[d[:7]] = d
    age = lambda d: (last - datetime.date.fromisoformat(d)).days
    return [d for d in days if age(d) < 40 or d in month.values() or age(d) < 200 and d in week.values()]

def unpack(s):
    out = []
    for v in s.split(','): out.append(int(v) if v else out[-1])
    return out

def pack(values):
    return ','.join('' if i and v == values[i - 1] else str(v) for i, v in enumerate(values))

def history(l, cm, least, today=None, where='h'):
    """Añade el día de hoy (o lo sustituye, si ya estaba) y devuelve los precios del día anterior de las cartas que cambian."""
    if len(cm) < least: raise SystemExit(f'{l}: solo {len(cm)} precios, no se guardan en el historial')
    today, before, date = today or datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d'), {}, None
    (OUT / where).mkdir(parents=True, exist_ok=True)
    for n in range(PARTS):
        f = OUT / where / f'{l}-{n}.json'
        if where == 'g' and not f.exists() and (HERE / 'historial-tcg' / f.name).exists(): f.write_bytes((HERE / 'historial-tcg' / f.name).read_bytes())
        old = json.loads(f.read_text('utf-8')) if f.exists() else {'days': [], 'p': {}}
        days = [d for d in old['days'] if d < today]
        if days: date = max(date or '', days[-1])
        new, kept = days + [today], set(keep(days + [today]))
        p = {}
        for card in old['p'].keys() | {c for c in cm if part(c) == n}:
            v = (unpack(old['p'][card]) if card in old['p'] else [0] * len(days))[:len(days)] + [abs(cm.get(card, 0))]
            if days and v[-2] and v[-1] and v[-2] != v[-1]: before[card] = v[-2]
            v = [x for x, d in zip(v, new) if d in kept]
            if any(v): p[card] = pack(v)
        f.write_text(json.dumps({'days': [d for d in new if d in kept], 'p': dict(sorted(p.items()))}, separators=(',', ':')), 'utf-8')
    return {'dia': date, 'p': before}

def main():
    global GUIDE, RATE
    links = json.loads((HERE / 'enlaces.json').read_text('utf-8'))
    GUIDE = {g['idProduct']: g for g in get('https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_6.json')['priceGuides']}
    # Las de Taiwán (tw.) se venden en la ficha de la japonesa: es su mismo precio, no uno de las chinas.
    own = {k: i for k, i in links['zh'].items() if not k.startswith('tw.')}
    cm = {'en': cardmarket(links['en']), 'ja': cardmarket(links['ja']), 'zh': cardmarket(own)}
    shared = {i: cm['ja'][k] for k, i in links['ja'].items() if k in cm['ja']}
    cm['zh'].update({k: shared[i] for k, i in links['zh'].items() if k not in own and i in shared})
    failed, tcg = False, {}
    ant = {l: history(l, cm[l], n) for l, n in (('en', 15000), ('ja', 15000), ('zh', 6000))}
    write('zh', {'cm': 6000}, cm=cm['zh'], id=links['zh'], ant=ant['zh'])
    try:
        RATE = get('https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD')['rates']['USD']  # cambio del Banco Central Europeo
        prices, tcg['ja'] = many(tcgplayer, (3, 85))
        tcg['en'] = {k: prices[i] for k, i in links['tcg'].items() if i in prices}
        write('en', {'cm': 15000, 'tcg': 12000}, cm=cm['en'], id=links['en'], ant=ant['en'], tcg=tcg['en'], tid=links['tcg'])
        write('ja', {'cm': 15000, 'tcg': 15000}, cm=cm['ja'], id=links['ja'], ant=ant['ja'], tcg=tcg['ja'])
        for l in tcg: history(l, tcg[l], 12000, where='g')
    except (Exception, SystemExit) as e: failed = True; print('ERROR TCGplayer', repr(e), flush=True)
    if os.environ.get('CARDTRADER_TOKEN') or (HERE.parent / 'build' / 'cardtrader.txt').exists():
        try: cardtrader(links, {l: [cm[l], tcg.get(l, {})] for l in cm})
        except (Exception, SystemExit) as e: failed = True; print('ERROR CardTrader', repr(e), flush=True)
    sys.exit(failed)

if __name__ == '__main__': main()
