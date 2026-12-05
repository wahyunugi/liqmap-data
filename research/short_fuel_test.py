"""Do fresh shorts become fuel for a squeeze? (Wahyu, 5 Dec 2026: "money logic: new shorts = fuel above"). Research only.

RULES WRITTEN BEFORE THE RESULTS (5 Dec 2026). Binance futures hourly, BTC and ETH, 2021-2023 vs 2024-Nov 2026.
Net shorts added per hour (the market-update estimate on hourly bars): open interest up while aggressive selling >
buying = shorts opened (size = rise in open interest); open interest down while buying > selling = shorts closed.
Summed over 24 h and divided by open interest = share of positions that are new shorts.
Top fifth (most new shorts) -> the first move of 1 BM (3 x normal 6-hour swing) within 24 h is UP (squeeze)?
Useful if 65%+ in both periods AND 10+ points above the period's base. Also shown inside crowd bands (<2, 2-2.5, 2.5+).
    python research/short_fuel_test.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

for sym in ("BTCUSDT", "ETHUSDT"):
    h = arena.load_live(sym).reset_index(drop=True)
    d = h.oi.diff(); net = 2 * h.taker_buy - h.vol
    so = np.where((d > 0) & (net < 0), d, 0.0) - np.where((d < 0) & (net > 0), -d, 0.0)
    h["ns"] = pd.Series(so).rolling(24).sum() / h.oi
    s1 = h.close.pct_change().rolling(720).std(); bm = (3 * s1 * np.sqrt(6)).values
    C, H, L = h.close.values, h.high.values, h.low.values; first = np.full(len(h), np.nan)
    for k in range(720, len(h) - 25):
        if bm[k] != bm[k]: continue
        for q in range(k + 1, k + 25):
            if H[q] >= C[k] * (1 + bm[k]): first[k] = 1; break
            if L[q] <= C[k] * (1 - bm[k]): first[k] = -1; break
    h["first"] = first; h = h[(h.t >= pd.Timestamp("2021-01-01").timestamp()) & h["first"].notna() & h.ns.notna()]
    h["per"] = np.where(h.t < pd.Timestamp("2024-01-01").timestamp(), "2021-23", "2024-26")
    print(f"\n{sym[:3]}")
    for per in ("2021-23", "2024-26"):
        g = h[h.per == per]; top = g[g.ns >= g.ns.quantile(0.8)]
        line = f"  {per}: base up first {100 * (g['first'] == 1).mean():.0f}% (n={len(g)}); most new shorts (top fifth) up first {100 * (top['first'] == 1).mean():.0f}% (n={len(top)})"
        for lab, m in (("<2", g.acc_lsr < 2), ("2-2.5", (g.acc_lsr >= 2) & (g.acc_lsr < 2.5)), ("2.5+", g.acc_lsr >= 2.5)):
            gb = g[m]; tb = gb[gb.ns >= g.ns.quantile(0.8)]
            if len(gb): line += f" | crowd {lab}: base {100 * (gb['first'] == 1).mean():.0f}% vs top {100 * (tb['first'] == 1).mean():.0f}% (n={len(tb)})"
        print(line)
