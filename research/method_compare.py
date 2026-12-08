"""Is there a published method that performs better than ours? (Wahyu, 9 Dec 2026: "search it. is there any other method
that actually performs better than ours?"). Research only.

Methods found in the search (9 Dec 2026) that are simple enough to rebuild exactly on our data:
  B&H     buy and hold (the benchmark every paper uses).
  TSMOM   time-series momentum, long only: long when the 28-day return is positive, else cash, re-decided every 5 days
          (best pair in the AUT momentum study: Sharpe 1.51 after costs, 2013-2023).
  TSMOM-LS the same, short when the 28-day return is negative (the classic long-short version).
  TSMOM-VT the long-only version scaled to a 50% yearly volatility target (30-day realised volatility, at most 2x),
          the volatility-scaling the studies say adds 0.4 Sharpe.
  MA      moving-average crossover 5 / 100 days, long only (the settings tested out of sample in the whoistorres study).
  CARRY   spot long + perpetual short, earning Binance funding (Christin et al., "The crypto carry trade").
  OURS    System v1 as the paper account replays it (10 signals, score 3+, choppy filter, 0.5% risk per score point).
RULES WRITTEN BEFORE THE RESULTS (9 Dec 2026):
  BTC and ETH, 50/50 for the single-coin methods (rebalanced daily); daily closes at 00:00 UTC; costs 0.05% per side on
  every change of position (arena.FEE), funding paid or earned on futures positions; no interest on cash.
  Periods 2020-10 to 2023 and 2024 to Nov 2026. Measures: yearly return (compound), yearly volatility, Sharpe (yearly
  return over volatility, risk-free 0, daily returns x sqrt 365), deepest fall, Calmar (yearly return / deepest fall).
  BETTER THAN OURS = higher Sharpe in BOTH periods and a deepest fall no worse than ours in both. (Return alone can be
  raised by risking more, so Sharpe and the deepest fall are the fair measures.)
  Note: OURS was built and frozen on these same years, the outside methods were published elsewhere, so the comparison
  flatters OURS; that is stated with the result.
    python research/method_compare.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, arena_chop as ch  # noqa: E402
T0 = pd.Timestamp("2020-10-01"); CUT = pd.Timestamp("2024-01-01"); FEE = arena.FEE


def daily(sym):
    P = arena.prepare(sym, live=True); t = pd.to_datetime(P["t"], unit="s")
    df = pd.DataFrame({"c": P["C"], "f": P["fund"]}, index=t)
    d = df.c.resample("D").last().to_frame(); d["f"] = df.f.resample("D").sum()    # funding paid by longs that day
    return d.dropna()


def run_pos(d, pos):
    """pos = position held from this close to the next (fraction of capital, + long, - short); returns daily returns."""
    r = d.c.pct_change().fillna(0); p = pos.shift(1).fillna(0)
    return p * r - p * d.f - (pos.diff().abs().fillna(pos.abs()) * FEE).shift(1).fillna(0)


def methods(d):
    c = d.c; out = {}
    out["B&H"] = run_pos(d, pd.Series(1.0, index=d.index)) + d.f.shift(0) * 0   # spot: no funding
    out["B&H"] = c.pct_change().fillna(0)
    sig = (c / c.shift(28) - 1)
    k = np.arange(len(c)); keep = pd.Series(np.where(k % 5 == 0, 1, np.nan), index=c.index)
    lo = (sig > 0).astype(float).where(keep == 1).ffill().fillna(0)
    ls = np.sign(sig).where(keep == 1).ffill().fillna(0)
    out["TSMOM"] = run_pos(d.assign(f=0.0), lo)            # long only can be held as spot: no funding
    out["TSMOM-LS"] = run_pos(d, ls)
    vol = c.pct_change().rolling(30).std() * np.sqrt(365)
    out["TSMOM-VT"] = run_pos(d, (lo * (0.5 / vol).clip(upper=2.0)).fillna(0))
    out["MA"] = run_pos(d.assign(f=0.0), (c.rolling(5).mean() > c.rolling(100).mean()).astype(float))
    out["CARRY"] = d.f.copy(); out["CARRY"].iloc[0] -= 4 * FEE               # earn funding as the short leg; enter once
    return out


def stats(r):
    r = r.dropna(); eq = (1 + r).cumprod(); yrs = len(r) / 365
    cagr = eq.iloc[-1] ** (1 / yrs) - 1; vol = r.std() * np.sqrt(365); dd = (eq / eq.cummax() - 1).min()
    return dict(year_ret=100 * cagr, vol=100 * vol, sharpe=r.mean() * 365 / vol if vol else np.nan, deepest=100 * dd,
                calmar=cagr / -dd if dd < 0 else np.nan)


D = {s: daily(s) for s in ("BTCUSDT", "ETHUSDT")}
M = {s: methods(D[s]) for s in D}
R = {m: 0.5 * M["BTCUSDT"][m] + 0.5 * M["ETHUSDT"][m] for m in M["BTCUSDT"]}
PS = [arena.prepare(s, live=True) for s in arena.COINS]
paper = arena.simulate(PS, arena.METHODS, T0.timestamp(), int(PS[0]["t"][-1]) + 3600, daily=True, min_rank=3, filt=ch.f2)
cv = pd.Series({pd.to_datetime(t, unit="s").floor("D"): e for t, e in paper["curve"]}); R["OURS"] = cv.pct_change().fillna(0)
rows = []
for m, r in R.items():
    for per, a, b in (("2020-23", T0, CUT), ("2024-26", CUT, pd.Timestamp("2026-12-01"))):
        rows.append(dict(method=m, per=per, **stats(r[(r.index >= a) & (r.index < b)])))
X = pd.DataFrame(rows).round(2); pd.set_option("display.width", 200); print(X.to_string(index=False))
o = X[X.method == "OURS"].set_index("per")
for m in R:
    if m == "OURS": continue
    t = X[X.method == m].set_index("per")
    ok = all(t.loc[p, "sharpe"] > o.loc[p, "sharpe"] and t.loc[p, "deepest"] >= o.loc[p, "deepest"] for p in ("2020-23", "2024-26"))
    print(f"{m}: {'BETTER THAN OURS' if ok else 'not better'}")
# ours scaled to the same volatility as buy and hold, to compare returns at equal risk
for per, a, b in (("2020-23", T0, CUT), ("2024-26", CUT, pd.Timestamp("2026-12-01"))):
    ro = R["OURS"][(R["OURS"].index >= a) & (R["OURS"].index < b)]; rb = R["B&H"][(R["B&H"].index >= a) & (R["B&H"].index < b)]
    k = rb.std() / ro.std(); s = stats(ro * k)
    print(f"OURS at buy-and-hold volatility ({k:.1f}x the size) {per}: yearly {s['year_ret']:.0f}%, deepest {s['deepest']:.0f}%")
