"""Wahyu's "money" hypothesis and what separates a lasting support low from a small bounce (3 Dec 2026). Research only.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN (3 Dec 2026, after looking only at the four BTC lows of 29 May, 6 Jun,
15 Nov and 21 Nov 2026, which is where the candidate features in part A come from; part A is therefore a check of ideas
taken from 4 examples on all the other examples, not a discovery).

Data: hourly Binance futures, open interest and crowd (Binance accounts long per short) from Sep 2020. Money map =
research/money_map.py (the website liquidation model on hourly candles, 24-hour window): Lb = $ of long liquidation
levels within 5% below price, Sa = $ of short levels within 5% above. sw = normal weekly swing, BM (big move) =
3 x normal 6-hour swing = 3 x std(hourly returns, 720 h) x sqrt(6). Periods: Sep 2020 to 2023 and 2024 to Nov 2026.
Quality bar (as always): a state is one-sided only if its rate is at least 65% in BOTH periods with at least 10 cases in
each, and clearly different from the base rate; otherwise "no edge".

PART A. Support lows (the event set of research/support_zones.py: a big fall, then support FORMED = first bounce of one
sw from the lowest low; HOLD/BREAK as defined there). Features measured at the formation hour (known then):
  G1 capitulation volume: the biggest single hour between the event and formation is at least 12x the normal hourly
     volume (6 Jun 15.6x and 21 Nov 14.5x held; 15 Nov 10.1x and 29 May 5.0x broke)            expected: hold
  G2 crowd flushed after the low: crowd at formation lower than crowd at the low hour (both strong lows: crowd fell
     after the low; both weak lows: it barely moved)                                           expected: hold
  G3 dry below: money map at formation has Lb <= 0.5 x Sa (few longs left to liquidate below)   expected: hold
  Hold rate for each feature present vs absent, both periods, BTC and ETH and all 8 coins.

PART B. The money logic, checked once a day at 00:00 UTC on BTC and ETH (absolute crowd levels, as the risk panel);
all 8 coins pooled as a second look. Outcomes: FIRST = which comes first within 72 hours, a move of +1 BM or -1 BM
from the check price (none = sideways); R14 = return over the next 14 days.
  S1 MONEY BELOW:   Lb >= 1.5 x Sa and crowd >= 2              -> down first (price goes to the bigger pile)
  S2 DRY BELOW, CROWD LONG: Lb <= 0.5 x Sa and crowd >= 2.5    -> sideways first 72 h (no BM either way), crowd rises
                                                                  during those 72 h, then R14 < 0
  S3 SQUEEZED:      crowd < 1.5 and Sa >= Lb                   -> up first
  S4 CROWD LONG, MONEY ABOVE: crowd >= 2.5 and Sa >= 1.5 x Lb  -> up first (to build more longs), crowd higher after
                                                                  the up move, then R14 < 0 (bigger drop later)
  Reported for each state: cases, % down first, % up first, % sideways, and for S2/S4 the follow-through parts; base =
  all checks of the same coin and period.
    python research/money_logic.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, money_map as mm, support_zones as sz  # noqa: E402

CUT = pd.Timestamp("2024-01-01").timestamp()
START = pd.Timestamp("2020-09-02").timestamp()


def prep(sym):
    h = arena.load(sym).reset_index(drop=True)
    Lb, Sa = mm.sides(h, 24, 0.05)
    h["Lb"], h["Sa"] = Lb, Sa
    r = h.close.pct_change().rolling(720).std()
    h["sw"] = r * np.sqrt(168); h["bm"] = 3 * r * np.sqrt(6)
    h["hx"] = h.vol / h.vol.rolling(720, min_periods=360).median()
    return h


def part_a(sym, h):
    ev = sz.events(sym); ev = ev[ev.t >= START].dropna(subset=["kf"])
    ix = {int(t): i for i, t in enumerate(h.t.values)}; rows = []
    for _, r in ev.iterrows():
        i = ix.get(int(r.t)); kf = i + int(r.kf)
        k_low = i + int(np.argmin(h.low.values[i:kf + 1]))
        g1 = h.hx.values[i:kf + 1].max() >= 12
        g2 = h.acc_lsr.values[kf] < h.acc_lsr.values[k_low]
        g3 = h.Lb.values[kf] <= 0.5 * h.Sa.values[kf]
        rows.append(dict(coin=sym[:3], t=r.t, per="2024-26" if r.t >= CUT else "2020-23", out=r.out, G1=g1, G2=g2, G3=g3))
    return rows


def part_b(sym, h):
    C, H, L, t, acc = h.close.values, h.high.values, h.low.values, h.t.values, h.acc_lsr.values
    n = len(C); rows = []
    for i in range(n):
        if t[i] % 86400 or t[i] < START or i + 24 * 14 >= n: continue
        lb, sa, a, b = h.Lb.values[i], h.Sa.values[i], acc[i], h.bm.values[i]
        if not (lb == lb and a == a and b == b): continue
        up, dn = C[i] * (1 + b), C[i] * (1 - b); first, k = "side", None
        for q in range(i + 1, i + 73):
            hu, hd = H[q] >= up, L[q] <= dn
            if hu and hd: first = "both"; k = q; break
            if hu: first = "up"; k = q; break
            if hd: first = "down"; k = q; break
        s = []
        if lb >= 1.5 * sa and a >= 2: s.append("S1")
        if lb <= 0.5 * sa and a >= 2.5: s.append("S2")
        if a < 1.5 and sa >= lb: s.append("S3")
        if a >= 2.5 and sa >= 1.5 * lb: s.append("S4")
        rows.append(dict(coin=sym[:3], t=t[i], per="2024-26" if t[i] >= CUT else "2020-23", first=first, states=s,
                         r14=C[i + 336] / C[i] - 1, crowd_up72=acc[i + 72] > a if acc[i + 72] == acc[i + 72] else np.nan,
                         crowd_up_after=(acc[k] > a) if k is not None and acc[k] == acc[k] else np.nan,
                         r14_after=(C[min(k + 336, n - 1)] / C[i] - 1) if k is not None else np.nan))
    return rows


def pct(x): return f"{100 * np.asarray(x, dtype=float).mean():.0f}%" if len(x) else "-"


def show_b(B, label):
    print(f"\n=== PART B: {label} (daily checks; % of checks) ===")
    print(f"{'state':<10}{'period':<9}{'cases':>6}{'down 1st':>10}{'up 1st':>8}{'sideways':>10}{'R14<0':>7}   extra")
    for st in ("base", "S1", "S2", "S3", "S4"):
        for per in ("2020-23", "2024-26"):
            g = B[B.per == per] if st == "base" else B[(B.per == per) & B.states.apply(lambda s: st in s)]
            if not len(g): print(f"{st:<10}{per:<9}{0:>6}"); continue
            extra = ""
            if st == "S2":
                sd = g[g.first == "side"]
                extra = f"of sideways: crowd up in 72h {pct(sd.crowd_up72.dropna())}, then R14<0 {pct(sd.r14 < 0)} (n={len(sd)})"
            if st == "S4":
                u = g[g.first == "up"]
                extra = f"of up-first: crowd higher at the top {pct(u.crowd_up_after.dropna())}, R14 from check <0 {pct(u.r14 < 0)} (n={len(u)})"
            print(f"{st:<10}{per:<9}{len(g):>6}{pct(g['first'] == 'down'):>10}{pct(g['first'] == 'up'):>8}"
                  f"{pct(g['first'] == 'side'):>10}{pct(g.r14 < 0):>7}   {extra}")


def main():
    A, B = [], []
    for sym in sz.COINS:
        h = prep(sym); A += part_a(sym, h)
        if sym in ("BTCUSDT", "ETHUSDT") or True: B += part_b(sym, h)
        print(f"{sym} done", file=sys.stderr)
    A, B = pd.DataFrame(A), pd.DataFrame(B)
    A = A[A.out != "none"]
    print("=== PART A: hold rate of formed support lows (hold / (hold + break)) ===")
    for lab, g0 in (("BTC+ETH", A[A.coin.isin(["BTC", "ETH"])]), ("8 coins", A)):
        for f in ("G1", "G2", "G3"):
            line = f"{lab:<8}{f}: "
            for per in ("2020-23", "2024-26"):
                g = g0[g0.per == per]; y, nn = g[g[f]], g[~g[f]]
                line += f"{per} present {pct(y.out == 'hold')} (n={len(y)}) vs absent {pct(nn.out == 'hold')} (n={len(nn)}) | "
            print(line)
        for per in ("2020-23", "2024-26"):
            g = g0[g0.per == per]; k = g.G1.astype(int) + g.G2.astype(int) + g.G3.astype(int)
            print(f"{lab:<8}count of G1-G3 {per}: " + ", ".join(f"{c}: {pct(g[k == c].out == 'hold')} (n={(k == c).sum()})" for c in range(4)))
    A.to_csv(os.path.join(os.path.dirname(__file__), "money_logic_partA.csv"), index=False)
    show_b(B[B.coin == "BTC"], "BTC"); show_b(B[B.coin == "ETH"], "ETH"); show_b(B, "8 coins pooled")


if __name__ == "__main__":
    main()
