"""What happened after past short squezes? (Wahyu, 11 Dec 2026: "if that happened, what happens? use data that we have").
Research only; descriptive.

RULES WRITTEN BEFORE THE RESULTS (11 Dec 2026):
  SQUEEZE: an hour where BTC (or ETH) is up 5% or more over the last 24 hours while Binance open interest (in coins) is
  down 3% or more over the same 24 hours (price up while positions close = shorts being closed or forced out).
  First such hour counts; the next event needs 3 days gap. BTC from Sep 2020, ETH from Dec 2021 (crowd data start).
  After each event: price change 1, 3 and 7 days later; highest price within 7 days (further rise); and whether price
  fell back below its level at the START of the squeeze (24 h before the event) within 7 days ("gave it all back").
  Split by what the crowd (accounts long per short) did during the squeeze: fell (accounts left or shorted into the
  rise) or rose (accounts chased the rise). Baseline: every hour, price change 7 days later.
    python research/squeeze_after.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
START = {"BTCUSDT": pd.Timestamp("2020-09-02").timestamp(), "ETHUSDT": pd.Timestamp("2021-12-02").timestamp()}
rows, base = [], []
for sym in ("BTCUSDT", "ETHUSDT"):
    h = arena.load_live(sym).reset_index(drop=True)
    C, H, L, OI, A, t = h.close.values, h.high.values, h.low.values, h.oi.values, h.acc_lsr.values, h.t.values; n = len(C)
    last = -10**9
    for k in range(24, n - 168):
        if t[k] < START[sym]: continue
        base.append(dict(coin=sym[:3], r7=C[k + 168] / C[k] - 1))
        if k - last < 72: continue
        if C[k] / C[k - 24] - 1 >= 0.05 and OI[k] / OI[k - 24] - 1 <= -0.03:
            last = k
            rows.append(dict(coin=sym[:3], when=pd.to_datetime(t[k] + 7 * 3600, unit="s"), px=C[k], sq=C[k] / C[k - 24] - 1,
                             crowd=A[k] - A[k - 24], r1=C[k + 24] / C[k] - 1, r3=C[k + 72] / C[k] - 1, r7=C[k + 168] / C[k] - 1,
                             up7=H[k + 1:k + 169].max() / C[k] - 1, back=bool((L[k + 1:k + 169] <= C[k - 24]).any())))
X = pd.DataFrame(rows); B = pd.DataFrame(base)


def summ(g, lab):
    if not len(g): print(f"{lab}: none"); return
    print(f"{lab}: {len(g)} squeezes | 1d median {100 * g.r1.median():+.1f}% | 3d {100 * g.r3.median():+.1f}% | 7d {100 * g.r7.median():+.1f}%, "
          f"higher after 7d {100 * (g.r7 > 0).mean():.0f}% | further rise within 7d median {100 * g.up7.median():+.1f}% | "
          f"gave it all back within 7d {100 * g.back.mean():.0f}%")


summ(X, "ALL")
summ(X[X.crowd < 0], "crowd FELL during the squeeze")
summ(X[X.crowd >= 0], "crowd ROSE during the squeeze")
for c in ("BTC", "ETH"): summ(X[X.coin == c], c)
print(f"(baseline highest price within 7 days of any hour: BTC +4.4%, ETH +5.3% median, checked 11 Dec 2026)")
print(f"baseline, every hour: higher after 7d {100 * (B.r7 > 0).mean():.0f}%, median {100 * B.r7.median():+.1f}%")
pd.set_option("display.width", 200)
print(X.assign(sq=(100 * X.sq).round(1), crowd=X.crowd.round(2), r7=(100 * X.r7).round(1), up7=(100 * X.up7).round(1))
      [["coin", "when", "px", "sq", "crowd", "r7", "up7", "back"]].tail(12).to_string(index=False))
