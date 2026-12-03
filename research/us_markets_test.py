"""Do hourly US markets add to what we already watch? (Wahyu, 3 Dec 2026). Research only.

RULES WRITTEN BEFORE THE DATA ARRIVED (3 Dec 2026, written while collector/usmarkets.py made its first download).
Data: hourly candles of Nasdaq 100 futures (nq), S&P 500 futures (es), dollar index (dxy) and 10-year yield (us10y) from
data/markets/us (Yahoo keeps about 2 years), BTC and ETH hourly Binance futures. Two periods of about one year each:
A = start of the data to 30 Nov 2025, B = 1 Dec 2025 onwards. BM (big move) = 3 x normal 6-hour swing of the coin
(std of hourly returns over 720 hours x sqrt(6)), as everywhere else.
  T1 SHOCK. A Nasdaq shock hour = |nq hourly return| at least 3 x nq's normal hourly swing (std of the previous 500 nq
     candles). From the end of that hour: does BTC (ETH) touch +/-1 BM within 6 hours more often than after an ordinary
     nq hour? And of those big moves, how many go the same way as the Nasdaq? Also shown: whether BTC already moved the same
     way in the shock hour itself (moves together vs Nasdaq first).
     Useful if: big-move rate at least 2x the ordinary rate in both periods, and same direction at least 65% in both.
  T2 LEAD. When nq moved at least 1 normal swing in an hour, does the coin's NEXT hour go the same way?
     Useful if: at least 65% in both periods (a coin flip is 50%).
  T3 RISK SCORE. The daily 07:00 WIB check of Principle 42 (flags: Fed/CPI in next 24h, DVOL ratio high, volume 1.5x),
     plus a new flag N = nq moved 2% or more (close to close) in the 24 hours before the check. Big move = touch 1 BM
     within the next 24 hours. Useful if, at the same number of old flags, N = yes has a clearly higher big-move rate
     (at least 1.5x) in both periods for BTC.
  T4 DOLLAR AND YIELDS. At the daily check: dollar index up 0.5% or more in 24 hours, or 10-year yield up 0.10 points or
     more -> coin lower 24 hours later? The mirror (down 0.5%, down 0.10) -> coin higher? Useful if 65% in both periods.
A finding becomes a principle only if it is useful by these rules.
    python research/us_markets_test.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, risk_combo  # noqa: E402
US = os.path.join(arena.ROOT, "data", "markets", "us")
CUT = pd.Timestamp("2025-12-01").timestamp()


def us(name):
    d = pd.read_csv(os.path.join(US, f"{name}_1h.csv")); d["t"] = (d.t // 3600 * 3600).astype(int)
    d = d.drop_duplicates("t", keep="last").sort_values("t").reset_index(drop=True)
    d["r"] = d.close.pct_change(); d["sd"] = d.r.rolling(500, min_periods=200).std().shift(1)
    return d


def coin(sym):
    h = arena.load_live(sym).reset_index(drop=True)
    h["s1"] = h.close.pct_change().rolling(720).std(); h["bm"] = 3 * h.s1 * np.sqrt(6)
    return h


def per(t): return np.where(t < CUT, "A", "B")


def fmt(x, n): return f"{100 * x:.0f}% (n={n})" if n else "- (n=0)"


def t1_t2(sym, nq):
    h = coin(sym); ix = {int(t): i for i, t in enumerate(h.t.values)}; C, H, L = h.close.values, h.high.values, h.low.values
    rows = []
    for _, r in nq.dropna(subset=["r", "sd"]).iterrows():
        k = ix.get(int(r.t))
        if k is None or k + 7 >= len(C) or h.bm.values[k] != h.bm.values[k]: continue
        e, bm = C[k], h.bm.values[k]; w = slice(k + 1, k + 7); up = H[w].max() >= e * (1 + bm); dn = L[w].min() <= e * (1 - bm)
        first = None
        for q in range(k + 1, k + 7):
            if H[q] >= e * (1 + bm): first = 1; break
            if L[q] <= e * (1 - bm): first = -1; break
        z = r.r / r.sd
        rows.append(dict(t=r.t, z=z, sign=np.sign(r.r), big=up or dn, first=first, same_hour=np.sign(C[k] / C[k - 1] - 1),
                         nxt=np.sign(C[k + 1] / C[k] - 1)))
    D = pd.DataFrame(rows); D["p"] = per(D.t.values)
    print(f"\n{sym[:3]}  T1 shock hours (|nq| >= 3 normal swings) vs ordinary nq hours; big move = 1 BM within 6 hours")
    for p in ("A", "B"):
        g = D[D.p == p]; s = g[g.z.abs() >= 3]; o = g[g.z.abs() < 3]; sb = s[s.first.notna()]
        print(f"  period {p}: shock {fmt(s.big.mean(), len(s))} vs ordinary {fmt(o.big.mean(), len(o))};"
              f" big moves same way as Nasdaq {fmt((sb.first == sb.sign).mean(), len(sb))};"
              f" coin already moved the same way in the shock hour {fmt((s.same_hour == s.sign).mean(), len(s))}")
    print(f"{sym[:3]}  T2 next coin hour same way as an nq hour of 1+ normal swing")
    for p in ("A", "B"):
        g = D[(D.p == p) & (D.z.abs() >= 1) & (D.nxt != 0)]
        print(f"  period {p}: {fmt((g.nxt == g.sign).mean(), len(g))}")


def t3_t4(sym, nq, dxy, tnx):
    D = risk_combo.table(sym); h = coin(sym); cmap = dict(zip(h.t.astype(int), h.close))
    nqc = dict(zip(nq.t, nq.close)); dx = dict(zip(dxy.t, dxy.close)); tn = dict(zip(tnx.t, tnx.close))

    def last(m, t):  # last close of a candle that ended at or before t (candle start <= t - 3600), within 30 hours
        for q in range(int(t) - 3600, int(t) - 31 * 3600, -3600):
            if q in m: return m[q]
        return np.nan
    D["nq24"] = [last(nqc, t) / last(nqc, t - 86400) - 1 for t in D.t]
    D["dx24"] = [last(dx, t) / last(dx, t - 86400) - 1 for t in D.t]
    D["tn24"] = [last(tn, t) - last(tn, t - 86400) for t in D.t]   # ^TNX is already in percent (checked on the first download, 3 Dec)
    D["r24"] = [cmap.get(int(t) + 23 * 3600, np.nan) / cmap.get(int(t) - 3600, np.nan) - 1 for t in D.t]
    D = D[D.t >= nq.t.min() + 86400].copy(); D["p"] = per(D.t.values); D["N"] = D.nq24.abs() >= 0.02
    print(f"\n{sym[:3]}  T3 big move within 24h by old flags (0 to 3), with and without N (nq moved 2%+ in the 24h before)")
    for p in ("A", "B"):
        g = D[(D.p == p) & D.nq24.notna()]
        print(f"  period {p}: " + " | ".join(f"{s} flags: N no {fmt(g.big[(g.score == s) & ~g.N].mean(), ((g.score == s) & ~g.N).sum())},"
                                           f" N yes {fmt(g.big[(g.score == s) & g.N].mean(), ((g.score == s) & g.N).sum())}" for s in range(4)))
    print(f"{sym[:3]}  T4 coin 24h later, after the dollar or the 10-year yield moved")
    for p in ("A", "B"):
        g = D[(D.p == p) & D.r24.notna()]
        up = g[(g.dx24 >= 0.005) | (g.tn24 >= 0.10)]; dn = g[(g.dx24 <= -0.005) | (g.tn24 <= -0.10)]
        print(f"  period {p}: dollar/yield up -> coin lower {fmt((up.r24 < 0).mean(), len(up))};"
              f" dollar/yield down -> coin higher {fmt((dn.r24 > 0).mean(), len(dn))}; all days coin lower {fmt((g.r24 < 0).mean(), len(g))}")


def main():
    nq, dxy, tnx = us("nq"), us("dxy"), us("us10y")
    print(f"nq hours {len(nq)} from {pd.to_datetime(nq.t.min(), unit='s'):%Y-%m-%d}; period B from 2025-12-01")
    for sym in ("BTCUSDT", "ETHUSDT"):
        t1_t2(sym, nq); t3_t4(sym, nq, dxy, tnx)


if __name__ == "__main__":
    main()
