"""Follow-up to Principle 39 (Wahyu, 1 Dec 2026): with HIGH interest a volume explosion gives a big move less often,
but is the move MORE SEVERE (bigger) when it comes?

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Same days, interest and volume as research/interest_vs_volume.py.
  severity  = largest excursion within the next 24 hours (48 hours), max(high/start - 1, 1 - low/start), in big-move units
              (BM = 3 x normal 6-hour swing), measured on ALL days in the band (not only days with a big move)
  given-move severity = the same, only on days that reached 1 BM
  very big  = excursion >= 2 BM within 48 hours
Compared at volume >= 2.6x and 1.5-2.6x, interest low / middle / high, 2020-2023 and 2024-2026, 8 coins.
"More severe" is supported if high interest has a larger median given-move severity AND a higher very-big rate than
low interest, in both periods, at volume >= 2.6x.
    python research/interest_severity.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, interest_exhaustion as ie  # noqa: E402


def run(sym):
    h = arena.load(sym); h = h[h.oi.notna()].reset_index(drop=True)
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values
    s1 = pd.Series(C).pct_change().rolling(720).std().values
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    rank = h.oi.rolling(720, min_periods=360).rank(pct=True).values
    rows = []
    for k in range(1200, len(C) - 49):
        if t[k] % 86400 or s1[k] != s1[k] or rank[k] != rank[k] or volr[k] < 1.5: continue
        bm = 3 * s1[k] * np.sqrt(6); e = C[k]; row = dict(t=t[k], rank=rank[k], volr=volr[k])
        for hz in (24, 48):
            w = slice(k + 1, k + 1 + hz)
            row[f"x{hz}"] = max(H[w].max() / e - 1, 1 - L[w].min() / e) / bm
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    A = pd.concat([run(s) for s in ie.COINS]).reset_index(drop=True)
    A["period"] = np.where(A.t < ie.CUT, "2020-2023", "2024-2026")
    A["interest"] = np.where(A["rank"] <= .2, "low", np.where(A["rank"] >= .8, "high", "middle"))
    for vb, m in ((">=2.6x", A.volr >= 2.6), ("1.5-2.6x", (A.volr >= 1.5) & (A.volr < 2.6))):
        for per in ("all", "2020-2023", "2024-2026"):
            P = A[m] if per == "all" else A[m & (A.period == per)]
            print(f"--- volume {vb}, {per}")
            for it in ("low", "middle", "high"):
                g = P[P.interest == it]; gm = g[g.x24 >= 1]
                print(f"  {it:6s} n={len(g):4d}  median excursion 24h {g.x24.median():.2f} BM (48h {g.x48.median():.2f})"
                      f" | given a big move: median {gm.x24.median():.2f} BM, 90th pct {gm.x24.quantile(.9):.2f} (n={len(gm)})"
                      f" | >=2 BM within 48h {100 * (g.x48 >= 2).mean():.1f}%")
    A.to_csv(os.path.join(arena.ROOT, "research/results/interest_severity.csv"), index=False)


if __name__ == "__main__":
    main()
