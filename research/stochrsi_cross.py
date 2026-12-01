"""Is the Stochastic RSI "bearish cross" accurate? (Wahyu, 1 Dec 2026, after a monthly BTC chart). Research only.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN. Stochastic RSI as on TradingView: RSI 14 (Wilder) of closes, stochastic of RSI
over 14 bars, K = 3-bar average of that, D = 3-bar average of K, scale 0-100. Bearish cross = K moves from above D to
below D. Bullish cross = the opposite.
Accuracy = after a bearish cross, how often price is LOWER h bars later, and the median change, compared with all bars
(the base rate). Same for bullish crosses (higher). Timeframes: weekly (h = 4 and 12 weeks) and daily (h = 7 and 30 days),
8 coins, 2020 to Nov 2026 (our data starts Jan 2020; Binance listing dates for younger coins). Monthly bars: our data only
gives about 40 months after the 28-month warm-up, so monthly crosses are listed one by one for BTC and ETH, not scored.
    python research/stochrsi_cross.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "LINKUSDT"]


def stoch_rsi(c):
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + up / dn)
    lo, hi = rsi.rolling(14).min(), rsi.rolling(14).max()
    st = 100 * (rsi - lo) / (hi - lo)
    k = st.rolling(3).mean(); dd = k.rolling(3).mean()
    return k, dd


def bars(sym, rule):
    h = arena.load(sym); s = pd.Series(h.close.values, index=pd.to_datetime(h.t, unit="s"))
    return s.resample(rule).last().dropna()


def score(rule, horizons):
    rows = []
    for sym in COINS:
        c = bars(sym, rule); k, d = stoch_rsi(c)
        bear = (k.shift(1) > d.shift(1)) & (k < d); bull = (k.shift(1) < d.shift(1)) & (k > d)
        for hz in horizons:
            fwd = c.shift(-hz) / c - 1; ok = fwd.notna() & k.notna() & d.notna()
            rows.append(dict(coin=sym[:3], h=hz, n_bear=int((bear & ok).sum()), bear_down=(fwd[bear & ok] < 0).mean(), bear_med=fwd[bear & ok].median(),
                             n_bull=int((bull & ok).sum()), bull_up=(fwd[bull & ok] > 0).mean(), bull_med=fwd[bull & ok].median(),
                             base_down=(fwd[ok] < 0).mean(), base_med=fwd[ok].median(), n_all=int(ok.sum())))
    return pd.DataFrame(rows)


def main():
    for rule, hs, lab in (("W-SUN", (4, 12), "weekly"), ("D", (7, 30), "daily")):
        R = score(rule, hs)
        for hz in hs:
            g = R[R.h == hz]; w = lambda col, n: (g[col] * g[n]).sum() / g[n].sum()
            print(f"{lab}, {hz} bars later, 8 coins: bearish crosses n={g.n_bear.sum()}: price lower {100 * w('bear_down', 'n_bear'):.0f}% (all bars {100 * w('base_down', 'n_all'):.0f}%)"
                  f" | bullish crosses n={g.n_bull.sum()}: higher {100 * w('bull_up', 'n_bull'):.0f}% (all bars {100 - 100 * w('base_down', 'n_all'):.0f}%)")
            for c in ("BTC", "ETH"):
                x = g[g.coin == c].iloc[0]
                print(f"   {c}: bear n={x.n_bear} lower {100 * x.bear_down:.0f}% median {100 * x.bear_med:+.1f}% | bull n={x.n_bull} higher {100 * x.bull_up:.0f}% median {100 * x.bull_med:+.1f}%"
                      f" | all bars lower {100 * x.base_down:.0f}% median {100 * x.base_med:+.1f}%")
    print("\nmonthly crosses (BTC, ETH), listed:")
    for sym in ("BTCUSDT", "ETHUSDT"):
        c = bars(sym, "ME"); k, d = stoch_rsi(c)
        for t in c.index[1:]:
            i = c.index.get_loc(t)
            if pd.isna(k.iloc[i]) or pd.isna(d.iloc[i - 1]): continue
            if (k.iloc[i - 1] > d.iloc[i - 1]) != (k.iloc[i] > d.iloc[i]):
                kind = "bearish" if k.iloc[i] < d.iloc[i] else "bullish"
                f3 = c.iloc[i + 3] / c.iloc[i] - 1 if i + 3 < len(c) else np.nan
                f6 = c.iloc[i + 6] / c.iloc[i] - 1 if i + 6 < len(c) else np.nan
                print(f"  {sym[:3]} {t:%Y-%m} {kind:8s} K {k.iloc[i]:5.1f} close {c.iloc[i]:>9,.0f}  3 months later {100 * f3:+6.1f}%  6 months later {100 * f6:+6.1f}%")


if __name__ == "__main__":
    main()
