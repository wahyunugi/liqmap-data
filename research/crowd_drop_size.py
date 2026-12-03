"""Does the SIZE of the crowd drop after a support low matter? (Wahyu, 3 Dec 2026, follow-up to Principle 44). Research only.

Question: on 15 Nov 2026 the crowd eased only 3.12 -> 3.00 (-3.8%) and the low broke; on 21 Nov it fell 3.00 -> 2.58 (-14%)
and held. Is a small drop "insignificant"?
RULES WRITTEN BEFORE THE RESULTS (3 Dec 2026): same supports as research/money_logic.py part A (8 coins, Sep 2020 to Nov
2026). Change = crowd at the first real bounce / crowd at the low - 1. Groups: rose (>= 0), fell less than 5%, fell 5 to
10%, fell 10% or more. Hold rate (hold / (hold + break)) per group and period. Second cut: crowd still 2.5 or more at the
bounce vs under 2.5, among supports where it fell. Quality bar as always (65% both periods, at least 10 cases each).
    python research/crowd_drop_size.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp()
rows = []
for sym in sz.COINS:
    h = arena.load(sym).reset_index(drop=True); ix = {int(t): i for i, t in enumerate(h.t.values)}
    ev = sz.events(sym); ev = ev[(ev.t >= START) & (ev.out != "none")].dropna(subset=["kf"])
    for _, r in ev.iterrows():
        i = ix[int(r.t)]; kf = i + int(r.kf); kl = i + int(np.argmin(h.low.values[i:kf + 1]))
        a0, a1 = h.acc_lsr.values[kl], h.acc_lsr.values[kf]
        if a0 == a0 and a1 == a1:
            rows.append(dict(coin=sym[:3], per="2024-26" if r.t >= CUT else "2020-23", ch=a1 / a0 - 1, a1=a1, hold=r.out == "hold"))
D = pd.DataFrame(rows)
D["grp"] = pd.cut(D.ch, [-9, -0.10, -0.05, -1e-12, 9], labels=["fell 10%+", "fell 5-10%", "fell <5%", "rose/flat"])
for lab, g0 in (("8 coins", D), ("BTC+ETH", D[D.coin.isin(["BTC", "ETH"])])):
    print(f"\n{lab}")
    for gname in ["fell 10%+", "fell 5-10%", "fell <5%", "rose/flat"]:
        print(f"  {gname:<11}" + " | ".join(f"{p}: held {100 * g.hold.mean():.0f}% (n={len(g)})" if len(g) else f"{p}: -"
              for p in ("2020-23", "2024-26") for g in [g0[(g0.grp == gname) & (g0.per == p)]]))
    f = g0[g0.ch < 0]
    for nm, m in (("fell, crowd still >=2.5", f.a1 >= 2.5), ("fell, crowd now <2.5", f.a1 < 2.5)):
        print(f"  {nm:<24}" + " | ".join(f"{p}: held {100 * g.hold.mean():.0f}% (n={len(g)})" if len(g) else f"{p}: -"
              for p in ("2020-23", "2024-26") for g in [f[m & (f.per == p)]]))
