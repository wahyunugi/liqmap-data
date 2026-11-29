"""Hypothesis from Wahyu (29 Nov 2026, second version), NOT a principle yet: interest of regular traders and volume are
different things (volume can be market makers churning). A great move is likely when interest is LOW but volume is HIGH:
few traders are profitable after the flushes, and returning interest feeds the next wave of liquidations.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN.
  interest = open interest (OI, positions held, in coins). Market makers trade much but hold little, so their volume
             barely changes OI. OI rank = where OI now sits among the past 720 hours (0 = lowest, 1 = highest)
             low interest  : OI rank <= 0.2      high interest : OI rank >= 0.8      else middle
  volume   = futures volume of the last 24 hours / its 30-day median (volr)
             bands: < 1.0 , 1.0 to 1.5 , 1.5 to 2.6 , >= 2.6
  flush    = two-way flush 1 to 4 days ago, as in research/interest_exhaustion.py (stand-in for liquidations)
Observation once a day at 00:00 UTC (07:00 WIB). Outcome: touch +/-1 big-move size (3 x normal 6-hour swing) within 24
and 48 hours. The hypothesis is supported only if, IN THE SAME VOLUME BAND, low interest beats middle and high interest,
in both 2020-2023 and 2024-2026. 8 coins, Sep 2020 to Nov 2026.
    python research/interest_vs_volume.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, interest_exhaustion as ie  # noqa: E402

BANDS = [(0, 1.0, "<1.0x"), (1.0, 1.5, "1.0-1.5x"), (1.5, 2.6, "1.5-2.6x"), (2.6, 99, ">=2.6x")]


def run(sym):
    h = arena.load(sym); h = h[h.oi.notna()].reset_index(drop=True)
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values
    r, s1, lf, sf = ie.flags(h)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    rank = h.oi.rolling(720, min_periods=360).rank(pct=True).values
    rows = []
    for k in range(1200, len(C) - 49):
        if t[k] % 86400 or s1[k] != s1[k] or rank[k] != rank[k]: continue
        bm = 3 * s1[k] * np.sqrt(6); e = C[k]; out = {}
        for hz in (24, 48):
            w = slice(k + 1, k + 1 + hz); u = H[w].max() >= e * (1 + bm); d = L[w].min() <= e * (1 - bm)
            out[hz] = u or d
            if hz == 24: up = u and not d; dn = d and not u
        rows.append(dict(coin=sym[:3], t=t[k], rank=rank[k], volr=volr[k], b24=out[24], b48=out[48], up=up, dn=dn,
                         E=bool(lf[k - 96:k - 24].any() and sf[k - 96:k - 24].any())))
    return pd.DataFrame(rows)


def lvl(x):
    return "low" if x <= 0.2 else "high" if x >= 0.8 else "middle"


def main():
    A = pd.concat([run(s) for s in ie.COINS]).reset_index(drop=True)
    A["period"] = np.where(A.t < ie.CUT, "2020-2023", "2024-2026"); A["interest"] = A["rank"].map(lvl)
    A["vband"] = pd.cut(A.volr, [b[0] for b in BANDS] + [99], right=False, labels=[b[2] for b in BANDS])
    print(f"baseline: {len(A)} coin-days, big move within 24h {100 * A.b24.mean():.1f}%, 48h {100 * A.b48.mean():.1f}%\n")
    for per in ("all", "2020-2023", "2024-2026"):
        P = A if per == "all" else A[A.period == per]
        print(f"--- {per}: big move within 24h (48h) by volume band and interest (open interest rank)   n")
        for vb in [b[2] for b in BANDS]:
            line = f"  volume {vb:9s}"
            for it in ("low", "middle", "high"):
                g = P[(P.vband == vb) & (P.interest == it)]
                line += f"  {it:6s} {100 * g.b24.mean():5.1f}% ({100 * g.b48.mean():4.1f}%) n={len(g):4d}" if len(g) else f"  {it:6s}   -"
            print(line)
    print("\n--- adding the two-way flush 1-4 days ago (all years), volume >= 1.5x")
    hv = A[A.volr >= 1.5]
    for it in ("low", "middle", "high"):
        for e in (True, False):
            g = hv[(hv.interest == it) & (hv.E == e)]
            print(f"  interest {it:6s} flush {'yes' if e else 'no '}: n={len(g):4d}  24h {100 * g.b24.mean():5.1f}%  48h {100 * g.b48.mean():5.1f}%"
                  f"  of 24h moves up {g.up.sum()} down {g.dn.sum()}")
    A.to_csv(os.path.join(arena.ROOT, "research/results/interest_vs_volume.csv"), index=False)


if __name__ == "__main__":
    main()
