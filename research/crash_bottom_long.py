"""A long rule for crash bottoms (Wahyu, 10 Dec 2026: longs first, and System v1 blocks longs for weeks after a crash
bottom because two of its four score checks follow the trend). Research only.

Idea from principle 49: at real lows the crowd leaves within a day (95% of real lows, 71% of fake ones), then price
bounces fast.
RULES WRITTEN BEFORE THE RESULTS (10 Dec 2026):
  Lows: every support of research/support_rearm.py (re-armed tracker: big-fall start, running low, FORMED when price bounces
  one weekly swing from the running low), 8 coins, Sep 2020 to Nov 2026; periods 2020-23 and 2024-26.
  CROWD RULE: crowd (accounts long per short) 24 hours after the low hour at least 0.27 lower than at the low hour (the
  40,797 level of principle 49), known at formation (formation at least 24 hours after the low, else wait until 24 h).
  Trade: long at the close of the formation hour (or of the hour 24 h after the low, if later); stop 1% under the low;
  exit at the stop or after 30 days (close). Costs 0.1% round trip. Result in R (1R = entry to stop).
  Compared with ALL formed supports (same trade, no crowd rule), so the crowd rule must add something.
  PASS = in BOTH periods: 15+ trades, average result above 0, and above the no-crowd-rule average.
  Shown also for BTC and ETH alone, and the trade the rule gives now.
    python research/crash_bottom_long.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz, support_rearm as sr  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp(); FEE = 0.001

rows = []
for sym in sz.COINS:
    live = sym in ("BTCUSDT", "ETHUSDT")
    S, h = sr.supports(sym, live=live)
    H, L, C, t, A = h.high.values, h.low.values, h.close.values, h.t.values, h.acc_lsr.values; ix = {int(x): i for i, x in enumerate(t)}; n = len(C)
    for _, r in S[S.t_low >= START].iterrows():
        kl, kf = ix[int(r.t_low)], ix[int(r.t_form)]
        if kl + 24 >= n: continue
        c1 = A[kl + 24] - A[kl]; ke = max(kf, kl + 24); e = C[ke]; st = r.L * 0.99
        if e <= st: continue
        R, how = None, "open"
        for q in range(ke + 1, min(ke + 721, n)):
            if L[q] <= st: R, how = -1 - FEE * e / (e - st), "stop"; break
        if R is None:
            if ke + 720 < n: q = ke + 720; R, how = (C[q] - e) / (e - st) - FEE * e / (e - st), "30 days"
            else: q = n - 1; how = f"open, now {(C[q] - e) / (e - st):+.2f}R"
        rows.append(dict(coin=sym[:3], per="2024-26" if r.t_low >= CUT else "2020-23", t_low=r.t_low, low=r.L, entry=e, stop=st,
                         t_entry=t[ke], c1=c1, crowd=c1 <= -0.27, R=R, how=how, gen=r.gen))
X = pd.DataFrame(rows); D = X[X.R.notna()]


def line(g): return f"{len(g):>3} trades, won {100 * (g.R > 0).mean():>3.0f}%, avg {g.R.mean():+.2f}R, total {g.R.sum():+6.1f}R"


ok = True
for per in ("2020-23", "2024-26"):
    a, c = D[D.per == per], D[(D.per == per) & D.crowd]
    print(f"{per}: all formed supports {line(a)} | crowd rule {line(c)}")
    if not (len(c) >= 15 and c.R.mean() > 0 and c.R.mean() > a.R.mean()): ok = False
print("PASS" if ok else "NOT PASSED")
for coin in ("BTC", "ETH"):
    for per in ("2020-23", "2024-26"):
        g = D[(D.coin == coin) & (D.per == per) & D.crowd]; print(f"  {coin} {per} crowd rule: {line(g) if len(g) else '-'}")
print("\nLatest BTC and ETH lows (crowd rule):")
for _, r in X[X.coin.isin(["BTC", "ETH"])].sort_values("t_low").tail(6).iterrows():
    print(f"  {r.coin} low {r.low:,.2f} at {pd.to_datetime(r.t_low + 7 * 3600, unit='s'):%d %b %Y %H:%M} WIB, crowd change 24h {r.c1:+.2f} "
          f"-> {'RULE FIRES' if r.crowd else 'no'}; entry {r.entry:,.2f} at {pd.to_datetime(r.t_entry + 7 * 3600, unit='s'):%d %b %H:%M}, stop {r.stop:,.2f}; {r.how if r.R != r.R or r.R is None else f'{r.R:+.2f}R ({r.how})'}")
