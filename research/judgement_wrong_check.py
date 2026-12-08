"""How often were our decisions wrong? (Wahyu, 9 Dec 2026: "we only count the ones we caught and the ones we missed. how about
we count the amount we did wrong"). Research only.

RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026):
  Decisions = every tested entry the Decision box would have given, BTC and ETH, Oct 2020 to Nov 2026: System v1 (score 3+,
  choppy filter, morning check, arena.simulate as the paper account), mornings with a long and a short together = WAIT
  (not counted).
  WRONG = the trade lost money (result below 0 after costs). BADLY WRONG = it hit the full stop (about -1R).
  WRONG WAY at a turning point = a long entered from a major high to 30 days after it, or a short entered from a major low
  to 30 days after it (major highs and lows as research/judgement_highs_check.py and judgement_lows_check.py).
  Shown per coin and side, and by phase (after a high, after a low, other days): trades, wrong, badly wrong, total R;
  and by signal, so the worst offenders are visible.
    python research/judgement_wrong_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch, support_rearm as sr  # noqa: E402
T0 = pd.Timestamp("2020-10-01").timestamp(); DAY = 86400
NAMES = {"M1": "20-day breakout", "M2": "Breakdown short / M2", "M3": "M3", "M4": "M4", "M5": "M5", "M6": "M6", "M7": "Crowd ratio / M7", "M8": "M8", "M9": "M9", "M10": "M10"}


def major_highs(h):
    d = h.assign(day=pd.to_datetime(h.t, unit="s").dt.floor("D")).groupby("day").agg(low=("low", "min"), high=("high", "max"))
    return [(day, d.high.iloc[i]) for i, day in enumerate(d.index)
            if 60 <= i < len(d) - 1 and d.high.iloc[i] >= d.high.iloc[max(0, i - 60):i + 61].max()
            and 1 - d.low.iloc[i + 1:i + 91].min() / d.high.iloc[i] >= 0.23]


PS = [arena.prepare(s, live=True) for s in arena.COINS]
paper = arena.simulate(PS, arena.METHODS, T0, int(PS[0]["t"][-1]) + 3600, daily=True, min_rank=3, filt=ch.f2)
TR = pd.DataFrame(paper["trades"]); TR["day"] = (TR.t_entry + 7 * 3600) // DAY
both = TR.groupby(["coin", "day"]).d.nunique(); conflict = set(both[both > 1].index)
V = TR[[(c, dy) not in conflict for c, dy in zip(TR.coin, TR.day)]].copy()
V = V[V.why != "end"]                                   # trades still open at the end are not judged
V["phase"] = "other days"
for sym in ("BTCUSDT", "ETHUSDT"):
    coin = sym[:3]; h = arena.load_live(sym).reset_index(drop=True); h = h[h.t >= T0 - 60 * DAY].reset_index(drop=True)
    for lab, pts in (("after a high", major_highs(h)), ("after a low", sr.major_lows(h))):
        for day, _ in pts:
            t0 = day.timestamp() - 7 * 3600
            m = (V.coin == coin) & (V.t_entry >= t0) & (V.t_entry < t0 + 31 * DAY)
            V.loc[m, "phase"] = np.where(V.loc[m, "phase"] == "other days", lab, V.loc[m, "phase"] + " & " + lab)
V["wrong"] = V.R < 0; V["bad"] = V.why == "stop"; V["side"] = np.where(V.d > 0, "long", "short")


def line(g):
    return (f"{len(g):>4} trades | wrong {g.wrong.sum():>4} ({100 * g.wrong.mean():>3.0f}%) | badly wrong {g.bad.sum():>4} "
            f"({100 * g.bad.mean():>3.0f}%) | right {(~g.wrong).sum():>4} | total {g.R.sum():+7.1f}R | avg {g.R.mean():+.2f}R")


print("ALL DECISIONS"); print("  all          " + line(V))
for (c, s), g in V.groupby(["coin", "side"]): print(f"  {c} {s:<8} " + line(g))
print("\nBY PHASE (wrong way = long after a high, short after a low)")
for (s, p), g in V.groupby(["side", "phase"]): print(f"  {s:<6}{p:<28}" + line(g))
print("\nBY SIGNAL")
for (m, s), g in V.groupby(["m", "side"]): print(f"  {m:<4}{s:<6}" + line(g))
print("\nBY YEAR")
V["yr"] = pd.to_datetime(V.t_entry, unit="s").dt.year
for y, g in V.groupby("yr"): print(f"  {y}  " + line(g))
wl = V.sort_values("t_entry").wrong.values; mx = c = 0
for w in wl: c = c + 1 if w else 0; mx = max(mx, c)
print(f"\nLongest run of wrong trades in a row (both coins, by entry time): {mx}")
print(f"Mornings skipped as WAIT (long and short together): {len(conflict)}")
