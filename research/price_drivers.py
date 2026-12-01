"""What usually drives BTC and ETH up? (Wahyu, 1 Dec 2026). Research only, not a principle.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Daily (UTC day = 07:00 to 07:00 WIB), BTC and ETH.
Drivers, all from our own data:
  fut_flow  futures aggressive buying: (aggressive buy volume - aggressive sell volume) / volume, Binance futures
  spot_flow spot aggressive buying, same formula, Binance spot
  oi        open interest change in % (Binance futures, coins): new positions opened (+) or closed (-)
  premium   Coinbase premium, daily average (US price minus Binance price, %): US demand
  etf       ETF net flow, $M (BTC from Jan 2024, ETH from Jul 2024)
  stables   stablecoin supply change, % per day (USDT + USDC)
Measures (Spearman rank correlation, robust to outliers):
  same day : driver on day t vs price change on day t    (moves WITH price, explains, but may be a result)
  leads    : driver on day t vs price change on day t+1  (useful to trade: known before the move)
  follows  : price change on day t vs driver on day t+1  (driver reacts to price)
Plus a profile of the 10% biggest up days: median of each driver on those days vs all days, and the share of those
days with open interest rising (new longs) vs falling (shorts squeezed out / positions closed).
Periods 2021-2023 and 2024-2026.
    python research/price_drivers.py
"""
import glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

R = arena.ROOT


def daily(sym):
    h = arena.load(sym); h["d"] = pd.to_datetime(h.t, unit="s").dt.floor("D")
    g = h.groupby("d").agg(close=("close", "last"), vol=("vol", "sum"), tb=("taker_buy", "sum"), oi=("oi", "last"),
                           svol=("spot_vol", "sum"), stb=("spot_taker_buy", "sum"), n=("t", "size"))
    g = g[g.n == 24]
    D = pd.DataFrame(index=g.index)
    D["ret"] = 100 * g.close.pct_change()
    D["fut_flow"] = 100 * (2 * g.tb - g.vol) / g.vol
    D["spot_flow"] = 100 * (2 * g.stb - g.svol) / g.svol
    D["oi"] = 100 * g.oi.pct_change()
    p = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{R}/data/premium/1h/{sym}_*.csv"))])
    p["d"] = pd.to_datetime(p.t, unit="s").dt.floor("D"); D["premium"] = p.groupby("d").prem.mean()
    e = pd.read_csv(f"{R}/data/etf/{sym[:3]}.csv"); e["d"] = pd.to_datetime(e.date); D["etf"] = e.set_index("d").total
    s = pd.read_csv(f"{R}/data/stablecoins/daily.csv"); s["d"] = pd.to_datetime(s.date)
    D["stables"] = 100 * s.set_index("d").total.pct_change()
    return D[D.index >= "2021-01-01"]


DR = ["fut_flow", "spot_flow", "oi", "premium", "etf", "stables"]


def main():
    for sym in ("BTCUSDT", "ETHUSDT"):
        D = daily(sym)
        print(f"\n===== {sym[:3]}  ({D.index.min():%Y-%m-%d} to {D.index.max():%Y-%m-%d})")
        for per, m in (("2021-2023", D.index < "2024-01-01"), ("2024-2026", D.index >= "2024-01-01")):
            P = D[m]; nxt = P.ret.shift(-1)
            print(f"--- {per}: rank correlation with the daily price change")
            print(f"  {'driver':10s} {'same day':>9s} {'leads':>7s} {'follows':>8s}   n")
            for k in DR:
                x = P[k]
                if x.notna().sum() < 60: continue
                same = x.corr(P.ret, method="spearman"); lead = x.corr(nxt, method="spearman")
                fol = P.ret.corr(x.shift(-1), method="spearman")
                print(f"  {k:10s} {same:+9.2f} {lead:+7.2f} {fol:+8.2f}   {x.notna().sum()}")
            top = P[P.ret >= P.ret.quantile(0.9)]
            prof = "  ".join(f"{k} {top[k].median():+.2f} (all {P[k].median():+.2f})" for k in DR if P[k].notna().sum() >= 60)
            print(f"  biggest 10% up days (n={len(top)}, median rise {top.ret.median():.1f}%): {prof}")
            t2 = top.oi.dropna(); oi_up = (t2 > 0).mean()
            print(f"  on those days open interest rose {100 * oi_up:.0f}% of the time (new positions), fell {100 * (1 - oi_up):.0f}% (positions closed), n={len(t2)}")


if __name__ == "__main__":
    main()
