"""Hypothesis from Wahyu (29 Nov 2026), NOT a principle yet: a big move tends to come when interest is low, after a phase
of liquidations on both sides has exhausted traders.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN.
Data: hourly price, futures volume and open interest (OI) for 8 coins, Sep 2020 to Nov 2026 (OI starts Sep 2020).
Real liquidation records exist only from Oct 2026, too short, so liquidations are measured with a stand-in:
  sigma1      = std of hourly returns over 720 hours; BM (big move) = 3 x sigma1 x sqrt(6), as in the risk panel
  long flush  = an hour with return <= -2 sigma1 AND OI change in the bottom 10% of the past 720 hours (longs forced out)
  short flush = an hour with return >= +2 sigma1 AND OI change in the bottom 10% (shorts forced out)
  The stand-in is checked against the real liquidation records of BTC and ETH, Oct to Nov 2026.
Observation points: once a day at 00:00 UTC (07:00 WIB), so no two observations overlap. At each point k:
  two-way flush (E) = at least one long flush AND at least one short flush in hours k-96 .. k-25 (1 to 4 days ago)
  low interest  (Q) = futures volume of the last 24 hours < 0.8 x its 30-day median
  OI cooling    (O) = OI now below OI 72 hours ago
Outcome: within the next 24 hours, price touches +1 BM or -1 BM from the close at k (big move). Also 48 hours.
Groups compared: all days; Q only; E only; E and Q (the hypothesis); E and Q and O (strict).
Split 2020-2023 and 2024-2026. Direction of the move reported but not part of the hypothesis.
    python research/interest_exhaustion.py
"""
import glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "LINKUSDT"]
CUT = pd.Timestamp("2024-01-01").timestamp()


def flags(h):
    C = h.close.values; r = pd.Series(C).pct_change()
    s1 = r.rolling(720).std(); doi = pd.Series(h.oi.values).pct_change()
    q10 = doi.rolling(720, min_periods=360).quantile(0.10)
    lf = ((r <= -2 * s1) & (doi <= q10)).values; sf = ((r >= 2 * s1) & (doi <= q10)).values
    return r, s1.values, lf, sf


def check_proxy(sym):
    h = arena.load_live(sym); r, s1, lf, sf = flags(h)
    lq = arena.five("liquidations", sym); lq["t"] = lq.t // 3600 * 3600
    g = lq.groupby("t")[["l", "s"]].sum()
    d = pd.DataFrame({"t": h.t, "lf": lf, "sf": sf}).merge(g, left_on="t", right_index=True)
    d = d[d.t >= g.index.min()]
    out = f"{sym[:3]} proxy check ({len(d)} hours with real records): "
    for k, col in (("lf", "l"), ("sf", "s")):
        x = d[d[k]]; y = d[~d[k]]
        out += f"{'long' if k == 'lf' else 'short'} flush hours n={len(x)}, median real {'long' if col == 'l' else 'short'} liquidations ${x[col].median() / 1e6:.1f}M vs other hours ${y[col].median() / 1e6:.2f}M; "
    big = d[col].quantile(0.95)
    for k, col in (("lf", "l"), ("sf", "s")):
        top = d[d[col] >= d[col].quantile(0.95)]
        out += f"share of top-5% {'long' if col == 'l' else 'short'} liquidation hours flagged {100 * top[k].mean():.0f}%; "
    return out


def run(sym):
    h = arena.load(sym); h = h[h.oi.notna()].reset_index(drop=True)
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values
    r, s1, lf, sf = flags(h)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    oi = h.oi.values; rows = []
    for k in range(1200, len(C) - 49):
        if t[k] % 86400 != 0 or s1[k] != s1[k]: continue
        bm = 3 * s1[k] * np.sqrt(6); e = C[k]
        res = {}
        for hz in (24, 48):
            hit = 0
            for q in range(k + 1, k + 1 + hz):
                u, d = H[q] >= e * (1 + bm), L[q] <= e * (1 - bm)
                if u or d: hit = 1 if u and not d else -1 if d and not u else 2; break
            res[hz] = hit
        rows.append(dict(coin=sym[:3], t=t[k], E=bool(lf[k - 96:k - 24].any() and sf[k - 96:k - 24].any()),
                         Q=volr[k] < 0.8, O=oi[k] < oi[k - 72], big24=res[24] != 0, big48=res[48] != 0, dir24=res[24]))
    return pd.DataFrame(rows)


def main():
    for s in ("BTCUSDT", "ETHUSDT"):
        print(check_proxy(s))
    A = pd.concat([run(s) for s in COINS]).reset_index(drop=True); A["period"] = np.where(A.t < CUT, "2020-2023", "2024-2026")
    groups = {"all days": A.E | ~A.E, "Q low interest": A.Q, "E two-way flush 1-4 days ago": A.E,
              "E and Q (hypothesis)": A.E & A.Q, "E and Q and O (strict)": A.E & A.Q & A.O,
              "E and not Q": A.E & ~A.Q, "Q and not E": A.Q & ~A.E}
    print("\nchance of a big move (touch +/-1 BM)   within 24h          within 48h        up/down/both of 24h hits")
    for per in ("2020-2023", "2024-2026", "all"):
        P = A if per == "all" else A[A.period == per]
        print(f"--- {per}  ({len(P)} coin-days)")
        for name, m in groups.items():
            g = P[m[P.index]]
            if len(g) == 0: continue
            d = g[g.big24]
            print(f"  {name:32s} n={len(g):5d}  {100 * g.big24.mean():5.1f}%            {100 * g.big48.mean():5.1f}%"
                  f"            {(d.dir24 == 1).sum()}/{(d.dir24 == -1).sum()}/{(d.dir24 == 2).sum()}")
    A.to_csv(os.path.join(arena.ROOT, "research/results/interest_exhaustion.csv"), index=False)


if __name__ == "__main__":
    main()
