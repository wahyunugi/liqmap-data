"""Binance FUTURES order-book depth history from Binance's public archive (Wahyu, 3 Dec 2026). Standard library only.

Binance blocks its live futures API from US servers (GitHub), but publishes one file per day per coin at
  data.binance.vision/data/futures/um/daily/bookDepth/{SYM}/{SYM}-bookDepth-{YYYY-MM-DD}.zip
with frequent snapshots of how much is resting in the order book within a set percentage of the price (negative
percentage = buy orders below, positive = sell orders above; depth in coins, notional in USDT). Each day's file appears
about a day later, so this is history, not live. This collector reduces each day to one row per hour and percentage:
the MEDIAN over the snapshots of that hour (a wall that shows for seconds counts less).
Runs every hour from the collect workflow: first the newest missing days, then older days back to the start of the
archive, at most MAX_FILES files and BUDGET seconds per run, so the history fills in over a few days and then only the
new day is added.
Output: data/orderbook/binance_futures_depth/{COIN}_{YYYY}.csv   t (hour, UTC seconds), pct, depth, notional, snaps
State:  data/orderbook/binance_futures_depth/state.json  (days done, days missing on the server)
    python collector/bookdepth_archive.py
"""
import csv, io, json, os, re, statistics, sys, time, urllib.error, urllib.parse, urllib.request, zipfile
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "orderbook", "binance_futures_depth")
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILES = "https://data.binance.vision/"
UA = "liqmap-data collector (https://github.com/wahyunugi/liqmap-data)"
SYMS = ("BTCUSDT", "ETHUSDT")
MAX_FILES, BUDGET = 120, 240          # per run, shared equally between the coins
COLS = ["t", "pct", "depth", "notional", "snaps"]


def fetch(url, tries=3):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404: raise
            last = e
        except urllib.error.URLError as e:
            last = e
        time.sleep(2 + 3 * i)
    raise last


def keys(sym, fetch=fetch):
    prefix = f"data/futures/um/daily/bookDepth/{sym}/"; out, marker = [], ""
    while True:
        txt = fetch(f"{S3}?prefix={urllib.parse.quote(prefix)}&marker={urllib.parse.quote(marker)}").decode()
        got = re.findall(r"<Key>([^<]+)</Key>", txt); out += got
        if "<IsTruncated>true</IsTruncated>" not in txt or not got: break
        marker = got[-1]
    return sorted(k for k in out if k.endswith(".zip"))


def ts(x):
    x = x.strip()
    if x.isdigit(): v = int(x); return v // 1000 if v > 10**11 else v
    return int(datetime.strptime(x[:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())


def hourly(raw):
    """zip bytes -> list of rows {t, pct, depth, notional, snaps}"""
    z = zipfile.ZipFile(io.BytesIO(raw)); txt = z.read(z.namelist()[0]).decode()
    rd = csv.reader(io.StringIO(txt)); first = next(rd)
    if not first[0].replace(".", "").strip().isdigit() and not re.match(r"\d{4}-\d\d-\d\d", first[0]):
        head = [h.strip().lower() for h in first]                       # header row
    else:
        head = ["timestamp", "percentage", "depth", "notional"]; rd = csv.reader(io.StringIO(txt))
    need = ("timestamp", "percentage", "depth", "notional")
    if not all(n in head for n in need): raise ValueError(f"unexpected columns {head}")
    ix = [head.index(n) for n in need]; groups = {}
    for r in rd:
        if not r: continue
        t = ts(r[ix[0]]) // 3600 * 3600; p = float(r[ix[1]])
        g = groups.setdefault((t, p), ([], [])); g[0].append(float(r[ix[2]])); g[1].append(float(r[ix[3]]))
    return [dict(t=t, pct=p, depth=round(statistics.median(d), 3), notional=round(statistics.median(n)), snaps=len(d))
            for (t, p), (d, n) in sorted(groups.items())]


def save(coin, rows):
    by_year = {}
    for r in rows: by_year.setdefault(datetime.fromtimestamp(r["t"], timezone.utc).year, []).append(r)
    for y, rs in by_year.items():
        p = os.path.join(OUT, f"{coin}_{y}.csv"); old = {}
        if os.path.exists(p):
            with open(p) as fh: old = {(int(x["t"]), float(x["pct"])): x for x in csv.DictReader(fh)}
        for r in rs: old[(r["t"], r["pct"])] = r
        with open(p + ".tmp", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader()
            for k in sorted(old): w.writerow({c: old[k][c] for c in COLS})
        os.replace(p + ".tmp", p)


def run(fetch=fetch, max_files=MAX_FILES, budget=BUDGET):
    os.makedirs(OUT, exist_ok=True); sp = os.path.join(OUT, "state.json")
    state = json.load(open(sp)) if os.path.exists(sp) else {}
    t0 = time.time(); done_n = 0; bad = 0
    for sym in SYMS:
        st = state.setdefault(sym, {"done": []}); done = set(st["done"])
        try: ks = keys(sym, fetch)
        except Exception as e:
            print(f"{sym}: listing failed {e!r}"[:200], file=sys.stderr); bad += 1; continue
        todo = [k for k in reversed(ks) if k.split("-bookDepth-")[1][:10] not in done]   # newest first
        st["first"], st["last"], st["available"] = (ks[0].split("-bookDepth-")[1][:10] if ks else None,
                                                   ks[-1].split("-bookDepth-")[1][:10] if ks else None, len(ks))
        got = []; n_sym = 0; t_sym = time.time()
        for k in todo:
            if n_sym >= max_files // len(SYMS) or time.time() - t_sym > budget / len(SYMS): break
            day = k.split("-bookDepth-")[1][:10]
            try:
                got += hourly(fetch(FILES + k)); done.add(day); n_sym += 1
            except Exception as e:
                print(f"{sym} {day}: failed {e!r}"[:200], file=sys.stderr); bad += 1
                if bad > 10: break
        if got: save(sym[:3], got)
        st["done"] = sorted(done)
        print(f"{sym}: archive {st['first']} to {st['last']} ({st['available']} days); done {len(done)}; "
              f"this run {len([1 for _ in got]) and len({r['t'] // 86400 for r in got})} days, {len(got)} rows")
    json.dump(state, open(sp + ".tmp", "w"), indent=0); os.replace(sp + ".tmp", sp)
    return bad


if __name__ == "__main__":
    run(); sys.exit(0)
