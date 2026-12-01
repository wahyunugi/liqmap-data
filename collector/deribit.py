"""Deribit options data for BTC and ETH (1 Dec 2026), hourly from the collect workflow. Standard library only.

1. DVOL = Deribit volatility index: the expected yearly volatility (%) priced in BTC or ETH options over the next 30 days,
   the crypto version of the stock market's VIX. One point per hour (open, high, low, close). The first run downloads
   the whole history (DVOL starts March 2021); later runs add the new hours. Public endpoint, no key:
   public/get_volatility_index_data. Expected move over h hours = DVOL / 100 x sqrt(h / 8760).
2. Options open interest per expiry date, calls and puts (in coins), one snapshot per run: public/get_book_summary_by_currency.
   Shows how big each coming expiry is.
Output:
  data/options/deribit/dvol_{COIN}.csv               t (hour start, UTC seconds), open, high, low, close
  data/options/deribit/expiry_{COIN}_{YYYY-MM}.csv   t (hour), expiry (YYYY-MM-DD), calls_oi, puts_oi, instruments
    python collector/deribit.py
"""
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "options", "deribit")
API = "https://www.deribit.com/api/v2/public/"
UA = "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)"
COINS = ("BTC", "ETH")
START = int(datetime(2021, 3, 1, tzinfo=timezone.utc).timestamp())
MON = {m: i + 1 for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"])}


def get(method, **params):
    url = API + method + "?" + "&".join(f"{k}={v}" for k, v in params.items())
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    if "result" not in j:
        raise ValueError(f"{method}: {str(j)[:200]}")
    return j["result"]


def dvol(coin, now, get=get):
    p = os.path.join(OUT, f"dvol_{coin}.csv"); rows = {}
    if os.path.exists(p):
        with open(p) as fh:
            rows = {int(x["t"]): x for x in csv.DictReader(fh)}
    start = (max(rows) - 3 * 3600) if rows else START
    end = now // 3600 * 3600                                  # only complete hours
    pages = 0
    while end > start and pages < 200:
        res = get("get_volatility_index_data", currency=coin, start_timestamp=start * 1000, end_timestamp=end * 1000, resolution=3600)
        data = res.get("data") or []
        for ts, o, h, l, c in data:
            t = int(ts) // 1000
            if t + 3600 <= now:
                rows[t] = {"t": t, "open": o, "high": h, "low": l, "close": c}
        pages += 1
        cont = res.get("continuation")
        if not data or not cont or int(cont) // 1000 >= end:
            break
        end = int(cont) // 1000
    os.makedirs(OUT, exist_ok=True)
    with open(p + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["t", "open", "high", "low", "close"]); w.writeheader()
        for t in sorted(rows): w.writerow(rows[t])
    os.replace(p + ".tmp", p)
    return len(rows), pages, (rows[max(rows)]["close"] if rows else None)


def expiry_of(name):
    """BTC-25DEC26-60000-C -> ('2026-12-25', 'C')"""
    parts = name.split("-")
    d = parts[1]; day, mon, yr = int(d[:-5]), MON[d[-5:-2]], 2000 + int(d[-2:])
    return f"{yr:04d}-{mon:02d}-{day:02d}", parts[-1]


def expiries(coin, now, get=get):
    res = get("get_book_summary_by_currency", currency=coin, kind="option")
    agg = {}
    for x in res:
        e, cp = expiry_of(x["instrument_name"])
        a = agg.setdefault(e, {"calls_oi": 0.0, "puts_oi": 0.0, "instruments": 0})
        a["calls_oi" if cp == "C" else "puts_oi"] += float(x.get("open_interest") or 0); a["instruments"] += 1
    t = now // 3600 * 3600
    p = os.path.join(OUT, f"expiry_{coin}_{datetime.fromtimestamp(t, timezone.utc):%Y-%m}.csv"); new = not os.path.exists(p)
    os.makedirs(OUT, exist_ok=True)
    with open(p, "a", newline="") as fh:
        w = csv.writer(fh)
        if new: w.writerow(["t", "expiry", "calls_oi", "puts_oi", "instruments"])
        for e in sorted(agg):
            w.writerow([t, e, round(agg[e]["calls_oi"], 2), round(agg[e]["puts_oi"], 2), agg[e]["instruments"]])
    return agg


def run(now=None, get=get):
    now = now or int(time.time()); bad = 0
    for coin in COINS:
        try:
            n, pages, last = dvol(coin, now, get); print(f"DVOL {coin}: {n} hours stored ({pages} requests), latest close {last}")
        except Exception as e:
            bad += 1; print(f"DVOL {coin} FAILED {e!r}"[:300], file=sys.stderr)
        try:
            agg = expiries(coin, now, get); big = sorted(agg.items(), key=lambda kv: -(kv[1]["calls_oi"] + kv[1]["puts_oi"]))[:3]
            print(f"options {coin}: {len(agg)} expiries; biggest " + ", ".join(f"{e} {v['calls_oi'] + v['puts_oi']:,.0f}" for e, v in big))
        except Exception as e:
            bad += 1; print(f"options {coin} FAILED {e!r}"[:300], file=sys.stderr)
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
