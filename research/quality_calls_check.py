"""What if we only take the highest quality calls? (Wahyu, 9 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026). Only facts known at the moment of entry may define quality (the "after a
top" phase of research/judgement_wrong_check.py is known only later, so it is not allowed here).
  Trades: every tested entry, BTC and ETH, Oct 2020 to Nov 2026 (System v1, conflicts as WAIT, as judgement_wrong_check).
  Periods: 2020-23 and 2024-26.
  Tiers:
    ALL      every trade (today's rules).
    S45      score 4 or 5 only.
    S5       score 5 only.
    SIG      only signal-and-side pairs that earned at least +0.30R per trade over 15+ trades in 2020-23. Chosen on
             2020-23 alone, so 2024-26 is an unseen check.
    SIG+S45  both.
  For each tier and period: trades, wrong (lost money) %, badly wrong (full stop) %, average R, total R, longest run of
  wrong trades, deepest fall of the running total (in R).
  A tier is HIGHER QUALITY if its average R per trade is above ALL's in both periods (for SIG and SIG+S45 the 2024-26
  period is the one that counts) and its wrong % is not higher. Fewer trades is the price; total R shows it.
    python research/quality_calls_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch  # noqa: E402
T0 = pd.Timestamp("2020-10-01").timestamp(); CUT = pd.Timestamp("2024-01-01").timestamp(); DAY = 86400
NAMES = {"M1": "Momentum 28d", "M2": "20-day breakout", "M3": "50-day average", "M4": "Overreaction", "M5": "RSI extremes",
         "M6": "Funding extremes", "M7": "Crowd ratio", "M8": "Capitulation day", "M9": "Bounce pullback", "M10": "Breakdown short"}

PS = [arena.prepare(s, live=True) for s in arena.COINS]
paper = arena.simulate(PS, arena.METHODS, T0, int(PS[0]["t"][-1]) + 3600, daily=True, min_rank=3, filt=ch.f2)
TR = pd.DataFrame(paper["trades"]); TR["day"] = (TR.t_entry + 7 * 3600) // DAY
both = TR.groupby(["coin", "day"]).d.nunique(); conflict = set(both[both > 1].index)
V = TR[[(c, dy) not in conflict for c, dy in zip(TR.coin, TR.day)]].copy(); V = V[V.why != "end"]
V["per"] = np.where(V.t_entry >= CUT, "2024-26", "2020-23"); V["side"] = np.where(V.d > 0, "long", "short")
V["key"] = V.m + " " + V.side
e = V[V.per == "2020-23"].groupby("key").R.agg(["size", "mean"])
good = set(e[(e["size"] >= 15) & (e["mean"] >= 0.30)].index)
print("SIG keeps (chosen on 2020-23): " + ", ".join(f"{NAMES[k.split()[0]]} {k.split()[1]} ({e.loc[k, 'size']}, {e.loc[k, 'mean']:+.2f}R)" for k in sorted(good)))
TIERS = {"ALL": V.R == V.R, "S45": V["rank"] >= 4, "S5": V["rank"] >= 5, "SIG": V.key.isin(good), "SIG+S45": V.key.isin(good) & (V["rank"] >= 4)}


def stats(g):
    g = g.sort_values("t_out"); w = (g.R < 0).values; mx = c = 0
    for x in w: c = c + 1 if x else 0; mx = max(mx, c)
    cum = g.R.cumsum().values; dd = (cum - np.maximum.accumulate(np.r_[0, cum])[1:]).min() if len(g) else 0
    return dict(n=len(g), wrong=100 * w.mean() if len(g) else np.nan, bad=100 * (g.why == "stop").mean() if len(g) else np.nan,
                avg=g.R.mean(), total=g.R.sum(), run=mx, dd=min(dd, 0))


rows = []
for name, m in TIERS.items():
    for per in ("2020-23", "2024-26"):
        rows.append(dict(tier=name, per=per, **stats(V[m & (V.per == per)])))
X = pd.DataFrame(rows).round(2); print(X.to_string(index=False))
a = X[X.tier == "ALL"].set_index("per")
for name in TIERS:
    if name == "ALL": continue
    t = X[X.tier == name].set_index("per"); pers = ("2024-26",) if name.startswith("SIG") else ("2020-23", "2024-26")
    ok = all(t.loc[p, "avg"] > a.loc[p, "avg"] and t.loc[p, "wrong"] <= a.loc[p, "wrong"] for p in pers)
    print(f"{name}: {'HIGHER QUALITY' if ok else 'not higher quality'} (judged on {', '.join(pers)})")
print("\n2024-26 per signal and side (for reference):")
for k, g in V[V.per == "2024-26"].groupby("key"):
    print(f"  {NAMES[k.split()[0]]:<18}{k.split()[1]:<6} {len(g):>4} trades, wrong {100 * (g.R < 0).mean():.0f}%, {g.R.mean():+.2f}R")
