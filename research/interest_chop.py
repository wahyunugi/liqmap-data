"""Hypothesis from Wahyu (29 Nov 2026), NOT a principle yet: while interest is still high, price tends to chase
liquidity both ways: choppy up and down moves rather than one clean move.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN.
  interest = open interest rank among the past 720 hours, as in research/interest_vs_volume.py
             low <= 0.2, high >= 0.8, else middle
  Observation once a day at 00:00 UTC (07:00 WIB). BM = big-move size (3 x normal 6-hour swing).
  Choppy outcomes over the next 48 hours (and 24 hours):
    two-sided = price touches BOTH +0.5 BM and -0.5 BM from the start price (liquidity taken on both sides)
    ER        = efficiency ratio = |net move| / sum of |hourly moves| (0 = pure back and forth, 1 = straight line)
  Compared inside the same volume band (24h volume vs 30-day median: <1.0, 1.0-1.5, >=1.5), because volume changes
  how far price travels. Supported only if HIGH interest has more two-sided days AND a lower ER than low and middle
  interest, in most volume bands, in both 2020-2023 and 2024-2026. 8 coins, Sep 2020 to Nov 2026.
    python research/interest_chop.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, interest_exhaustion as ie  # noqa: E402


def run(sym):
    h = arena.load(sym); h = h[h.oi.notna()].reset_index(drop=True)
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values
    r = pd.Series(C).pct_change(); s1 = r.rolling(720).std().values
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    rank = h.oi.rolling(720, min_periods=360).rank(pct=True).values
    rows = []
    for k in range(1200, len(C) - 49):
        if t[k] % 86400 or s1[k] != s1[k] or rank[k] != rank[k]: continue
        bm = 3 * s1[k] * np.sqrt(6); e = C[k]; row = dict(coin=sym[:3], t=t[k], rank=rank[k], volr=volr[k])
        for hz in (24, 48):
            w = slice(k + 1, k + 1 + hz)
            row[f"two{hz}"] = H[w].max() >= e * (1 + .5 * bm) and L[w].min() <= e * (1 - .5 * bm)
            path = np.abs(np.diff(C[k:k + hz + 1])).sum()
            row[f"er{hz}"] = abs(C[k + hz] - e) / path if path > 0 else np.nan
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    A = pd.concat([run(s) for s in ie.COINS]).reset_index(drop=True)
    A["period"] = np.where(A.t < ie.CUT, "2020-2023", "2024-2026")
    A["interest"] = np.where(A["rank"] <= .2, "low", np.where(A["rank"] >= .8, "high", "middle"))
    A["vband"] = pd.cut(A.volr, [0, 1.0, 1.5, 99], right=False, labels=["<1.0x", "1.0-1.5x", ">=1.5x"])
    print(f"baseline {len(A)} coin-days: two-sided within 48h {100 * A.two48.mean():.1f}% (24h {100 * A.two24.mean():.1f}%),"
          f" median ER 48h {A.er48.median():.2f}\n")
    for per in ("all", "2020-2023", "2024-2026"):
        P = A if per == "all" else A[A.period == per]
        print(f"--- {per}: two-sided within 48h (24h) | median ER 48h | n")
        for vb in ("<1.0x", "1.0-1.5x", ">=1.5x"):
            line = f"  volume {vb:9s}"
            for it in ("low", "middle", "high"):
                g = P[(P.vband == vb) & (P.interest == it)]
                line += f"  {it:6s} {100 * g.two48.mean():4.1f}% ({100 * g.two24.mean():4.1f}%) ER {g.er48.median():.2f} n={len(g):4d}"
            print(line)
    A.to_csv(os.path.join(arena.ROOT, "research/results/interest_chop.csv"), index=False)


if __name__ == "__main__":
    main()
