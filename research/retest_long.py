"""A "quality move" long: buy the retest of a major low, small target, stop just under it (Wahyu, 17 Dec 2026: "saya mau
quality move ... tipis tipis gpp, kayak 42 ke 45 ini, yang penting quality"). Research only.

RULES WRITTEN BEFORE THE RESULTS (17 Dec 2026). 8 coins (support_zones.COINS), hourly, Sep 2020 to Nov 2026, periods
2020-23 and 2024-26.
  MAJOR LOW L: the lowest low of the last 20 days, made at least 5 days ago, after which price bounced at least 8% (a
  real bounce, like 40,797 -> 48,750).
  RETEST: price comes back to within 1.5% above L (first touch only, while L is still the 20-day low). Entry at
  L x 1.015 (a limit buy).
  STOP: L x 0.985 (1.5% under the low; about 3% risk). TARGET: entry + 5%. Exit after 7 days if neither.
  Costs 0.1% round trip. Result in R (1R = the stop distance).
  FILTER (money logic, principle 44): crowd (accounts long per short) at the retest hour LOWER than at the low hour.
  QUALITY = in BOTH periods: 20+ trades, target hit 60% or more, average result above 0. Shown with and without the filter.
    python research/retest_long.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp(); FEE = 0.001
rows = []
for sym in sz.COINS:
    h = (arena.load_live(sym) if sym in ("BTCUSDT", "ETHUSDT") else arena.load(sym)).reset_index(drop=True)
    H, L, C, t, A = h.high.values, h.low.values, h.close.values, h.t.values, h.acc_lsr.values; n = len(C)
    used = set(); k = 480
    while k < n - 170:
        if t[k] < START: k += 1; continue
        w0 = k - 480; kl = w0 + int(np.argmin(L[w0:k])); lo = L[kl]
        if k - kl >= 120 and kl not in used and H[kl:k].max() >= lo * 1.08 and L[k] <= lo * 1.015 and L[k] > lo * 0.985 \
                and L[kl + 1:k].min() > lo * 1.015:
            used.add(kl); e, st = lo * 1.015, lo * 0.985; tp = e * 1.05; R = None; hit = False
            for q in range(k, min(k + 168, n)):
                if L[q] <= st: R = -1 - FEE * e / (e - st); break
                if q > k and H[q] >= tp: R = (tp - e) / (e - st) - FEE * e / (e - st); hit = True; break
            if R is None: R = (C[min(k + 168, n - 1)] - e) / (e - st) - FEE * e / (e - st)
            rows.append(dict(coin=sym[:3], per="2024-26" if t[k] >= CUT else "2020-23", t=t[k], low=lo, entry=e, hit=hit, R=R,
                             thin=bool(A[k] < A[kl]) if A[k] == A[k] and A[kl] == A[kl] else False))
            k += 24; continue
        k += 1
X = pd.DataFrame(rows)
for lab, m in (("all retests", X.R == X.R), ("crowd thinner at the retest", X.thin)):
    ok = True
    for per in ("2020-23", "2024-26"):
        g = X[m & (X.per == per)]
        print(f"{lab:<30}{per}: {len(g):>3} trades, target hit {100 * g.hit.mean():.0f}%, avg {g.R.mean():+.2f}R, total {g.R.sum():+.1f}R")
        if not (len(g) >= 20 and g.hit.mean() >= 0.60 and g.R.mean() > 0): ok = False
    print("   ->", "QUALITY (passes)" if ok else "not passed")
for c in ("BTC", "ETH"):
    g = X[X.coin == c]; print(f"{c}: {len(g)} retests, hit {100 * g.hit.mean():.0f}%, avg {g.R.mean():+.2f}R; with filter {len(g[g.thin])}, hit {100 * g[g.thin].hit.mean():.0f}%, avg {g[g.thin].R.mean():+.2f}R")
print(X[X.coin.isin(["BTC", "ETH"])].assign(when=pd.to_datetime(X.t + 7 * 3600, unit="s").dt.strftime("%Y-%m-%d")).tail(8)[["coin", "when", "low", "entry", "hit", "thin"]].round(2).to_string(index=False))
