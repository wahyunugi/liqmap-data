"""Can the crowd-and-liquidation table be traded hour by hour? (Wahyu, 6 Dec 2026: "what if the sign shows at 7pm and the
move comes at 9pm?"). Research only.

RULES WRITTEN BEFORE THE RESULTS (6 Dec 2026).
Data: hourly Binance futures, BTC and ETH, Sep 2020 to Dec 2026; periods 2020-2023 and 2024-2026. Liquidation side from
the hourly version of the website model (research/money_map.py, 24-hour window): Lb = long levels within 2% below,
Sa = short levels within 2% above; "more shorts above" when Sa > Lb by more than 5% of Lb + Sa, "more longs below" the
reverse. Crowd = Binance accounts long per short. BM = 3 x normal 6-hour swing.
Checked at every hour close; one trade at a time per coin and rule (no new entry while one is open).
  E1 SHORT: crowd above 2.5 AND more shorts above (the table cell that went up first only 15%, 8 of 53).
  E2 LONG:  crowd under 1.5 AND more longs below (the cell that went up first 70%, 73 of 105).
  Trade: entry at the hour close, stop 1 BM against, take profit 1 BM in favour, otherwise exit after 24 hours at the
  close. Costs 0.08% of the position per round trip. Result in R (1R = the stop distance).
  Also shown, same trade, crowd condition only (no liquidation side): does the model's side add anything?
Bar (trade method, STANDARDS S3): average result above 0 in BOTH periods with at least 30 trades each, for BTC; ETH
reported too. If it passes it can become an any-hour ENTER alert; if not, it stays out.
    python research/hourly_entry_test.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, money_map as mm  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp(); FEE = 0.0008


def trades(h, cond, d):
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values; bm = h.bm.values; out = []; k = 0; n = len(C)
    while k < n - 25:
        if not cond[k] or bm[k] != bm[k] or t[k] < START: k += 1; continue
        e = C[k]; st = e * (1 - d * bm[k]); tp = e * (1 + d * bm[k]); R = None; j = k
        for j in range(k + 1, k + 25):
            hit_st = (H[j] >= st) if d < 0 else (L[j] <= st); hit_tp = (L[j] <= tp) if d < 0 else (H[j] >= tp)
            if hit_st: R = -1.0; break
            if hit_tp: R = 1.0; break
        if R is None: R = d * (C[j] / e - 1) / bm[k]
        R -= FEE / bm[k]
        out.append(dict(t=t[k], per="2024-26" if t[k] >= CUT else "2020-23", R=R)); k = j + 1
    return pd.DataFrame(out)


def show(lab, T):
    s = " | ".join(f"{p}: {len(g)} trades, won {100 * (g.R > 0).mean():.0f}%, avg {g.R.mean():+.2f}R" for p, g in T.groupby("per")) if len(T) else "no trades"
    print(f"  {lab}: {s}")


for sym in ("BTCUSDT", "ETHUSDT"):
    h = arena.load(sym).reset_index(drop=True)
    h["Lb"], h["Sa"] = mm.sides(h, 24, 0.02)
    h["bm"] = 3 * h.close.pct_change().rolling(720).std() * np.sqrt(6)
    tot = h.Lb + h.Sa; side = np.where(tot <= 0, 0, np.where((h.Sa - h.Lb) / tot > 0.05, 1, np.where((h.Lb - h.Sa) / tot > 0.05, -1, 0)))
    a = h.acc_lsr.values
    print(f"\n{sym[:3]}")
    show("E1 short: crowd > 2.5 and more shorts above", trades(h, (a > 2.5) & (side == 1), -1))
    show("   same, crowd > 2.5 only", trades(h, a > 2.5, -1))
    show("E2 long: crowd < 1.5 and more longs below", trades(h, (a < 1.5) & (side == -1), 1))
    show("   same, crowd < 1.5 only", trades(h, a < 1.5, 1))
