"""US markets hour by hour (Wahyu, 3 Dec 2026): run every hour by the collect workflow. Standard library only.

Why: the 20 Nov 2026 support break and the 3 Dec 2026 crash both came from the US stock market (AI stocks). Daily closes
(data/moneyflow) arrive too late to see a shock while it happens; these hourly candles show it during the US session
(21:30 to 04:00 WIB) and, for the futures, almost around the clock.

Symbols (Yahoo Finance chart API, the same free source as the money-flow tracker, no key):
  nq    NQ=F       Nasdaq 100 futures (CME, trades about 23 hours a day, Sunday evening to Friday evening New York time)
  es    ES=F       S&P 500 futures (CME, same hours)
  dxy   DX-Y.NYB   US dollar index (ICE)
  us10y ^TNX       US 10-year Treasury yield in percent (4.23 = 4.23%), only during US trading hours
First run per symbol: the last 729 days (Yahoo keeps hourly candles for about 2 years); later runs: the last 5 days.
Only finished candles are stored (start + 1 hour <= now). Candles are merged by start time, so old rows are kept.
Output: data/markets/us/{name}_1h.csv  t (candle start, UTC seconds), open, high, low, close, volume
    python collector/usmarkets.py
"""
import csv, json, os, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "markets", "us")
SYMS = {"nq": "NQ=F", "es": "ES=F", "dxy": "DX-Y.NYB", "us10y": "^TNX"}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
COLS = ["t", "open", "high", "low", "close", "volume"]


def get_json(url, timeout=40, tries=3):
    last = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:
            last = e; time.sleep(3 * (i + 1))
    raise last


def candles(j, now):
    res = j["chart"]["result"][0]; ts = res.get("timestamp") or []; q = res["indicators"]["quote"][0]; out = {}
    for i, t in enumerate(ts):
        c = q["close"][i]
        if c is None or int(t) + 3600 > now: continue
        out[int(t)] = {"t": int(t), "open": q["open"][i], "high": q["high"][i], "low": q["low"][i], "close": c,
                       "volume": q["volume"][i] or 0}
    return out


def one(name, sym, now, get=get_json):
    p = os.path.join(OUT, f"{name}_1h.csv"); rows = {}
    if os.path.exists(p):
        with open(p) as fh: rows = {int(x["t"]): x for x in csv.DictReader(fh)}
    start = now - (5 if rows else 729) * 86400
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}"
           f"?period1={start}&period2={now}&interval=60m&includePrePost=false")
    new = candles(get(url), now); added = len(set(new) - set(rows)); rows.update(new)
    os.makedirs(OUT, exist_ok=True)
    with open(p + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLS); w.writeheader()
        for t in sorted(rows): w.writerow(rows[t])
    os.replace(p + ".tmp", p)
    last = rows[max(rows)] if rows else None
    return len(rows), added, last


def run(now=None, get=get_json):
    now = now or int(time.time()); bad = 0
    for name, sym in SYMS.items():
        try:
            n, added, last = one(name, sym, now, get)
            print(f"{name} ({sym}): {n} hours stored, {added} new; last candle "
                  f"{time.strftime('%Y-%m-%d %H:%M', time.gmtime(int(last['t']))) if last else '-'} UTC close {last['close'] if last else '-'}")
        except Exception as e:
            bad += 1; print(f"{name} ({sym}) FAILED {e!r}"[:300], file=sys.stderr)
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() == len(SYMS) else 0)
