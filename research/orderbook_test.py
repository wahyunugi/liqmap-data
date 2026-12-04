"""Does the Binance futures order book add value? (Wahyu, 4 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS (4 Dec 2026, while the archive was still loading; only its structure was looked at).
Data: data/orderbook/binance_futures_depth (collector/bookdepth_archive.py): per hour, the median over Binance's snapshots
of the dollar value of buy orders within 1 to 5% below price and sell orders within 1 to 5% above, BTC and ETH, 2023 to
Nov 2026. The value of hour t is known at the end of hour t; the coin's close of hour t is the start price. Periods:
2023 to 2024 and 2025 to Nov 2026. BM (big move) = 3 x normal 6-hour swing, as everywhere else.
  O1 IMBALANCE (Wahyu: price goes where less money waits). Imbalance = buy orders within 1% / sell orders within 1%.
     Top fifth (much more buying waiting below, thin selling above) -> the first BM within 24 h is UP; bottom fifth ->
     DOWN. Useful if 65%+ in both periods for BTC AND at least 10 points above the base rate of all hours in that
     period, and inside the crowd bands (<2, 2 to 2.5, 2.5+) still at least 10 points above that band's own base.
     Same shown for 2% and 5% (not counted).
     (Base-rate clauses added 4 Dec 2026 before the real run: a dry run on RANDOM order-book numbers gave 56% and 74%
     purely from the trend of the period and from the crowd itself, so a raw percentage alone would mislead.)
  O2 THIN BOOK. Total within 1% (both sides) in its lowest fifth relative to its own 30-day median -> a BM within 24 h
     at least 1.5x as often as in other hours, both periods, and still 1.5x inside the volume bands (24 h volume vs
     normal: under 1, 1 to 1.5, 1.5+), so it is not just quiet or busy times again.
  O3 PULLED ORDERS. Total within 1% fell 30%+ from 24 hours earlier -> a BM within 24 h at least 1.5x as often, both
     periods.
  O4 SUPPORT (money logic). At the formation hour of the supports of research/support_zones.py (2023 onwards): buy orders
     within 2% at least 1.5x the sell orders within 2% -> held more often; useful if held 65%+ in both periods and at
     least 15 points above supports without it.
A source that passes nothing here is dropped from decisions (its collector can stay for later questions only if cheap).
    python research/orderbook_test.py
"""
import glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
DIR = os.path.join(arena.ROOT, "data", "orderbook", "binance_futures_depth")
CUT = pd.Timestamp("2025-01-01").timestamp()


def book(coin):
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(DIR, f"{coin}_*.csv")))])
    w = d.pivot_table(index="t", columns="pct", values="notional", aggfunc="last")
    out = pd.DataFrame(index=w.index)
    for p in (1, 2, 5):
        out[f"b{p}"], out[f"a{p}"] = w.get(-float(p)), w.get(float(p))
    out = out.dropna(); out.index = out.index.astype(int)
    return out


def table(sym, B=None):
    coin = sym[:3]; B = book(coin) if B is None else B
    h = arena.load_live(sym).reset_index(drop=True)
    s1 = h.close.pct_change().rolling(720).std(); h["bm"] = 3 * s1 * np.sqrt(6)
    v24 = h.vol.rolling(24).sum(); h["volr"] = v24 / v24.rolling(720, min_periods=360).median()
    h = h.merge(B, left_on="t", right_index=True, how="inner").reset_index(drop=True)
    h["tot1"] = h.b1 + h.a1; h["rel1"] = h.tot1 / h.tot1.rolling(720, min_periods=240).median()
    h["chg1"] = h.tot1 / h.tot1.shift(24) - 1
    full = arena.load_live(sym).reset_index(drop=True); ix = {int(t): i for i, t in enumerate(full.t.values)}
    C, H, L = full.close.values, full.high.values, full.low.values; first, big = [], []
    for t, bm in zip(h.t.values, h.bm.values):
        k = ix.get(int(t)); f = None
        if k is None or k + 25 >= len(C) or bm != bm: first.append(np.nan); big.append(np.nan); continue
        e = C[k]
        for q in range(k + 1, k + 25):
            if H[q] >= e * (1 + bm): f = 1; break
            if L[q] <= e * (1 - bm): f = -1; break
        first.append(f if f is not None else 0); big.append(f is not None)
    h["first"], h["big"] = first, big
    h["per"] = np.where(h.t < CUT, "2023-24", "2025-26")
    return h.dropna(subset=["first"])


def pc(x, n): return f"{100 * x:.0f}% (n={n})" if n else "-"


def band(c): return np.where(c < 2, "<2", np.where(c < 2.5, "2-2.5", "2.5+"))


def report(sym, h):
    print(f"\n===== {sym[:3]}: {len(h)} hours, {pd.to_datetime(h.t.min(), unit='s'):%Y-%m-%d} to {pd.to_datetime(h.t.max(), unit='s'):%Y-%m-%d}")
    for p in (1, 2, 5):
        line = f"O1 imbalance within {p}%{' (counted)' if p == 1 else ''}: "
        for per in ("2023-24", "2025-26"):
            g = h[h.per == per]; r = g[f"b{p}"] / g[f"a{p}"]; q = pd.qcut(r, 5, labels=False)
            top = g[(q == 4) & (g["first"] != 0)]; bot = g[(q == 0) & (g["first"] != 0)]
            base = g[g["first"] != 0]
            line += f"{per}: base up {pc((base['first'] == 1).mean(), len(base))}; top fifth up first {pc((top['first'] == 1).mean(), len(top))}, bottom fifth down first {pc((bot['first'] == -1).mean(), len(bot))} | "
        print(line)
    for per in ("2023-24", "2025-26"):
        g = h[h.per == per]; r = g.b1 / g.a1; lo, hi = r.quantile(0.2), r.quantile(0.8)
        print(f"   inside crowd bands {per}: " + " | ".join(
            f"{bd}: base up {pc((x[x['first'] != 0]['first'] == 1).mean(), (x['first'] != 0).sum())}, top up {pc((x[(r[x.index] >= hi) & (x['first'] != 0)]['first'] == 1).mean(), ((r[x.index] >= hi) & (x['first'] != 0)).sum())},"
            f" bottom down {pc((x[(r[x.index] <= lo) & (x['first'] != 0)]['first'] == -1).mean(), ((r[x.index] <= lo) & (x['first'] != 0)).sum())}"
            for bd in ("<2", "2-2.5", "2.5+") for x in [g[band(g.acc_lsr.values) == bd]]))
    for per in ("2023-24", "2025-26"):
        g = h[(h.per == per) & h.rel1.notna()]; thin = g.rel1 <= g.rel1.quantile(0.2)
        s = f"O2 thin book {per}: big move in 24h thin {pc(g[thin].big.mean(), thin.sum())} vs others {pc(g[~thin].big.mean(), (~thin).sum())}; inside volume bands: "
        for lab, m in (("<1", g.volr < 1), ("1-1.5", (g.volr >= 1) & (g.volr < 1.5)), ("1.5+", g.volr >= 1.5)):
            s += f"{lab}: {pc(g[m & thin].big.mean(), (m & thin).sum())} vs {pc(g[m & ~thin].big.mean(), (m & ~thin).sum())}; "
        print(s)
    for per in ("2023-24", "2025-26"):
        g = h[(h.per == per) & h.chg1.notna()]; pl = g.chg1 <= -0.30
        print(f"O3 pulled orders (within 1% down 30%+ in 24h) {per}: big move {pc(g[pl].big.mean(), pl.sum())} vs others {pc(g[~pl].big.mean(), (~pl).sum())}")


def o4(sym, h):
    import support_zones as sz
    ev = sz.events(sym); ev = ev[(ev.t >= pd.Timestamp("2023-01-01").timestamp()) & (ev.out != "none")].dropna(subset=["kf"])
    full = arena.load_live(sym).reset_index(drop=True); hb = h.set_index("t"); rows = []
    for _, r in ev.iterrows():
        tf = int(full.t.values[full.index[full.t == r.t][0] + int(r.kf)]) if (full.t == r.t).any() else None
        if tf is None or tf not in hb.index: continue
        x = hb.loc[tf]; rows.append(dict(per="2023-24" if r.t < CUT else "2025-26", heavy=x.b2 >= 1.5 * x.a2, hold=r.out == "hold"))
    R = pd.DataFrame(rows)
    if R.empty: print("O4: no supports with book data"); return
    print("O4 support with buy orders within 2% >= 1.5x sell orders: " + " | ".join(
        f"{per}: held {pc(g[g.heavy].hold.mean(), g.heavy.sum())} vs {pc(g[~g.heavy].hold.mean(), (~g.heavy).sum())}"
        for per in ("2023-24", "2025-26") for g in [R[R.per == per]]))


def main():
    for sym in ("BTCUSDT", "ETHUSDT"):
        h = table(sym); report(sym, h); o4(sym, h)


if __name__ == "__main__":
    main()
