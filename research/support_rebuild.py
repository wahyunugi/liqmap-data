"""After a support has formed, what makes the break the logical next step? (Wahyu, 3 Dec 2026). Research only.

Case that started it: BTC 15 Nov 2026. After the low the crowd stayed near 3, on 18 Nov open interest rose 4% with the
crowd jumping to 3.31 (new longs bought inside the range, making a fresh pile of long liquidation levels under it), and on
19 to 20 Nov the Nasdaq 100 fell 2.2% and 5.6%; the low broke on 20 Nov at 04:00 WIB and all those longs were liquidated.
RULES WRITTEN BEFORE THE RESULTS (3 Dec 2026). Supports and outcomes as research/support_zones.py (8 coins, Sep 2020 to
Nov 2026). Watched every hour from formation until the outcome (hold or break), so these are live warnings, not things
known at formation:
  W1 REBUILD: crowd back at or above its level at the low AND open interest more than 2% above its level at formation
     (fresh longs piling into the range = new fuel below)                               expected: break
  W1b CROWD ONLY (added after seeing that W1 did not fire on 15 Nov 2026 because open interest stayed flat while the crowd
     rose to 3.58: so this one is NOT pre-registered, it is shaped by that case): crowd back at or above its level at the low
                                                                                         expected: break
  W2 OUTSIDE SHOCK: the Nasdaq 100 closes a US day down 2% or more (data from Dec 2021)  expected: break
Result: of supports where the warning fired while the support was still unresolved, % that then broke; against supports
where it never fired before the outcome. Quality bar as always (65% both periods, 10 or more cases each).
Bias to keep in mind: supports that resolve fast have less time for a warning to fire.
    python research/support_rebuild.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp()
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ndx = pd.read_csv(os.path.join(ROOT, "data/moneyflow/prices/_NDX.csv")); ndx["r"] = ndx.close.pct_change()
# a US close is known at 21:00 UTC (16:00 New York, ignoring daylight time: at most one hour off)
shock_t = (pd.to_datetime(ndx.date[ndx.r <= -0.02]) - pd.Timestamp("1970-01-01")).dt.total_seconds().astype("int64").values + 21 * 3600
NDX0 = pd.Timestamp(ndx.date.iloc[1]).timestamp()
rows = []
for sym in sz.COINS:
    h = arena.load(sym).reset_index(drop=True); ix = {int(t): i for i, t in enumerate(h.t.values)}
    C, A, OI, T = h.close.values, h.acc_lsr.values, h.oi.values, h.t.values
    ev = sz.events(sym); ev = ev[(ev.t >= START) & (ev.out != "none")].dropna(subset=["kf"])
    for _, r in ev.iterrows():
        i = ix[int(r.t)]; kf = i + int(r.kf); kl = i + int(np.argmin(h.low.values[i:kf + 1]))
        # outcome hour (same rule as support_zones)
        s = r.sw; ko = None
        for q in range(kf + 1, min(kf + 720, len(C))):
            if C[q] < r.L * 0.99 or h.high.values[q] > r.P * (1 + 0.5 * s): ko = q; break
        if ko is None: continue
        w1 = any(A[q] >= A[kl] and OI[q] > OI[kf] * 1.02 for q in range(kf + 1, ko))
        w1b = any(A[q] >= A[kl] for q in range(kf + 1, ko))
        w2 = bool(((shock_t > T[kf]) & (shock_t < T[ko])).any()) if T[kf] >= NDX0 else None
        rows.append(dict(coin=sym[:3], per="2024-26" if r.t >= CUT else "2020-23", brk=r.out == "break", W1=w1, W1b=w1b, W2=w2,
                         days=(ko - kf) / 24))
D = pd.DataFrame(rows)
for w in ("W1", "W1b", "W2"):
    for lab, g0 in (("8 coins", D), ("BTC+ETH", D[D.coin.isin(["BTC", "ETH"])])):
        g0 = g0.dropna(subset=[w])
        print(f"{w} {lab:<8}" + " | ".join(
            f"{p}: fired -> broke {100 * g[g[w] == True].brk.mean():.0f}% (n={(g[w] == True).sum()}), "
            f"not fired -> broke {100 * g[g[w] == False].brk.mean():.0f}% (n={(g[w] == False).sum()})"
            for p in ("2020-23", "2024-26") for g in [g0[g0.per == p]]))
