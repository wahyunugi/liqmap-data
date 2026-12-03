"""Hourly liquidation-money map over the whole history (for Wahyu's "money" tests, 3 Dec 2026).

The same rules as the website model (site/model.js, calibrated against CoinGlass on 5-minute candles), applied to HOURLY
candles so it can run from 2020: every rise in open interest creates a long level below and a short level above the
average price of the candle, at leverage 25, 50 and 100 (weights 25/175, 50/175, 100/175, maintenance margin 0.01%),
each side worth the full rise in dollars; a level disappears when a candle touches it or when it is older than the window
(24 hours = model v6; 72 hours as a slower variant); a fall in open interest shrinks all levels by the same share.
Not calibrated at hourly resolution: use for comparisons over time, not as exact dollar amounts.
    from money_map import sides
    Lb, Sa = sides(h, window=24, band=0.05)   # $ of long levels within 5% below / short levels within 5% above, per hour
"""
import numpy as np

LEVS = (25, 50, 100); W = (25 / 175, 50 / 175, 100 / 175); MMR = 0.0001


def sides(h, window=24, band=0.05):
    H, L, O, C, OI = h.high.values, h.low.values, h.open.values, h.close.values, h.oi.values
    n = len(C); Lb = np.full(n, np.nan); Sa = np.full(n, np.nan)
    lp = []; usd = []; side = []; born = []
    for i in range(n):
        hi, lo = H[i], L[i]; oldest = i - window
        keep = [j for j in range(len(lp)) if not (lo <= lp[j] <= hi) and born[j] > oldest]
        lp = [lp[j] for j in keep]; usd = [usd[j] for j in keep]; side = [side[j] for j in keep]; born = [born[j] for j in keep]
        if i >= window:
            px = C[i]; a = np.array(lp); u = np.array(usd); s = np.array(side)
            if len(a):
                Lb[i] = u[(s == 0) & (a < px) & (a >= px * (1 - band))].sum()
                Sa[i] = u[(s == 1) & (a > px) & (a <= px * (1 + band))].sum()
            else:
                Lb[i] = Sa[i] = 0.0
        if i + 1 < n and OI[i] == OI[i] and OI[i + 1] == OI[i + 1]:
            dv = OI[i + 1] - OI[i]; e = (O[i] + hi + lo + C[i]) / 4
            if dv > 0:
                for lev, w in zip(LEVS, W):
                    pl, ps = e * (1 - 1 / lev + MMR), e * (1 + 1 / lev - MMR)
                    if not (lo <= pl <= hi): lp.append(pl); usd.append(dv * e * w); side.append(0); born.append(i)
                    if not (lo <= ps <= hi): lp.append(ps); usd.append(dv * e * w); side.append(1); born.append(i)
            elif dv < 0 and usd:
                frac = max(0.0, 1 + dv / max(OI[i], 1e-9))
                usd = [x * frac for x in usd]
    return Lb, Sa
