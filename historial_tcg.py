"""Crea historial-tcg/ con los precios antiguos de TCGplayer (archivo diario de tcgcsv.com, desde febrero de 2024), en euros del cambio
de cada día. Se ejecuta una sola vez, a mano; después precios.py añade cada día el suyo. Necesita py7zr.
Uso: python historial_tcg.py <carpeta para las descargas>"""
import bisect, datetime, json, pathlib, shutil, subprocess, sys, time, urllib.error, urllib.request
import precios
D = datetime.date
box = pathlib.Path(sys.argv[1]); box.mkdir(parents=True, exist_ok=True)
yesterday = datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(1)
days = precios.keep([(D(2024, 2, 8) + datetime.timedelta(i)).isoformat() for i in range((yesterday - D(2024, 2, 8)).days + 1)])
print(len(days), 'días', flush=True)
rates = precios.get(f'https://api.frankfurter.dev/v1/2024-02-01..{yesterday}?base=EUR&symbols=USD')['rates']
known = sorted(rates)
links = json.loads((precios.HERE / 'enlaces.json').read_text('utf-8'))
series = {'en': {}, 'ja': {}}
used = []
for d in days:
    f = box / f'{d}.7z'
    if not f.exists():
        # El servidor limita las descargas: una cada medio minuto, y si se queja, diez minutos de espera.
        for wait in (600,) * 6 + (0,):
            try:
                with urllib.request.urlopen(urllib.request.Request(f'https://tcgcsv.com/archive/tcgplayer/prices-{d}.ppmd.7z', headers={'User-Agent': 'FundasPrecios/1.0'}), timeout=120) as r: f.write_bytes(r.read())
                break
            except urllib.error.HTTPError as e:
                print('falta', d, e.code, flush=True)
                if e.code == 404: break
                if e.code != 429 or not wait: raise
                time.sleep(wait)
        if not f.exists(): continue
        time.sleep(30)
    out = box / d
    if not out.exists():
        import py7zr
        with py7zr.SevenZipFile(f) as z: z.extract(out, targets=[n for n in z.getnames() if n.split('/')[1:2] in (['3'], ['85'])])
    rate = rates[known[bisect.bisect_right(known, d) - 1]]['USD']
    got = {}
    for c in '3', '85':
        got[c] = {}
        for p in out.glob(f'*/{c}/*/prices'): got[c].update(precios.market(json.loads(p.read_text('utf-8'))['results'], rate))
    day = {'en': {k: got['3'][i] for k, i in links['tcg'].items() if i in got['3']}, 'ja': {str(i): v for i, v in got['85'].items()}}
    print(d, {l: len(v) for l, v in day.items()}, flush=True)
    for l, v in day.items():
        for k, x in v.items(): series[l].setdefault(k, {})[d] = abs(x)
    used.append(d); shutil.rmtree(out)
dest = precios.HERE / 'historial-tcg'; dest.mkdir(exist_ok=True)
for l, s in series.items():
    for n in range(precios.PARTS):
        p = {k: precios.pack([v.get(d, 0) for d in used]) for k, v in sorted(s.items()) if precios.part(k) == n}
        (dest / f'{l}-{n}.json').write_text(json.dumps({'days': used, 'p': p}, separators=(',', ':')), 'utf-8')
print('hecho', sum(f.stat().st_size for f in dest.iterdir()) // 1024, 'KB')
