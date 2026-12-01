"""Big-move chance from three tested inputs together (Wahyu, 1 Dec 2026): scheduled event, DVOL ratio and volume.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Same daily checks as research/dvol_test.py (BTC and ETH, 00:00 UTC = 07:00 WIB,
Apr 2021 to Nov 2026; big move = touching one big-move size within 24 hours). Three yes/no flags:
  E (event)  = a Fed rate decision or a US inflation report within the next 24 hours (Principle 40)
  R (ratio)  = DVOL / recent swings at or above its median (Principle 41)
  V (volume) = 24-hour volume at least 1.5x its 30-day median (risk panel)
Score = number of flags (0 to 3). Reported: big-move rate per score and per combination, with sample sizes, and the score
in 2021-2023 vs 2024-2026. Supported if the rate rises with the score in both periods for both coins.
    python research/risk_combo.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, dvol_test  # noqa: E402


def table(sym):
    D = dvol_test.days(sym)
    ev = pd.read_csv(os.path.join(arena.ROOT, "data/calendar/events.csv")); ev = ev[ev.kind.isin(["fomc", "cpi"])].t.values
    D["E"] = [bool(((ev >= t) & (ev < t + 86400)).any()) for t in D.t]
    D["R"] = D.ratio >= D.ratio.median(); D["V"] = D.volr >= 1.5
    D["score"] = D.E.astype(int) + D.R.astype(int) + D.V.astype(int)
    D["period"] = np.where(D.t < dvol_test.CUT, "2021-2023", "2024-2026")
    return D


def main():
    for sym in ("BTCUSDT", "ETHUSDT"):
        D = table(sym)
        print(f"\n===== {sym[:3]}  {len(D)} days, all days {100 * D.big.mean():.1f}%")
        for per in ("all", "2021-2023", "2024-2026"):
            P = D if per == "all" else D[D.period == per]
            print(f"  {per:9s} by score: " + "  ".join(f"{s} flags {100 * P.big[P.score == s].mean():4.1f}% (n={(P.score == s).sum()})" for s in range(4)))
        print("  each combination (event / ratio / volume):")
        for e in (False, True):
            for r in (False, True):
                for v in (False, True):
                    g = D[(D.E == e) & (D.R == r) & (D.V == v)]
                    lab = f"{'event' if e else 'no event':8s} {'high ratio' if r else 'low ratio ':10s} {'volume >=1.5x' if v else 'volume <1.5x '}"
                    print(f"    {lab}: {100 * g.big.mean():5.1f}%  n={len(g)}")
    D.to_csv(os.path.join(arena.ROOT, "research/results/risk_combo.csv"), index=False)


if __name__ == "__main__":
    main()
