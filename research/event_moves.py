"""Do big moves cluster on scheduled event days? (1 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Events from data/calendar/events.csv (collector/calendar_events.py):
Fed decisions (fomc), US inflation reports (cpi), Deribit options expiries (monthly, quarterly). BTC and ETH hourly,
2020 to Nov 2026. For each event: start = close of the hour before the event hour. Measured in big-move units
(BM = 3 x normal 6-hour swing, the risk panel's unit):
  big 6h  = price touches +/-1 BM within the event hour and the 5 hours after
  big 24h = the same within 24 hours
  size    = largest excursion within 6 hours, in BM
Baseline = the same measures starting at the SAME clock hour (UTC) on every day without any event within 24 hours,
so normal time-of-day swings (US market open etc.) are taken out. An event type matters if its big-move rate is well
above its baseline for both coins.
    python research/event_moves.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402


def measure(H, L, C, k, bm):
    e = C[k - 1]
    w6 = slice(k, k + 6); w24 = slice(k, k + 24)
    x6 = max(H[w6].max() / e - 1, 1 - L[w6].min() / e) / bm
    x24 = max(H[w24].max() / e - 1, 1 - L[w24].min() / e) / bm
    return x6 >= 1, x24 >= 1, x6


def main():
    ev = pd.read_csv(os.path.join(arena.ROOT, "data/calendar/events.csv"))
    for sym in ("BTCUSDT", "ETHUSDT"):
        h = arena.load(sym); t = h.t.values; H, L, C = h.high.values, h.low.values, h.close.values
        s1 = pd.Series(C).pct_change().rolling(720).std().values; bm = 3 * s1 * np.sqrt(6)
        idx = {int(x): i for i, x in enumerate(t)}
        evh = {int(x) // 3600 * 3600 for x in ev.t}
        near = set()
        for x in evh:
            for d in range(-24, 25): near.add(x + d * 3600)
        print(f"\n===== {sym[:3]}")
        for kind in ("fomc", "cpi", "expiry_monthly", "expiry_quarterly"):
            E = ev[ev.kind == kind]; res = []; base = []
            hours = set()
            for x in E.t:
                k = idx.get(int(x) // 3600 * 3600)
                if k is None or k < 721 or k + 24 >= len(C) or bm[k - 1] != bm[k - 1]: continue
                res.append(measure(H, L, C, k, bm[k - 1])); hours.add(int(x) // 3600 % 24)
            for k in range(721, len(C) - 24):
                if t[k] % 86400 // 3600 in hours and int(t[k]) not in near and bm[k - 1] == bm[k - 1]:
                    base.append(measure(H, L, C, k, bm[k - 1]))
            r = np.array(res, dtype=float); b = np.array(base, dtype=float)
            if not len(r): continue
            print(f"  {kind:17s} n={len(r):3d}: big move 6h {100 * r[:, 0].mean():5.1f}% (normal {100 * b[:, 0].mean():4.1f}%)"
                  f" | 24h {100 * r[:, 1].mean():5.1f}% (normal {100 * b[:, 1].mean():4.1f}%)"
                  f" | median size 6h {np.median(r[:, 2]):.2f} BM (normal {np.median(b[:, 2]):.2f}) | baseline days {len(b)}")


if __name__ == "__main__":
    main()
