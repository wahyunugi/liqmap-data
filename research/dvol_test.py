"""Does Deribit's DVOL (expected volatility priced in options) add to our big-move forecast? (1 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. BTC and ETH, one check per day at 00:00 UTC (07:00 WIB), Apr 2021 to Nov 2026.
  DVOL      = last hourly close before the check (data/options/deribit, collector/deribit.py), yearly % volatility
  realized  = normal hourly swing over 720 hours (the risk panel's), scaled to a year: sigma1 x sqrt(8760)
  ratio     = DVOL / realized. Above 1 = options price bigger moves than recently seen
  big move  = touch +/-1 big-move size (BM = 3 x normal 6-hour swing) within 24 hours (the risk panel's measure)
Questions: (1) big-move rate by ratio fifth (quintile), against all days; (2) the same inside each volume band (24h volume
vs 30-day median: <1, 1-1.5, 1.5-2.6, >=2.6), because volume already predicts big moves (risk panel); (3) is DVOL's
own forecast right: how often the 24h move exceeds the DVOL-implied one-day swing (DVOL x sqrt(1/365)); about 32% if exact.
DVOL adds value only if the high-ratio fifth has clearly more big moves than the low fifth inside the volume bands,
in both 2021-2023 and 2024-2026.
    python research/dvol_test.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

CUT = pd.Timestamp("2024-01-01").timestamp()


def days(sym):
    h = arena.load(sym); C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values
    s1 = pd.Series(C).pct_change().rolling(720).std().values
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    dv = pd.read_csv(os.path.join(arena.ROOT, f"data/options/deribit/dvol_{sym[:3]}.csv"))
    dmap = dict(zip(dv.t.astype(int), dv.close.astype(float)))
    rows = []
    for k in range(721, len(C) - 25):
        if t[k] % 86400 or s1[k - 1] != s1[k - 1]: continue
        d = dmap.get(int(t[k]) - 3600)
        if d is None: continue
        e = C[k - 1]; bm = 3 * s1[k - 1] * np.sqrt(6); w = slice(k, k + 24)
        big = H[w].max() >= e * (1 + bm) or L[w].min() <= e * (1 - bm)
        mv = abs(C[k + 23] / e - 1)
        rows.append(dict(t=t[k], dvol=d, ratio=(d / 100) / (s1[k - 1] * np.sqrt(8760)), volr=volr[k - 1], big=big,
                         beyond=mv > (d / 100) * np.sqrt(1 / 365)))
    return pd.DataFrame(rows)


def main():
    for sym in ("BTCUSDT", "ETHUSDT"):
        D = days(sym); D["period"] = np.where(D.t < CUT, "2021-2023", "2024-2026")
        print(f"\n===== {sym[:3]}  {len(D)} days, all days big move 24h {100 * D.big.mean():.1f}%; ratio median {D.ratio.median():.2f}")
        print(f"  DVOL's own forecast: 24h move bigger than the implied one-day swing on {100 * D.beyond.mean():.0f}% of days (32% if exact)")
        for per in ("all", "2021-2023", "2024-2026"):
            P = D if per == "all" else D[D.period == per]
            q = pd.qcut(P.ratio, 5, labels=False)
            line = "  " + per + " by ratio fifth (low to high): " + "  ".join(
                f"{P.ratio[q == i].median():.2f}: {100 * P.big[q == i].mean():.0f}%" for i in range(5))
            print(line)
        print("  inside volume bands (all years): ratio low half vs high half")
        D["vb"] = pd.cut(D.volr, [0, 1, 1.5, 2.6, 99], right=False, labels=["<1.0x", "1.0-1.5x", "1.5-2.6x", ">=2.6x"])
        med = D.ratio.median()
        for vb in ["<1.0x", "1.0-1.5x", "1.5-2.6x", ">=2.6x"]:
            g = D[D.vb == vb]; lo = g[g.ratio < med]; hi = g[g.ratio >= med]
            print(f"    volume {vb:9s}: low ratio {100 * lo.big.mean():5.1f}% (n={len(lo)})  high ratio {100 * hi.big.mean():5.1f}% (n={len(hi)})")


if __name__ == "__main__":
    main()
