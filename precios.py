"""Crea salida/{ja,en,zh}.json con los precios de cada carta en céntimos de euro (en vale también para las españolas).
cm: Cardmarket (guía pública). id: su producto en Cardmarket. tcg: TCGplayer, a través de tcgcsv.com, pasado a euros.
tid: su producto en TCGplayer (en las japonesas es la propia clave). TCGplayer no tiene cartas chinas.
ct-{ja,en,es,zh}.json: CardTrader, [precio, ficha]: el anuncio más barato en Near Mint, en el idioma de la carta y de un vendedor
de la UE. Necesita la clave de su API en CARDTRADER_TOKEN; sin ella no se tocan esos archivos.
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
    # Una venta suelta a menos de la mitad de lo normal suele ser una carta estropeada: no cuenta.
    return [v for v in a if v >= statistics.median(a) / 2]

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
            # Lo más barato entre la tendencia, ya sin lo que se suele pasar, y las medias de 1, 7 y 30 días;
            # pero no menos que el anuncio más barato que hay, porque a ese precio nadie la vende.
            best = min([value * (1 - discount(points, value))] + averages(g, k))
            return round(max(best, min(g.get('low' + k) or 0, value)) * 100) or 1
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
        best = {}
        for r in get(f"{base}/{g['groupId']}/prices")['results']:
            v, kind = r['marketPrice'] or -(r['lowPrice'] or 0), r['subTypeName']
            rank = (v > 0, '1st' not in kind, 'Reverse' not in kind, kind == 'Normal')
            if v and rank > best.get(r['productId'], ((),))[0]: best[r['productId']] = (rank, v)
        for i, (_, v) in best.items(): out[i if category == 3 else str(i)] = round(v / RATE * 100) or 1
    return out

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
    languages = {'en': 'en', 'es': 'es', 'ja': 'jp', 'zh': 'zh-CN'}
    def one(expansion):
        found = trader(f'marketplace/products?expansion_id={expansion}')
        return {int(card): {l: lowest(offers, code) for l, code in languages.items()} for card, offers in found.items()}
    best = {}
    for part in many(one, links['ctsets']): best.update(part)
    for l, least in ('en', 12000), ('es', 6000), ('ja', 12000), ('zh', 5000):
        p = {}
        for card, i in links['ct']['en' if l == 'es' else l].items():
            v, ref = best.get(i, {}).get(l, 0), max((abs(x.get(card, 0)) for x in known['en' if l == 'es' else l]), default=0)
            # Anuncios de relleno (10.000 € por una carta corriente): no son un precio.
            if v > 5000 and (v > 5 * ref if ref else v > 100000): v = 0
            p[card] = [v, i]
        if sum(v > 0 for v, _ in p.values()) < least: raise SystemExit(f'ct-{l}: muy pocos precios, no se guarda')
        write(f'ct-{l}', {}, p=p)
        print('   con precio', sum(v > 0 for v, _ in p.values()), flush=True)

def main():
    global GUIDE, RATE
    links = json.loads((HERE / 'enlaces.json').read_text('utf-8'))
    GUIDE = {g['idProduct']: g for g in get('https://downloads.s3.cardmarket.com/productCatalog/priceGuide/price_guide_6.json')['priceGuides']}
    cm = {l: cardmarket(links[l]) for l in ('en', 'ja', 'zh')}
    failed, tcg = False, {}
    write('zh', {'cm': 6000}, cm=cm['zh'], id=links['zh'])
    try:
        RATE = get('https://api.frankfurter.dev/v1/latest?base=EUR&symbols=USD')['rates']['USD']  # cambio del Banco Central Europeo
        prices, tcg['ja'] = many(tcgplayer, (3, 85))
        tcg['en'] = {k: prices[i] for k, i in links['tcg'].items() if i in prices}
        write('en', {'cm': 15000, 'tcg': 12000}, cm=cm['en'], id=links['en'], tcg=tcg['en'], tid=links['tcg'])
        write('ja', {'cm': 15000, 'tcg': 15000}, cm=cm['ja'], id=links['ja'], tcg=tcg['ja'])
    except (Exception, SystemExit) as e: failed = True; print('ERROR TCGplayer', repr(e), flush=True)
    if os.environ.get('CARDTRADER_TOKEN') or (HERE.parent / 'build' / 'cardtrader.txt').exists():
        try: cardtrader(links, {l: [cm[l], tcg.get(l, {})] for l in cm})
        except (Exception, SystemExit) as e: failed = True; print('ERROR CardTrader', repr(e), flush=True)
    sys.exit(failed)

if __name__ == '__main__': main()
