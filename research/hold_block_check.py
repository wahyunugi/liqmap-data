"""Should a long be blocked because System v1 already HOLDS a short on the coin? (Wahyu, 15 Dec 2026). Research only.

Live alerts (collector/entry_alert.py) turn a morning long into WAIT when System v1 holds a short on the same coin, or
when a short signal or short order stands that morning. Only the narrower case was tested (a long and a short ENTRY on
the same morning: 33 longs, -9.5R). The replay used in that test still took longs while a short was held.
RULES WRITTEN BEFORE THE RESULTS (15 Dec 2026): System v1 replay (arena.simulate, score 3+, choppy filter), BTC and ETH,
Oct 2020 to Nov 2026, same-morning conflicts removed as before. Longs split into HELD-SHORT (a System v1 short on the same
coin was open at the long's entry) and CLEAN (none). Periods 2020-23 and 2024-26.
  The holding block is JUSTIFIED if HELD-SHORT longs average below 0 in both periods; it is HARMFUL (remove it for longs)
  if HELD-SHORT longs average above 0 in both periods; otherwise unclear (keep it).
    python research/hold_block_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch  # noqa: E402
PS = [arena.prepare(s, live=True) for s in arena.COINS]
T = pd.DataFrame(arena.simulate(PS, arena.METHODS, pd.Timestamp("2020-10-01").timestamp(), int(PS[0]["t"][-1]) + 3600,
                                daily=True, min_rank=3, filt=ch.f2)["trades"])
T["day"] = (T.t_entry + 7 * 3600) // 86400
b = T.groupby(["coin", "day"]).d.nunique(); cf = set(b[b > 1].index)
V = T[[(c, d) not in cf for c, d in zip(T.coin, T.day)]].copy(); V = V[V.why != "end"]
V["per"] = np.where(V.t_entry >= pd.Timestamp("2024-01-01").timestamp(), "2024-26", "2020-23")
S = T[T.d < 0]
L = V[(V.d > 0) & V.coin.isin(["BTC", "ETH"])].copy()
L["held"] = [bool(((S.coin == c) & (S.t_entry < t) & (S.t_out > t)).any()) for c, t in zip(L.coin, L.t_entry)]
ok = {"held": [], "clean": []}
for per in ("2020-23", "2024-26"):
    for lab, g in (("HELD-SHORT", L[(L.per == per) & L.held]), ("CLEAN", L[(L.per == per) & ~L.held])):
        print(f"{per} {lab:<11} {len(g):>4} longs, won {100 * (g.R > 0).mean():>3.0f}%, avg {g.R.mean():+.2f}R, total {g.R.sum():+6.1f}R")
    ok["held"].append(L[(L.per == per) & L.held].R.mean())
h = ok["held"]
print("VERDICT:", "HARMFUL (remove for longs)" if all(x > 0 for x in h) else "JUSTIFIED" if all(x < 0 for x in h) else "UNCLEAR (keep)")
