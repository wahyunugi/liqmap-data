"""Hyperliquid order book depth for BTC and ETH, snapshot every hour by the collect workflow (Wahyu, 1 Dec 2026).

Hyperliquid's public order book (info endpoint, type l2Book) returns at most 20 price levels per side. With nSigFigs the
levels are grouped by significant figures:
  nSigFigs 3 -> BTC in $100 steps (about +/- $2,000 around price), ETH in $10 steps (about +/- $200)
  nSigFigs 2 -> BTC in $1,000 steps (about +/- $20,000), ETH in $100 steps (about +/- $2,000)
Each run takes 3 snapshots 20 seconds apart and keeps the MEDIAN size per price level, so one big order that appears for
a few seconds (or a fake order that is pulled) counts less. A snapshot is only a rough guide: books change every second.
Binance spot and Coinbase books: collector/books.py. Binance futures books (live API blocked from GitHub): history
from Binance's public archive, collector/bookdepth_archive.py.
Standard library only: this step runs before the workflow installs pandas.

Output: data/orderbook/hyperliquid/{COIN}_{YYYY-MM}.csv with columns
  t (hour, UTC seconds), coin, step (price step in $), side (bid = buy orders below, ask = sell orders above),
  px (price level), sz (median size in coins), usd (sz x px), n (number of orders at that level, median)
    python collector/orderbook.py
"""
import csv, os, statistics, sys, time
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hyperliquid import post  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "orderbook", "hyperliquid")
COLS = ["t", "coin", "step", "side", "px", "sz", "usd", "n"]
SNAPS, GAP = 3, 20


def levels(book):
    """l2Book response -> {(side, px): (sz, n)}; levels[0] = bids, levels[1] = asks"""
    out = {}
    for side, lv in zip(("bid", "ask"), book["levels"]):
        for x in lv:
            out[(side, float(x["px"]))] = (float(x["sz"]), int(x["n"]))
    return out


def step_of(px_list):
    p = sorted({p for _, p in px_list})
    d = [round(b - a, 8) for a, b in zip(p, p[1:]) if b > a]
    return min(d) if d else 0.0


def combine(seen, coin):
    """median size per price level over the snapshots of one coin and grouping"""
    keys = set().union(*seen); st = step_of(keys); rows = []
    for side, px in sorted(keys, key=lambda k: (k[0], k[1])):
        sz = statistics.median(x.get((side, px), (0.0, 0))[0] for x in seen)
        n = statistics.median(x.get((side, px), (0.0, 0))[1] for x in seen)
        if sz > 0: rows.append(dict(coin=coin, step=st, side=side, px=px, sz=round(sz, 4), usd=round(sz * px), n=n))
    return rows


def run(now=None, fetch=post, snaps=SNAPS, gap=GAP):
    now = now or int(time.time()); t = now // 3600 * 3600
    os.makedirs(OUT, exist_ok=True); total = 0
    pairs = [(c, g) for c in ("BTC", "ETH") for g in (3, 2)]
    seen = {p: [] for p in pairs}
    for k in range(snaps):                                   # one round = 4 requests, rounds 20 s apart
        for c, g in pairs:
            try: seen[(c, g)].append(levels(fetch({"type": "l2Book", "coin": c, "nSigFigs": g})))
            except Exception as e: print(f"{c} nSigFigs {g}: failed {e!r}"[:200])
        if k < snaps - 1: time.sleep(gap)
    for coin in ("BTC", "ETH"):
        rows = [r for g in (3, 2) if seen[(coin, g)] for r in combine(seen[(coin, g)], coin)]
        if not rows: continue
        f = os.path.join(OUT, f"{coin}_{datetime.fromtimestamp(t, timezone.utc):%Y-%m}.csv"); new = not os.path.exists(f)
        with open(f, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS)
            if new: w.writeheader()
            for r in rows: w.writerow(dict(t=t, **r))
        total += len(rows); fine = min(r["step"] for r in rows)
        b = sum(r["usd"] for r in rows if r["side"] == "bid" and r["step"] == fine)
        a = sum(r["usd"] for r in rows if r["side"] == "ask" and r["step"] == fine)
        print(f"{coin}: {len(rows)} levels; ${fine:g} steps: buy orders ${b / 1e6:.1f}M, sell orders ${a / 1e6:.1f}M")
    print(f"orderbook: {total} rows written for hour {datetime.fromtimestamp(t, timezone.utc):%Y-%m-%d %H:%M} UTC")


if __name__ == "__main__":
    run()
