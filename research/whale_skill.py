"""Which Hyperliquid big accounts make the best BTC / ETH decisions? (Wahyu, 1 Dec 2026). Research only, not a principle.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN.
Decisions = position changes of $5M or more recorded by collector/hyperliquid.py (data/hyperliquid/whales/events_*.csv),
BTC and ETH, from 14 Nov 2026. Each event: account, size before (sz0) and after (sz1), price at detection (mark).
  change   = sz1 - sz0 in coins (positive = bought, negative = sold, includes opening, adding, cutting, closing, flipping)
  forward  = Binance 5-minute close h hours after detection (our data), h = 4, 24, 72
  right    = the price moved the way of the change (bought before a rise, sold before a fall)
  gain     = change x (forward - mark) in dollars, before fees and funding (what the decision was worth)
Events are detected hourly, so the real trade happened up to an hour before the detection price.
Per account: decisions, share right at 24h, dollar gain at 24h and 72h, and a binomial p-value for the share right
against a coin flip. Luck check: split the events at the middle date; for accounts with 3 or more decisions in both
halves, rank correlation (Spearman) of share right at 24h between the halves. Near zero = no detectable skill yet.
    python research/whale_skill.py
"""
import glob, os, sys
import numpy as np, pandas as pd
from math import comb
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

H = (4, 24, 72)


def pval(k, n):
    """one-sided binomial: chance of k or more right out of n by coin flip"""
    return sum(comb(n, i) for i in range(k, n + 1)) / 2 ** n


def main():
    ev = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(arena.ROOT, "data/hyperliquid/whales/events_*.csv")))])
    ev = ev[ev.coin.isin(["BTC", "ETH"])].copy(); ev["chg"] = ev.sz1 - ev.sz0
    out = []
    for c in ("BTC", "ETH"):
        o = arena.five("ohlcv", c + "USDT")[["t", "c"]].sort_values("t"); tt, cc = o.t.values, o.c.values
        e = ev[ev.coin == c].copy()
        for h in H:
            idx = np.searchsorted(tt, e.t.values + h * 3600)
            ok = idx < len(tt)
            fw = np.where(ok, cc[np.minimum(idx, len(cc) - 1)], np.nan)
            fw[~ok | (tt[np.minimum(idx, len(tt) - 1)] < e.t.values + h * 3600 - 600)] = np.nan
            e[f"f{h}"] = fw
            e[f"right{h}"] = np.where(np.isnan(fw), np.nan, (np.sign(e.chg) * (fw - e.mark) > 0).astype(float))
            e[f"gain{h}"] = e.chg * (fw - e.mark)
        out.append(e)
    E = pd.concat(out); E["usd"] = (E.chg.abs() * E.mark) / 1e6
    print(f"{len(E)} decisions by {E.addr.nunique()} accounts, {pd.to_datetime(E.t.min() + 7 * 3600, unit='s'):%d %b} to "
          f"{pd.to_datetime(E.t.max() + 7 * 3600, unit='s'):%d %b %H:%M} WIB; kinds {E.kind.value_counts().to_dict()}")
    for h in H:
        x = E.dropna(subset=[f"right{h}"])
        print(f"  all decisions, {h:2d}h: n={len(x)} right {100 * x[f'right{h}'].mean():.1f}%  total gain ${x[f'gain{h}'].sum() / 1e6:+.1f}M")
    x = E.dropna(subset=["right24"])
    g = x.groupby("addr").agg(n=("right24", "size"), right=("right24", "sum"), gain24=("gain24", "sum"),
                              gain72=("gain72", lambda s: s.sum(min_count=1)), coins=("coin", lambda s: "/".join(sorted(set(s)))),
                              size_m=("usd", "sum"), av=("av", "last"))
    g["share"] = g.right / g.n; g["p"] = [pval(int(k), int(n)) for k, n in zip(g.right, g.n)]
    print(f"\naccounts with 5+ scored decisions: {(g.n >= 5).sum()} of {len(g)}")
    top = g[g.n >= 5].sort_values(["share", "gain24"], ascending=False)
    cols = ["coins", "n", "share", "p", "gain24", "gain72", "size_m", "av"]
    fmt = top[cols].copy(); fmt["share"] = (100 * fmt.share).round(0); fmt["p"] = fmt.p.round(3)
    fmt["gain24"] = (fmt.gain24 / 1e6).round(2); fmt["gain72"] = (fmt.gain72 / 1e6).round(2); fmt["size_m"] = fmt.size_m.round(0)
    fmt["av"] = (fmt.av / 1e6).round(1); fmt.index = [a[:6] + ".." + a[-4:] for a in fmt.index]
    print("best and worst (share right at 24h, then gain):"); print(fmt.head(10).to_string()); print("..."); print(fmt.tail(5).to_string())
    print("by 24h dollar gain:"); print(fmt.sort_values("gain24", ascending=False).head(8).to_string())
    m = 20  # multiple-testing guide: how many accounts would pass p < 0.05 by luck alone
    print(f"\naccounts with p < 0.05: {(g[g.n >= 5].p < .05).sum()} (about {0.05 * (g.n >= 5).sum():.1f} expected by luck alone)")
    mid = x.t.min() + (x.t.max() - x.t.min()) / 2
    a = x[x.t < mid].groupby("addr").right24.agg(["size", "mean"]); b = x[x.t >= mid].groupby("addr").right24.agg(["size", "mean"])
    j = a.join(b, lsuffix="1", rsuffix="2", how="inner"); j = j[(j.size1 >= 3) & (j.size2 >= 3)]
    rho = j["mean1"].rank().corr(j["mean2"].rank()) if len(j) > 2 else np.nan
    print(f"luck check: accounts with 3+ decisions in both halves = {len(j)}; rank correlation of share right, first vs second half = {rho:.2f}")
    E.to_csv(os.path.join(arena.ROOT, "research/results/whale_skill_events.csv"), index=False)
    g.to_csv(os.path.join(arena.ROOT, "research/results/whale_skill_accounts.csv"))


if __name__ == "__main__":
    main()
