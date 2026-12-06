"""Does each visit back to a support weaken it? (Wahyu, 6 Dec 2026). Research only.

Question: "how much damage a visiting price has done to a support, so we can judge whether it will break or hold".
RULES WRITTEN BEFORE THE RESULTS (6 Dec 2026). Supports and outcomes as research/support_zones.py (formed = bounce of one
normal weekly swing sw from the lowest low L; hold = price goes half a swing above the bounce top before an hourly close
more than 1% below L; break = that close). 8 coins, Sep 2020 to Nov 2026; periods 2020-23 and 2024-26.
A VISIT = after formation, price comes back down to within a quarter swing of the low (low <= L x (1 + sw/4)), counted
again only after price has risen at least half a swing above that visit's low.
  V1 DAMAGE PER VISIT. Among supports that reached at least k visits before their outcome (k = 1, 2, 3+): % that broke.
     Wahyu's idea holds if the break rate rises with k by 15+ points from k=1 to k=3+ in both periods.
  V2 DEPTH. Deepest visit within a tenth of a swing of the low (almost touched) vs never closer than a quarter swing:
     break rates; idea holds if almost-touched breaks 15+ points more often, both periods.
  V3 VOLUME ON THE VISIT. Visits on heavy volume (24 h volume 1.5x normal or more at the visit's low) vs light: break rate
     of the support afterwards; reported, same bar.
  CORRECTION written after the first run (6 Dec 2026), before any further look: the first definition counted the move
  that BREAKS a support as a visit (a break always comes within a quarter swing of the low first), which makes "visited"
  supports look weak by construction (no visit: broke 0 to 3%). The fair measure counts only SURVIVED visits: a visit
  after which price rose at least half a swing again before the outcome. V1c and V2c below use survived visits only;
  the first-run numbers are kept in the output for the record.
    python research/support_visits.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp()

rows = []
for sym in sz.COINS:
    h = arena.load(sym).reset_index(drop=True); ix = {int(t): i for i, t in enumerate(h.t.values)}
    C, H, L = h.close.values, h.high.values, h.low.values
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    ev = sz.events(sym); ev = ev[(ev.t >= START) & (ev.out != "none")].dropna(subset=["kf"])
    for _, r in ev.iterrows():
        i = ix[int(r.t)]; kf = i + int(r.kf); lo, s, pk = float(r.L), float(r.sw), float(r.P)
        ko = None
        for q in range(kf + 1, min(kf + 720, len(C))):
            if C[q] < lo * 0.99 or H[q] > pk * (1 + 0.5 * s): ko = q; break
        if ko is None: continue
        visits, deep, armed, vlow, heavy = 0, np.inf, True, None, []; surv, sdeep, sheavy, cur = 0, np.inf, False, None
        for q in range(kf + 1, ko):
            if armed and L[q] <= lo * (1 + s / 4):
                visits += 1; armed = False; vlow = L[q]; heavy.append(volr[q] >= 1.5 if volr[q] == volr[q] else False)
                cur = heavy[-1]
            if not armed:
                vlow = min(vlow, L[q])
                if H[q] >= vlow * (1 + s / 2):
                    armed = True; surv += 1; sdeep = min(sdeep, (vlow / lo - 1) / s); sheavy = sheavy or bool(cur)
            if L[q] <= lo * (1 + s / 4): deep = min(deep, (L[q] / lo - 1) / s)
        rows.append(dict(coin=sym[:3], per="2024-26" if r.t >= CUT else "2020-23", brk=r.out == "break", visits=visits,
                         deep=deep, heavy_any=any(heavy), surv=surv, sdeep=sdeep, sheavy=sheavy))
D = pd.DataFrame(rows)


def pc(g): return f"broke {100 * g.brk.mean():.0f}% (n={len(g)})" if len(g) else "-"


print(f"{len(D)} supports with an outcome")
for per in ("2020-23", "2024-26"):
    g = D[D.per == per]
    print(f"\n{per}: no visit {pc(g[g.visits == 0])}")
    print("  V1 reached at least k visits: " + " | ".join(f"k={k}{'+' if k == 3 else ''}: {pc(g[g.visits >= k])}" for k in (1, 2, 3)))
    v = g[g.visits >= 1]
    print(f"  V2 deepest visit within 0.1 swing {pc(v[v.deep <= 0.1])} vs never closer than 0.25 swing {pc(g[g.visits == 0])};"
          f" 0.1 to 0.25 {pc(v[(v.deep > 0.1)])}")
    print(f"  V3 a visit on heavy volume {pc(v[v.heavy_any])} vs only light-volume visits {pc(v[~v.heavy_any])}")

print("\nCORRECTED (survived visits only):")
for per in ("2020-23", "2024-26"):
    g = D[D.per == per]
    print(f"{per}: " + " | ".join(f"{k}{'+' if k == 3 else ''} survived visits: {pc(g[g.surv >= k] if k else g[g.surv == 0])}" for k in (0, 1, 2, 3)))
    v = g[g.surv >= 1]
    print(f"  V2c deepest survived visit within 0.1 swing {pc(v[v.sdeep <= 0.1])} vs only shallower visits (0.1 to 0.25) {pc(v[v.sdeep > 0.1])}")
    print(f"  V3c a survived visit on heavy volume {pc(v[v.sheavy])} vs light {pc(v[~v.sheavy])}")
