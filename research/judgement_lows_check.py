"""Would our decision rules have caught the past cycle lows, or are they too narrow? (Wahyu, 9 Dec 2026). Research only.

Wahyu: "the best way to test your judgement is to test all the previous cycle lows. check if your judgement is right or
it's too narrow in a sense that no low was caught".
RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026):
  MAJOR LOW: as research/cycle_lows_check.py (lowest daily low from 60 days before to 60 days after, then +30% within 90
  days). BTC and ETH, Oct 2020 to Nov 2026.
  OUR JUDGEMENT = the tested orders the Decision box may give (STANDARDS.md S1), replayed day by day:
    a System v1 (10 signals, score 3+, choppy filter, morning check; arena.simulate as the paper account); on a morning
      where a coin gets both a long and a short entry, the Decision box says WAIT, so neither is counted.
    b Support long as the alert runs now (collector/entry_alert.py plan_support): support formed (support_zones.events),
      0 flags (crowd under 2.5 at formation, open interest not up and crowd not up since the event), crowd at formation
      lower than at the low hour (P44), and NO System v1 short held or opened that morning; zone long = buy a quarter of
      the way up the bounce, stop 1% under the low, target the bounce top, filled within 10 days.
  CAUGHT = a tested long filled from the day of the low to 30 days after, at a price at most 15% above the low.
  TOO NARROW = fewer than half of the major lows caught (per coin).
  Also shown, so that a looser rule shows its price: (b2) the support long without the "no short held" block, (b3) the
  same on the re-armed tracker (research/support_rearm.py, crowd thinned only); the shorts entered from the low to 30
  days after (count, total R); and every long each version gave over the whole period (count, won %, average R), so
  catching more lows is weighed against the false alarms it brings.
    python research/judgement_lows_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch, support_zones as sz, support_rearm as sr  # noqa: E402
T0 = pd.Timestamp("2020-10-01").timestamp(); DAY = 86400

PS = [arena.prepare(s, live=True) for s in arena.COINS]
tend = int(PS[0]["t"][-1]) + 3600
paper = arena.simulate(PS, arena.METHODS, T0, tend, daily=True, min_rank=3, filt=ch.f2)
TR = pd.DataFrame(paper["trades"]); TR["day"] = (TR.t_entry + 7 * 3600) // DAY
both = TR.groupby(["coin", "day"]).d.nunique(); conflict = set(both[both > 1].index)
TR["conflict"] = [(c, dy) in conflict for c, dy in zip(TR.coin, TR.day)]
V1 = TR[~TR.conflict]


def short_held(coin, t):
    s = TR[(TR.coin == coin) & (TR.d < 0)]
    return bool(((s.t_entry <= t) & (s.t_out > t)).any()) or bool(((s.day == (t + 7 * 3600) // DAY)).any())


longs = []                       # every tested long: version, coin, fill time, entry, R
for _, r in V1[V1.d > 0].iterrows():
    longs.append(dict(v="a System v1", coin=r.coin, t=r.t_entry, e=r.entry, R=r.R, why=r.m))
for sym in ("BTCUSDT", "ETHUSDT"):
    coin = sym[:3]; h = arena.load_live(sym).reset_index(drop=True)
    H, L, C, t, A = h.high.values, h.low.values, h.close.values, h.t.values, h.acc_lsr.values; ix = {int(x): i for i, x in enumerate(t)}

    def zone(kf, lo, top, vers, why):
        e = lo + 0.25 * (top - lo)
        for q in range(kf + 1, min(kf + 241, len(C))):
            if L[q] <= e:
                R = sz.trade(H, L, C, kf, e, lo * 0.99, top, +1)
                if R is not None: longs.append(dict(v=vers, coin=coin, t=int(t[q]), e=e, R=R, why=why))
                return
    ev = sz.events(sym).dropna(subset=["kf"])
    for _, r in ev[ev.t >= T0].iterrows():
        i = ix.get(int(r.t))
        if i is None: continue
        kf = i + int(r.kf); kl = i + int(np.argmin(L[i:kf + 1]))
        flags = int(r.acc_f >= 2.5) + int(r.oi_f > r.oi_e) + int(r.acc_f > r.acc_e)
        if not (A[kf] < A[kl]): continue
        if flags == 0 and not short_held(coin, int(t[kf])): zone(kf, r.L, r.P, "b Support long (as live)", "support")
        if flags == 0: zone(kf, r.L, r.P, "b2 Support long, no short block", "support")
    S, _ = sr.supports(sym, live=True)
    for _, r in S[(S.t_low >= T0) & (S.a_form < S.a_low)].iterrows():
        zone(ix[int(r.t_form)], r.L, r.P, "b3 Re-armed support long", f"support gen {r.gen}")
LG = pd.DataFrame(longs)

rows = []
for sym in ("BTCUSDT", "ETHUSDT"):
    coin = sym[:3]; h = arena.load_live(sym).reset_index(drop=True); h = h[h.t >= T0 - 60 * DAY].reset_index(drop=True)
    for day, lo in sr.major_lows(h):
        up = np.nan
        if day.timestamp() < T0: continue
        t0 = day.timestamp() - 7 * 3600; t1 = t0 + 31 * DAY
        r = dict(coin=coin, low_day=f"{day:%Y-%m-%d}", low=lo, rise=up)
        for v in ("a System v1", "b Support long (as live)", "b2 Support long, no short block", "b3 Re-armed support long"):
            g = LG[(LG.v == v) & (LG.coin == coin) & (LG.t >= t0) & (LG.t < t1) & (LG.e <= lo * 1.15)].sort_values("t")
            r[v] = "-" if g.empty else f"{pd.to_datetime(g.t.iloc[0] + 7 * 3600, unit='s'):%m-%d} +{100 * (g.e.iloc[0] / lo - 1):.0f}% {g.R.iloc[0]:+.1f}R"
        sh = V1[(V1.coin == coin) & (V1.d < 0) & (V1.t_entry >= t0) & (V1.t_entry < t1)]
        r["shorts after"] = f"{len(sh)} ({sh.R.sum():+.1f}R)"
        rows.append(r)
X = pd.DataFrame(rows)
pd.set_option("display.width", 250)
print(X.to_string(index=False))
for coin in ("BTC", "ETH"):
    g = X[X.coin == coin]; n = len(g)
    a = (g["a System v1"] != "-") | (g["b Support long (as live)"] != "-")
    print(f"\n{coin}: {n} major lows; caught by the judgement as it runs now (a or b): {a.sum()} -> {'TOO NARROW' if a.sum() < n / 2 else 'not too narrow'}")
    for v in ("a System v1", "b Support long (as live)", "b2 Support long, no short block", "b3 Re-armed support long"):
        print(f"   {v}: {(g[v] != '-').sum()} of {n}")
print("\nEvery tested long over the whole period (the price of each version):")
for v, g in LG.groupby("v"):
    print(f"   {v}: {len(g)} longs, won {100 * (g.R > 0).mean():.0f}%, average {g.R.mean():+.2f}R, total {g.R.sum():+.1f}R")
cf = TR[TR.conflict]
print(f"System v1 mornings with long and short together (WAIT): {len(conflict)}; the trades skipped: longs {(cf.d > 0).sum()} ({cf[cf.d > 0].R.sum():+.1f}R), shorts {(cf.d < 0).sum()} ({cf[cf.d < 0].R.sum():+.1f}R)")
