"""Is re-armed support tracking better for TRADING, not only for catching lows? (Wahyu, 7 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS (7 Dec 2026). 8 coins, Sep 2020 to Nov 2026, periods 2020-23 and 2024-26.
Old = research/support_zones.py events (one start per fall). New = research/support_rearm.py (restart after a break).
The trade an alert would send: support formed AND crowd at formation lower than at the low hour (principle 44); zone
long = limit buy a quarter of the way up the bounce, stop 1% under the low, target the bounce top
(support_zones.trade, filled within 10 days, costs included).
New is better if, in BOTH periods, it gives at least as many trades AND an average result at least as good (within
0.1R) as old. Also shown: all formed supports without the crowd condition.
    python research/rearm_trade_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz, support_rearm as sr  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp()
rows = []
for sym in sz.COINS:
    h = arena.load(sym).reset_index(drop=True); H, L, C, t, A = h.high.values, h.low.values, h.close.values, h.t.values, h.acc_lsr.values
    ix = {int(x): i for i, x in enumerate(t)}
    ev = sz.events(sym).dropna(subset=["kf"])                     # old
    for _, r in ev[ev.t >= START].iterrows():
        i = ix[int(r.t)]; kf = i + int(r.kf); kl = i + int(np.argmin(L[i:kf + 1]))
        R = sz.trade(H, L, C, kf, r.L + 0.25 * (r.P - r.L), r.L * 0.99, r.P, +1)
        rows.append(dict(v="old", per="2024-26" if r.t >= CUT else "2020-23", thin=A[kf] < A[kl], R=R))
    S, _ = sr.supports(sym)                                       # new
    for _, r in S[S.t_low >= START].iterrows():
        kf = ix[int(r.t_form)]
        R = sz.trade(H, L, C, kf, r.L + 0.25 * (r.P - r.L), r.L * 0.99, r.P, +1)
        rows.append(dict(v="new", per="2024-26" if r.t_low >= CUT else "2020-23", thin=r.a_form < r.a_low, R=R))
D = pd.DataFrame(rows); D = D[D.R.notna()]
for lab, m in (("alert condition (crowd thinned)", D.thin), ("all formed supports", D.thin | ~D.thin)):
    print(lab)
    for per in ("2020-23", "2024-26"):
        print("  " + per + ": " + " | ".join(f"{v}: {len(g)} trades, won {100 * (g.R > 0).mean():.0f}%, avg {g.R.mean():+.2f}R, total {g.R.sum():+.1f}R"
                                            for v in ("old", "new") for g in [D[m & (D.v == v) & (D.per == per)]]))
