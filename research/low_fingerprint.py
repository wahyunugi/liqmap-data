"""What happened at real cycle lows, and how did they differ from lows that broke? (Wahyu, 9 Dec 2026: "i just want you to
see what exactly happened when a low was formed and the up rally is really happening. i don't want to miss this low").
Research only; descriptive.

RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026):
  REAL LOWS: major lows of BTC and ETH since Oct 2020 (research/support_rearm.py major_lows: lowest daily low 60 days
  either side, then +30% within 90 days); the hour of the low = the lowest hourly low of that day.
  FAKE LOWS: support lows that formed (a bounce of one weekly swing) and later BROKE (research/support_rearm.py, BTC and
  ETH, Oct 2020 on). These are the lows that looked like a bottom at the time.
  Measured at each low (h = hour of the low):
    fall28   price change in the 28 days before the low
    vol      highest 24 h futures volume within 24 h of the low, vs its 30-day median
    oi_in    open interest (coins) change from 7 days before to the low
    fund3    Binance funding summed over the 3 days before the low (% ; negative = shorts paying)
    crowd    crowd (accounts long per short) at the low, and its change to +1, +3 and +7 days
    buy24    aggressive buying share of futures volume in the 24 h after the low
    oi_out   open interest change from the low to +7 days
  Shown: every real low in full, then the median of real vs fake lows and how often each sign was present
  (crowd lower at +3 days; open interest fell 5%+ into the low; funding negative; volume 2x+; buying share above 50%).
  Then the same numbers for BTC and ETH now (lowest low of the last 20 days).
    python research/low_fingerprint.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_rearm as sr  # noqa: E402
T0 = pd.Timestamp("2020-10-01").timestamp(); H24 = 24


def feats(h, fund, k):
    C, A, OI, V, TB = h.close.values, h.acc_lsr.values, h.oi.values, h.vol.values, h.taker_buy.values; n = len(C)
    v24 = pd.Series(V).rolling(24).sum().values; med = pd.Series(v24).rolling(720, min_periods=360).median().values
    g = lambda a, i: a[i] if 0 <= i < n else np.nan
    win = slice(max(0, k - 24), min(n, k + 25))
    r = dict(fall28=100 * (C[k] / g(C, k - 672) - 1), vol=np.nanmax(v24[win] / med[win]),
             oi_in=100 * (OI[k] / g(OI, k - 168) - 1), fund3=100 * np.nansum(fund[max(0, k - 72):k]),
             crowd=A[k], c1=g(A, k + 24) - A[k], c3=g(A, k + 72) - A[k], c7=g(A, k + 168) - A[k],
             buy24=100 * np.nansum(TB[k + 1:k + 25]) / np.nansum(V[k + 1:k + 25]) if k + 25 <= n and np.isfinite(TB[k + 1:k + 25]).all() else np.nan,
             oi_out=100 * (g(OI, k + 168) / OI[k] - 1))
    return r


rows = []
for sym in ("BTCUSDT", "ETHUSDT"):
    P = arena.prepare(sym, live=True); h = arena.load_live(sym).reset_index(drop=True); fund = P["fund"]
    assert len(fund) == len(h)
    L, t = h.low.values, h.t.values
    for day, lo in sr.major_lows(h[h.t >= T0 - 60 * 86400].reset_index(drop=True)):
        if day.timestamp() < T0: continue
        m = np.where((t >= day.timestamp()) & (t < day.timestamp() + 86400))[0]; k = int(m[np.argmin(L[m])])
        up10 = np.argmax(h.high.values[k:] >= L[k] * 1.10); up20 = np.argmax(h.high.values[k:] >= L[k] * 1.20)
        rt = (L[k + 24:k + 24 * 30] <= L[k] * 1.03).any()
        rows.append(dict(kind="real", coin=sym[:3], when=f"{day:%Y-%m-%d}", low=L[k], days_to_10=round(up10 / 24, 1),
                         days_to_20=round(up20 / 24, 1), retest=rt, **feats(h, fund, k)))
    S, _ = sr.supports(sym, live=True); ix = {int(x): i for i, x in enumerate(t)}
    for _, r in S[(S.t_low >= T0) & (S.out == "break")].iterrows():
        k = ix[int(r.t_low)]
        rows.append(dict(kind="fake", coin=sym[:3], when=f"{pd.to_datetime(r.t_low, unit='s'):%Y-%m-%d}", low=r.L, **feats(h, fund, k)))
X = pd.DataFrame(rows); pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
cols = ["coin", "when", "low", "fall28", "vol", "oi_in", "fund3", "crowd", "c1", "c3", "c7", "buy24", "oi_out", "days_to_10", "days_to_20", "retest"]
print("REAL LOWS"); print(X[X.kind == "real"][cols].round(2).to_string(index=False))
num = ["fall28", "vol", "oi_in", "fund3", "crowd", "c1", "c3", "c7", "buy24", "oi_out"]
print("\nMEDIANS (real vs fake lows)"); print(X.groupby("kind")[num].median().round(2).to_string())
sign = {"crowd lower at +3 days": X.c3 < 0, "crowd lower at +1 day": X.c1 < 0, "open interest fell 5%+ into the low": X.oi_in <= -5,
        "funding negative (3 days)": X.fund3 < 0, "volume 2x+": X.vol >= 2, "buying share >50% next 24h": X.buy24 > 50,
        "crowd under 2 at the low": X.crowd < 2, "fall 25%+ in 28 days": X.fall28 <= -25}
print("\nHOW OFTEN EACH SIGN WAS PRESENT")
for k_, m in sign.items():
    print(f"  {k_:<38} real {100 * m[X.kind == 'real'].mean():>3.0f}% ({m[X.kind == 'real'].sum()}/{(X.kind == 'real').sum()})"
          f" | fake {100 * m[X.kind == 'fake'].mean():>3.0f}% ({m[X.kind == 'fake'].sum()}/{(X.kind == 'fake').sum()})")
print("\nNOW (lowest low of the last 20 days)")
for sym in ("BTCUSDT", "ETHUSDT"):
    P = arena.prepare(sym, live=True); h = arena.load_live(sym).reset_index(drop=True)
    k = len(h) - 480 + int(np.argmin(h.low.values[-480:])); f = feats(h, P["fund"], k)
    print(f"  {sym[:3]} low {h.low.values[k]:,.2f} at {pd.to_datetime(h.t.values[k] + 7 * 3600, unit='s'):%d %b %H:%M} WIB, "
          f"hours since {len(h) - 1 - k}; now {h.close.values[-1]:,.2f}; crowd now {h.acc_lsr.values[-1]:.2f}; "
          + ", ".join(f"{a} {b:.2f}" for a, b in f.items()))
