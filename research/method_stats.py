"""Record of each System v1 method on its own, by side and period, for the evidence line of phone alerts (6 Dec 2026).

arena.simulate with one method at a time, daily checks, AS THE SYSTEM TAKES THEM (score 3+, choppy filter f2), so the
numbers match the alerts; plus the same without the filter ("all") for reference, BTC and ETH, 2021-2023 and 2024 to now.
Output research/method_stats.json: {"M7": {"short": {"2021-23": [n, win, avgR], "2024-26": [...]}, ...}, ...}
    python research/method_stats.py
"""
import json, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch  # noqa: E402

PS = [arena.prepare(s) for s in arena.COINS]; t = PS[0]["t"]; out = {}
for m in arena.METHODS:
    out[m] = {}
    for lab, kw in (("taken", dict(ranked=True, min_rank=3, filt=ch.f2)), ("all", dict(ranked=False))):
        r = arena.simulate(PS, [m], pd.Timestamp("2021-01-01").timestamp(), t[-1], daily=True, **kw)
        T = pd.DataFrame(r["trades"])
        if T.empty: continue
        T["per"] = pd.to_datetime(T.t_in, unit="s").dt.year.map(lambda y: "2021-23" if y <= 2023 else "2024-26")
        for side, g in (("long", T[T.d > 0]), ("short", T[T.d < 0])):
            out[m].setdefault(lab, {})[side] = {p: [int(len(x)), round(float((x.R > 0).mean()), 2), round(float(x.R.mean()), 2)] for p, x in g.groupby("per")}
    print(m, out[m])
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "method_stats.json"), "w"), indent=1)
