"""Has this happened before: a crash, a fast bounce, then a quiet range? What came next? (Wahyu, 14 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS (14 Dec 2026), daily closes / highs / lows (UTC days), 8 coins, 2020 to Nov 2026:
  CRASH LOW: a daily low that is the lowest of the 30 days before it, at least 30% below the highest high of the 60 days
  before it. One per crash: the next needs 30 days gap.
  NOW-LIKE DAY: the first day 7 to 14 days after the low where (1) the close is 10% to 25% above the low, (2) the highest
  high was at least 15% above the low at some point after it (a fast bounce happened), (3) the last 5 days' high/low range
  is 8% or less (quiet), (4) 24 h volume is under the 30-day median (shrinking interest), (5) the low has not broken.
  Today BTC: low 40,797 on 5 Dec, 9 days ago, close +16% above it, bounce high +25%, 5-day range about 7%, volume 0.7x.
  OUTCOME in the 30 days after the now-like day: BROKE (a new low under the crash low), RALLY (a high 30%+ above the crash
  low, without breaking first), or STAYED in between; also the close 30 days later vs the now-like day.
    python research/crash_range_analog.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
rows = []
for sym in sz.COINS:
    h = arena.load_live(sym) if sym in ("BTCUSDT", "ETHUSDT") else arena.load(sym)
    d = h.assign(day=pd.to_datetime(h.t, unit="s").dt.floor("D")).groupby("day").agg(o=("open", "first"), h=("high", "max"),
        l=("low", "min"), c=("close", "last"), v=("vol", "sum"))
    H, L, C, V, D = d.h.values, d.l.values, d.c.values, d.v.values, d.index
    vm = pd.Series(V).rolling(30).median().values; last = -999
    for i in range(60, len(d) - 45):
        if i - last < 30 or L[i] > L[i - 30:i].min() or L[i] > 0.70 * H[i - 60:i].max(): continue
        lo = L[i]
        for k in range(i + 7, i + 15):
            if L[i + 1:k + 1].min() < lo: break
            if (1.10 <= C[k] / lo <= 1.25 and H[i + 1:k + 1].max() >= 1.15 * lo and H[k - 4:k + 1].max() / L[k - 4:k + 1].min() - 1 <= 0.08
                    and V[k] < vm[k]):
                last = i; fut = slice(k + 1, k + 31); res = "STAYED"
                for q in range(k + 1, k + 31):
                    if L[q] < lo: res = "BROKE"; break
                    if H[q] >= 1.30 * lo: res = "RALLY"; break
                rows.append(dict(coin=sym[:3], low_day=f"{D[i]:%Y-%m-%d}", low=lo, fall=round(100 * (1 - lo / H[i - 60:i].max())), day=f"{D[k]:%Y-%m-%d}",
                                 above=round(100 * (C[k] / lo - 1)), outcome=res, r30=round(100 * (C[k + 30] / C[k] - 1), 1),
                                 low30=round(100 * (L[fut].min() / C[k] - 1), 1), high30=round(100 * (H[fut].max() / C[k] - 1), 1)))
                break
X = pd.DataFrame(rows); pd.set_option("display.width", 220)
print(X.to_string(index=False))
print(f"\n{len(X)} cases: " + ", ".join(f"{k} {v} ({100 * v / len(X):.0f}%)" for k, v in X.outcome.value_counts().items())
      + f" | close 30 days later: median {X.r30.median():+.1f}%, higher in {100 * (X.r30 > 0).mean():.0f}%")
for c in ("BTC", "ETH"):
    g = X[X.coin == c]
    if len(g): print(f"{c}: " + ", ".join(f"{r.day} {r.outcome} ({r.r30:+.1f}%)" for r in g.itertuples()))
