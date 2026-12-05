"""Does Hyperliquid positioning track Binance? (agreed with Wahyu in Nov 2026, run 5 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS (5 Dec 2026):
Hyperliquid (data/hyperliquid/summary, hourly since mid Nov 2026): long share by size of all tracked accounts, of the
big accounts ($1M+), of the small-account sample, and the share of tracked ACCOUNTS that are long (nL / (nL + nS)).
Binance: crowd (accounts long per short, as a long share) and top traders (position size, as a long share; the archive
runs about a day behind, so fewer hours), and Binance funding.
Compared on CHANGES (levels can differ for good reasons): hourly changes and daily (24 h, non-overlapping) changes.
Verdict, per coin: Hyperliquid can stand in for Binance only if at least one Hyperliquid measure has a daily-change
correlation of 0.6 or more with the Binance crowd or top traders AND the same direction of change on 70%+ of days.
Otherwise it stays a standalone Hyperliquid panel. With about three weeks of data (around 20 daily changes) this is a
first read; a correlation needs to be clearly high to count.
    python research/hl_proxy_test.py
"""
import glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402
ROOT = arena.ROOT


def hl(coin):
    d = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(os.path.join(ROOT, "data/hyperliquid/summary/*.csv")))])
    d = d[d.coin == coin].copy(); d["t"] = d.t // 3600 * 3600; d = d.drop_duplicates("t", keep="last").set_index("t").sort_index()
    out = pd.DataFrame(index=d.index)
    out["HL all (size)"] = d.szL / (d.szL + d.szS)
    out["HL big (size)"] = d.big_szL / (d.big_szL + d.big_szS)
    out["HL small sample (size)"] = d.sm_szL / (d.sm_szL + d.sm_szS)
    out["HL accounts long"] = d.nL / (d.nL + d.nS)
    return out


def binance(sym):
    h = arena.load_live(sym).set_index("t")
    out = pd.DataFrame(index=h.index)
    out["Binance crowd"] = h.acc_lsr / (1 + h.acc_lsr); out["Binance top traders"] = h.top_lsr / (1 + h.top_lsr)
    fs = sorted(glob.glob(os.path.join(ROOT, f"data/markets/funding/1hour/{sym}_binance_20*.csv")))
    if fs:
        f = pd.concat([pd.read_csv(x) for x in fs]).drop_duplicates("t").set_index("t").c
        out["Binance funding"] = f.reindex(out.index)
    return out


def main():
    for sym in ("BTCUSDT", "ETHUSDT"):
        H, B = hl(sym[:3]), binance(sym); J = H.join(B, how="inner")
        print(f"\n===== {sym[:3]}: {len(J)} common hours, {pd.to_datetime(J.index.min(), unit='s'):%d %b} to {pd.to_datetime(J.index.max(), unit='s'):%d %b %H:%M} UTC")
        best = 0; agree_best = 0
        for lab, step in (("hourly", 1), ("daily", 24)):
            X = J.iloc[::step].diff().dropna(how="all")
            print(f"  {lab} changes:")
            for hc in H.columns:
                parts = []
                for bc in [c for c in B.columns if c in J]:
                    p = X[[hc, bc]].dropna()
                    if len(p) < 8: parts.append(f"{bc}: n={len(p)}"); continue
                    c = p[hc].corr(p[bc]); a = (np.sign(p[hc]) == np.sign(p[bc])).mean()
                    parts.append(f"{bc}: corr {c:+.2f}, same direction {100 * a:.0f}% (n={len(p)})")
                    if lab == "daily" and bc != "Binance funding" and c > best: best, agree_best = c, a
                print(f"    {hc:<24}" + " | ".join(parts))
        ok = best >= 0.6 and agree_best >= 0.7
        print(f"  VERDICT {sym[:3]}: best daily correlation with Binance crowd/top traders {best:+.2f} (same direction {100 * agree_best:.0f}%) -> "
              + ("usable as a Binance proxy" if ok else "NOT a Binance proxy: keep as a standalone Hyperliquid panel"))


if __name__ == "__main__":
    main()
