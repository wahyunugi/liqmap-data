"""Search for a combination of our rules with a very high target-hit rate (Wahyu, 8 Dec 2026). Research only.

Wahyu: "there has to be a combination of rules that results in 90+% hit rate; success = the target is hit". Agreed
design: targets equal to or wider than the stop (so a tiny target cannot fake a high hit rate), searched and checked
on the same two periods: a combination must pass in BOTH.
RULES WRITTEN BEFORE THE RESULTS (8 Dec 2026):
  Entries: the morning check of every day (entry at the close of the 07:00 to 08:00 WIB candle, as System v1), BTC and
  ETH pooled, 2021 to Nov 2026; periods 2021-23 and 2024-26.
  Signal: each System v1 method's daily signal (M1 to M10 direction), or "none" (any day, long or short).
  Filters (0, 1 or 2 from different families): crowd <1.5 / 1.5-2.5 / >2.5 / >3; 24 h volume >=1.5x / <1.5x;
  price above / below the 200-day average; 28-day change < -15% / -15 to +15% / > +15%; 3-day funding >0 / <=0.
  Trade: target T and stop S in big moves (BM = 3 x normal 6-hour swing), (T, S) = (1, 1), (1.5, 1), (2, 1);
  7 days at most. SUCCESS = target hit before the stop. Result in R (1R = stop), costs 0.08% per round trip.
  Baseline = success rate of every day with the same side and the same (T, S) in that period.
  PASS = in BOTH periods: at least 15 trades, success at least baseline + 15 points, average result above 0.
  LUCK CHECK: the same search run 20 times with the signal days replaced by random days (same count, same side);
  the number of passes there is what pure chance produces.
  Reported: every pass, the best success rates seen, and the luck check.
    python research/combo_search.py
"""
import itertools, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2021-01-01").timestamp(); FEE = 0.0008
GEOS = [(1, 1), (1.5, 1), (2, 1)]
FAM = {
    "crowd": {"crowd<1.5": lambda r: r.acc < 1.5, "crowd1.5-2.5": lambda r: (r.acc >= 1.5) & (r.acc <= 2.5),
              "crowd>2.5": lambda r: r.acc > 2.5, "crowd>3": lambda r: r.acc > 3},
    "vol": {"vol>=1.5x": lambda r: r.volr >= 1.5, "vol<1.5x": lambda r: r.volr < 1.5},
    "ma": {"above200d": lambda r: r.ma > 0, "below200d": lambda r: r.ma <= 0},
    "trend": {"28d<-15%": lambda r: r.c28 < -0.15, "28d-15..15%": lambda r: (r.c28 >= -0.15) & (r.c28 <= 0.15), "28d>+15%": lambda r: r.c28 > 0.15},
    "fund": {"fund>0": lambda r: r.f3 > 0, "fund<=0": lambda r: r.f3 <= 0},
}


def outcome(C, H, L, k, d, T, S, bm):
    e = C[k]; tp = e * (1 + d * T * bm); st = e * (1 - d * S * bm)
    for q in range(k + 1, min(k + 169, len(C))):
        if (d > 0 and L[q] <= st) or (d < 0 and H[q] >= st): return 0, -1 - FEE / (S * bm)
        if (d > 0 and H[q] >= tp) or (d < 0 and L[q] <= tp): return 1, T / S - FEE / (S * bm)
    q = min(k + 168, len(C) - 1); return 0, d * (C[q] / e - 1) / (S * bm) - FEE / (S * bm)


def table():
    rows = []
    for sym in arena.COINS:
        P = arena.prepare(sym); C, H, L = P["C"], P["H"], P["L"]; t = P["t"]; D = P["D"]
        h = arena.load(sym).reset_index(drop=True)
        bm = (3 * h.close.pct_change().rolling(720).std() * np.sqrt(6)).values
        v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
        ma = h.close.rolling(4800, min_periods=3600).mean().values; acc = h.acc_lsr.values
        tix = {int(x): i for i, x in enumerate(h.t.values)}
        for j in range(len(D)):
            k = int(D.i.values[j]) + 1
            if k + 169 >= len(C) or t[k] < START: continue
            kh = tix.get(int(t[k]));
            if kh is None or bm[kh] != bm[kh]: continue
            r = dict(coin=sym[:3], t=t[k], per="2024-26" if t[k] >= CUT else "2021-23", acc=acc[kh], volr=volr[kh],
                     ma=C[k] / ma[kh] - 1 if ma[kh] == ma[kh] else np.nan, c28=C[k] / C[k - 672] - 1, f3=D.f3.values[j])
            for m in arena.METHODS:
                s = arena.daily_signals(P, m, j); r[m] = 0 if s is None else int(s[0])
            for d in (1, -1):
                for T, S in GEOS:
                    hit, R = outcome(C, H, L, k, d, T, S, bm[kh]); r[f"hit{d}_{T}"] = hit; r[f"R{d}_{T}"] = R
            rows.append(r)
    return pd.DataFrame(rows)


def search(X, base, sig_mask_fn):
    found = []
    filters = [(None, None)] + [(f, n) for f in FAM for n in FAM[f]]
    combos = [()] + [(a,) for a in filters[1:]] + [(a, b) for a, b in itertools.combinations(filters[1:], 2) if a[0] != b[0]]
    for sig in ["none"] + list(arena.METHODS):
        for d in (1, -1):
            sm = sig_mask_fn(sig, d)
            if sm is None: continue
            for cb in combos:
                m = sm.copy()
                for fam, name in cb: m &= FAM[fam][name](X).fillna(False).values
                for T, S in GEOS:
                    ok, st = True, []
                    for per in ("2021-23", "2024-26"):
                        g = X[m & (X.per == per).values]
                        n = len(g); hr = g[f"hit{d}_{T}"].mean() if n else 0; R = g[f"R{d}_{T}"].mean() if n else 0
                        b = base[(per, d, T)]; st.append((n, hr, R, b))
                        if not (n >= 15 and hr >= b + 0.15 and R > 0): ok = False
                    found.append(dict(sig=sig, side="long" if d > 0 else "short", filt=" + ".join(c[1] for c in cb) or "-", T=T, S=S,
                                      ok=ok, n1=st[0][0], hit1=st[0][1], R1=st[0][2], b1=st[0][3], n2=st[1][0], hit2=st[1][1], R2=st[1][2], b2=st[1][3]))
    return pd.DataFrame(found)


if __name__ == "__main__":
    X = table(); print(f"{len(X)} coin-days")
    base = {(per, d, T): X[X.per == per][f"hit{d}_{T}"].mean() for per in ("2021-23", "2024-26") for d in (1, -1) for T, S in GEOS}
    print("baseline success (every day): " + ", ".join(f"{per} {'long' if d > 0 else 'short'} {T}:1 {100 * v:.0f}%" for (per, d, T), v in base.items()))
    real = search(X, base, lambda sig, d: np.ones(len(X), bool) if sig == "none" else ((X[sig] == d).values if (X[sig] == d).any() else None))
    P_ = real[real.ok].copy(); P_["minhit"] = P_[["hit1", "hit2"]].min(axis=1)
    print(f"\n{len(real)} combinations tested, {len(P_)} pass")
    cols = ["sig", "side", "filt", "T", "n1", "hit1", "b1", "R1", "n2", "hit2", "b2", "R2"]
    if len(P_): print(P_.sort_values("minhit", ascending=False)[cols].head(25).round(2).to_string(index=False))
    q = real[(real.n1 >= 15) & (real.n2 >= 15)].copy(); q["minhit"] = q[["hit1", "hit2"]].min(axis=1)
    print("\nhighest success in both periods (any, 15+ trades each):")
    print(q.sort_values("minhit", ascending=False)[cols].head(10).round(2).to_string(index=False))
    rng = np.random.default_rng(1); luck = []
    for it in range(20):
        def rnd(sig, d):
            if sig == "none": return None
            real_m = (X[sig] == d).values
            if not real_m.any(): return None
            m = np.zeros(len(X), bool)
            for per in ("2021-23", "2024-26"):
                idx = np.where((X.per == per).values)[0]; k = int(real_m[idx].sum())
                if k: m[rng.choice(idx, k, replace=False)] = True
            return m
        luck.append(int(search(X, base, rnd).ok.sum()))
    print(f"\nLUCK CHECK: random signal days, same counts: passes per run {luck} (mean {np.mean(luck):.1f})")
