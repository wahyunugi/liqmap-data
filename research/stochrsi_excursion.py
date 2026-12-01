"""Stochastic RSI crosses, measured by how FAR price goes (Wahyu, 1 Dec 2026): not the price exactly 1 or 2 months later,
but the biggest rise and the biggest drop within the next 30 and 60 days. Research only.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Stochastic RSI and crosses exactly as research/stochrsi_cross.py, on monthly,
weekly and daily bars. From the close of the cross bar, using daily highs and lows:
  max rise  = highest high in the next 30 (60) days / close - 1
  max drop  = 1 - lowest low in the next 30 (60) days / close
Compared with the SAME measures from every bar of that timeframe (normal swing), because price always swings both ways.
A bullish cross is useful only if its max rise is clearly bigger than normal and/or its max drop clearly smaller;
a bearish cross the opposite. Also: share of crosses where the move in the signal's direction was bigger than the move
against it. 8 coins, 2020 to Nov 2026; monthly BTC and ETH crosses also listed one by one.
    python research/stochrsi_excursion.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
from stochrsi_cross import stoch_rsi, COINS  # noqa: E402


def daily(sym):
    h = arena.load(sym); h["d"] = pd.to_datetime(h.t, unit="s").dt.floor("D")
    return h.groupby("d").agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))


def excursions(D, t_close, close, days):
    w = D[(D.index > t_close) & (D.index <= t_close + pd.Timedelta(days=days))]
    if len(w) < days * 0.9: return np.nan, np.nan
    return w.high.max() / close - 1, 1 - w.low.min() / close


def table(rule):
    rows = []
    for sym in COINS:
        D = daily(sym); c = D.close.resample(rule).last().dropna()
        k, d = stoch_rsi(c)
        bear = (k.shift(1) > d.shift(1)) & (k < d); bull = (k.shift(1) < d.shift(1)) & (k > d)
        for t in c.index[k.notna() & d.notna()]:
            kind = "bull" if bull[t] else "bear" if bear[t] else "none"
            t_close = t if rule == "D" else min(t, D.index[-1])          # bar closes at its last day
            r = dict(coin=sym[:3], t=t, kind=kind, k=k[t])
            for days in (30, 60):
                r[f"up{days}"], r[f"dn{days}"] = excursions(D, t_close, c[t], days)
            rows.append(r)
    return pd.DataFrame(rows)


def main():
    for rule, lab in (("ME", "monthly"), ("W-SUN", "weekly"), ("D", "daily")):
        T = table(rule)
        print(f"\n===== {lab} bars (8 coins). Median max rise / max drop within 30 and 60 days")
        for days in (30, 60):
            x = T.dropna(subset=[f"up{days}"])
            line = f"  {days}d:"
            for kind, name in (("none", "all bars"), ("bull", "after BULLISH cross"), ("bear", "after BEARISH cross")):
                g = x if kind == "none" else x[x.kind == kind]
                line += f"  {name} n={len(g)}: rise {100 * g[f'up{days}'].median():.1f}% / drop {100 * g[f'dn{days}'].median():.1f}%"
            print(line)
            b = x[x.kind == "bull"]; s = x[x.kind == "bear"]
            print(f"       bullish: rise bigger than drop {100 * (b[f'up{days}'] > b[f'dn{days}']).mean():.0f}% of crosses (all bars {100 * (x[f'up{days}'] > x[f'dn{days}']).mean():.0f}%)"
                  f" | bearish: drop bigger than rise {100 * (s[f'dn{days}'] > s[f'up{days}']).mean():.0f}% (all bars {100 * (x[f'dn{days}'] > x[f'up{days}']).mean():.0f}%)")
            for coin in ("BTC",):
                y = x[x.coin == coin]; yb = y[y.kind == "bull"]; ys = y[y.kind == "bear"]
                print(f"       BTC: all rise {100 * y[f'up{days}'].median():.1f}% drop {100 * y[f'dn{days}'].median():.1f}% | bull n={len(yb)} rise {100 * yb[f'up{days}'].median():.1f}% drop {100 * yb[f'dn{days}'].median():.1f}%"
                      f" | bear n={len(ys)} rise {100 * ys[f'up{days}'].median():.1f}% drop {100 * ys[f'dn{days}'].median():.1f}%")
        if rule == "ME":
            print("  monthly crosses one by one (BTC, ETH): max rise / max drop within 60 days")
            for _, r in T[(T.kind != "none") & T.coin.isin(["BTC", "ETH"])].iterrows():
                print(f"    {r.coin} {r.t:%Y-%m} {r.kind:4s}  rise {100 * r.up60:+6.1f}%  drop {100 * r.dn60:6.1f}%")


if __name__ == "__main__":
    main()
