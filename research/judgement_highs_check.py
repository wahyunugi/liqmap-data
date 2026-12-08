"""Would our decision rules have caught the past cycle highs with a short? Mirror of judgement_lows_check.py (Wahyu, 9 Dec
2026: "test the other way around with shorts"). Research only.

RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026), the mirror of the lows test:
  MAJOR HIGH: a daily high that is the highest daily high from 60 days before to 60 days after, followed by a fall of 23%
  or more within 90 days (23% down is the mirror of 30% up: 1 / 1.3 = 0.77). BTC and ETH, Oct 2020 to Nov 2026.
  OUR JUDGEMENT = the tested orders the Decision box may give: System v1 (10 signals, score 3+, choppy filter, morning
  check, arena.simulate as the paper account); a morning with both a long and a short for a coin is WAIT, not counted.
  (There is no resistance-short alert, the mirror of the support long; the breakdown shorts are part of System v1.)
  CAUGHT = a tested short filled from the day of the high to 30 days after, at a price at most 13% below the high
  (the mirror of 15% above: 1 / 1.15 = 0.87).
  TOO NARROW = fewer than half of the major highs caught (per coin).
  Also shown: the longs entered from the high to 30 days after (count, total R), and every short over the whole period.
    python research/judgement_highs_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch  # noqa: E402
T0 = pd.Timestamp("2020-10-01").timestamp(); DAY = 86400


def major_highs(h):
    d = h.assign(day=pd.to_datetime(h.t, unit="s").dt.floor("D")).groupby("day").agg(low=("low", "min"), high=("high", "max"))
    return [(day, d.high.iloc[i], 1 - d.low.iloc[i + 1:i + 91].min() / d.high.iloc[i]) for i, day in enumerate(d.index)
            if 60 <= i < len(d) - 1 and d.high.iloc[i] >= d.high.iloc[max(0, i - 60):i + 61].max()
            and 1 - d.low.iloc[i + 1:i + 91].min() / d.high.iloc[i] >= 0.23]


PS = [arena.prepare(s, live=True) for s in arena.COINS]
paper = arena.simulate(PS, arena.METHODS, T0, int(PS[0]["t"][-1]) + 3600, daily=True, min_rank=3, filt=ch.f2)
TR = pd.DataFrame(paper["trades"]); TR["day"] = (TR.t_entry + 7 * 3600) // DAY
both = TR.groupby(["coin", "day"]).d.nunique(); conflict = set(both[both > 1].index)
TR["conflict"] = [(c, dy) in conflict for c, dy in zip(TR.coin, TR.day)]; V1 = TR[~TR.conflict]
rows = []
for sym in ("BTCUSDT", "ETHUSDT"):
    coin = sym[:3]; h = arena.load_live(sym).reset_index(drop=True); h = h[h.t >= T0 - 60 * DAY].reset_index(drop=True)
    for day, hi, fall in major_highs(h):
        if day.timestamp() < T0: continue
        t0 = day.timestamp() - 7 * 3600; t1 = t0 + 31 * DAY
        g = V1[(V1.coin == coin) & (V1.d < 0) & (V1.t_entry >= t0) & (V1.t_entry < t1) & (V1.entry >= hi * 0.87)].sort_values("t_entry")
        lg = V1[(V1.coin == coin) & (V1.d > 0) & (V1.t_entry >= t0) & (V1.t_entry < t1)]
        rows.append(dict(coin=coin, high_day=f"{day:%Y-%m-%d}", high=hi, fall=f"{100 * fall:.0f}%",
                         short="-" if g.empty else f"{pd.to_datetime(g.t_entry.iloc[0] + 7 * 3600, unit='s'):%m-%d} {g.m.iloc[0]}",
                         below=np.nan if g.empty else round(100 * (1 - g.entry.iloc[0] / hi), 1), R=np.nan if g.empty else round(g.R.iloc[0], 2),
                         longs_after=f"{len(lg)} ({lg.R.sum():+.1f}R)"))
X = pd.DataFrame(rows); pd.set_option("display.width", 250); print(X.to_string(index=False))
for coin in ("BTC", "ETH"):
    g = X[X.coin == coin]; n = len(g); c = (g.short != "-").sum()
    print(f"\n{coin}: {n} major highs, caught {c} -> {'TOO NARROW' if c < n / 2 else 'not too narrow'}; median {g.below.median():.0f}% below the high; "
          f"first shorts total {g.R.sum():+.1f}R")
for d, lab in ((-1, "shorts"), (1, "longs")):
    s = V1[V1.d == d]; print(f"Every System v1 {lab} (conflicts excluded): {len(s)}, won {100 * (s.R > 0).mean():.0f}%, average {s.R.mean():+.2f}R, total {s.R.sum():+.1f}R")
