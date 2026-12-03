"""Order books of Binance spot and Coinbase for BTC and ETH, every hour from the collect workflow (Wahyu, 3 Dec 2026).

Why: the Hyperliquid book (collector/orderbook.py) is one small venue; Binance is where the crowd trades and Coinbase is
where US buyers (ETFs, funds) trade. Binance FUTURES books cannot be read live from GitHub (Binance blocks US servers,
HTTP 451); their history comes from Binance's public archive instead (collector/bookdepth_archive.py).
Sources (public, no key):
  binance_spot  data-api.binance.vision/api/v3/depth?symbol=BTCUSDT&limit=5000  (best 5,000 price levels per side, USDT)
  coinbase      api.exchange.coinbase.com/products/BTC-USD/book?level=2          (the whole book, grouped by price, USD)
Each run takes 3 snapshots 20 seconds apart per book and keeps the MEDIAN per price bin, so an order that shows for a few
seconds (or a fake one that is pulled) counts less. A snapshot is a rough guide: books change every second.
Output:
  data/orderbook/{src}/{COIN}_{YYYY-MM}.csv   t, coin, step, side, px, sz, usd, n   price bins within 3% of the middle
      price: BTC $100 bins, ETH $10 bins (same as the Hyperliquid file); px = bin start; n = price levels in the bin
  data/orderbook/depth/{COIN}_{YYYY-MM}.csv   t, src, coin, pct, bid_usd, ask_usd   all orders within pct% below (bids,
      buy orders) and above (asks, sell orders) the middle price, pct = 0.2, 0.5, 1, 2, 3, 5, 10; empty when the book
      returned does not reach that far (Binance's 5,000 levels often stop within a few %)
Standard library only.
    python collector/books.py
"""
import csv, json, math, os, statistics, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "orderbook")
UA = "liqmap-data collector (https://github.com/wahyunugi/liqmap-data)"
STEP = {"BTC": 100.0, "ETH": 10.0}
BAND = 0.03
PCTS = (0.2, 0.5, 1, 2, 3, 5, 10)
SNAPS, GAP = 3, 20
SRC = {
    "binance_spot": lambda c: f"https://data-api.binance.vision/api/v3/depth?symbol={c}USDT&limit=5000",
    "coinbase": lambda c: f"https://api.exchange.coinbase.com/products/{c}-USD/book?level=2",
}
LCOLS = ["t", "coin", "step", "side", "px", "sz", "usd", "n"]
DCOLS = ["t", "src", "coin", "pct", "bid_usd", "ask_usd"]


def get(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503, 504): raise
        except urllib.error.URLError as e:
            last = e
        time.sleep(2 + 3 * attempt)
    raise last


def parse(j):
    """-> (bids, asks) as lists of (price, size), best first"""
    b = [(float(x[0]), float(x[1])) for x in j["bids"]]; a = [(float(x[0]), float(x[1])) for x in j["asks"]]
    b.sort(key=lambda x: -x[0]); a.sort(key=lambda x: x[0])
    return b, a


def snapshot(bids, asks, coin):
    """one snapshot -> (bins {(side, px): (sz, n)}, depth {pct: (bid_usd or None, ask_usd or None)}, mid)"""
    mid = (bids[0][0] + asks[0][0]) / 2; st = STEP[coin]; bins = {}
    for side, lv in (("bid", bids), ("ask", asks)):
        for px, sz in lv:
            if abs(px / mid - 1) > BAND: continue
            k = (side, math.floor(px / st) * st); s, n = bins.get(k, (0.0, 0)); bins[k] = (s + sz, n + 1)
    depth = {}
    for p in PCTS:
        lo, hi = mid * (1 - p / 100), mid * (1 + p / 100)
        bu = sum(px * sz for px, sz in bids if px >= lo) if bids[-1][0] <= lo else None   # book reaches that far?
        au = sum(px * sz for px, sz in asks if px <= hi) if asks[-1][0] >= hi else None
        depth[p] = (bu, au)
    return bins, depth, mid


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def append(path, cols, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True); new = not os.path.exists(path)
    with open(path, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        if new: w.writeheader()
        w.writerows(rows)


def run(now=None, get=get, snaps=SNAPS, gap=GAP):
    now = now or int(time.time()); t = now // 3600 * 3600; month = f"{datetime.fromtimestamp(t, timezone.utc):%Y-%m}"
    seen = {(s, c): [] for s in SRC for c in STEP}; bad = 0
    for k in range(snaps):
        for (s, c) in seen:
            try: seen[(s, c)].append(snapshot(*parse(get(SRC[s](c))), c))
            except Exception as e: print(f"{s} {c}: snapshot {k + 1} failed {e!r}"[:200], file=sys.stderr)
        if k < snaps - 1: time.sleep(gap)
    for (s, c), sn in seen.items():
        if not sn: bad += 1; continue
        keys = set().union(*[x[0] for x in sn]); lrows = []
        for side, px in sorted(keys):
            sz = statistics.median(x[0].get((side, px), (0.0, 0))[0] for x in sn)
            n = statistics.median(x[0].get((side, px), (0.0, 0))[1] for x in sn)
            if sz > 0: lrows.append(dict(t=t, coin=c, step=STEP[c], side=side, px=px, sz=round(sz, 4), usd=round(sz * (px + STEP[c] / 2)), n=n))
        drows = []
        for p in PCTS:
            b, a = med(x[1][p][0] for x in sn), med(x[1][p][1] for x in sn)
            drows.append(dict(t=t, src=s, coin=c, pct=p, bid_usd="" if b is None else round(b), ask_usd="" if a is None else round(a)))
        append(os.path.join(OUT, s, f"{c}_{month}.csv"), LCOLS, lrows)
        append(os.path.join(OUT, "depth", f"{c}_{month}.csv"), DCOLS, drows)
        d1 = next(r for r in drows if r["pct"] == 1)
        reach = max([p for p in PCTS if next(r for r in drows if r["pct"] == p)["bid_usd"] != ""] or [0])
        print(f"{s} {c}: {len(sn)} snapshots, {len(lrows)} bins; within 1%: buy ${(d1['bid_usd'] or 0) / 1e6:.1f}M, "
              f"sell ${(d1['ask_usd'] or 0) / 1e6:.1f}M; book reaches {reach}% below")
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() == len(SRC) * len(STEP) else 0)
