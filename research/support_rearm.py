"""Support tracking that re-arms after a break (Wahyu, 7 Dec 2026). Research only.

Why: research/cycle_lows_check.py showed that our support rules caught only 3 of 9 BTC and 3 of 10 ETH major lows.
Diagnosis (same day): the detector starts once at the beginning of a fall, the first support usually forms early at a
higher low and BREAKS, and the real bottom comes days later while the detector is locked out (7 days) or the volume rule
(2x) is not met again. The rules look at the FIRST bounce, not the final low.
RULES WRITTEN BEFORE THE RESULTS (7 Dec 2026):
  Start: the same event as research/support_zones.py (new 20-day low, 24 h volume 2x normal, price under the 200-day
  average, at least 7 days after the previous start, unless a support is still being tracked).
  Track: running low; FORMED when price bounces one weekly swing sw (fixed at the start) from the running low within
  10 days; then HOLD if price rises half a swing above the bounce top, BREAK if an hourly close is 1% below the low.
  RE-ARM: after a BREAK, tracking restarts at once from that hour (new running low, new sw, new 10-day window), with no
  volume rule and no lockout. Generation 1 = first support of a fall, 2+ = after one or more breaks.
  Measured on every formed support: crowd (accounts long per short) at the hour of the low, at formation.
  T1 CALIBRATION: share of the major lows of research/cycle_lows_check.py (same definition) whose low is within 1% of a
     formed support low. Better calibrated if 2 of 3 or more are caught (old rules: 3 of 9 BTC, 3 of 10 ETH).
  T2 THE PRINCIPLES STILL HOLD: on all formed supports with an outcome (8 coins), crowd at formation lower than at the low
     -> held 65%+ in both periods (2020-23, 2024-26); lower and under 2.5 -> higher still; not lower -> about a coin flip.
     Shown for generation 1 and generation 2+ separately.
    python research/support_rearm.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402
CUT = pd.Timestamp("2024-01-01").timestamp(); START = pd.Timestamp("2020-09-02").timestamp()


def supports(sym, live=False):
    h = (arena.load_live(sym) if live else arena.load(sym)).reset_index(drop=True)
    H, L, C, t, A, OI = h.high.values, h.low.values, h.close.values, h.t.values, h.acc_lsr.values, h.oi.values; n = len(C)
    sw = pd.Series(C).pct_change().rolling(720).std().values * np.sqrt(168)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    pl = pd.Series(L).rolling(480).min().shift(1).values
    ma = pd.Series(C).rolling(24 * 200, min_periods=24 * 150).mean().values
    out = []; last = -10**9; i = 24 * 180
    while i < n - 1:
        if not (L[i] < pl[i] and volr[i] >= 2 and sw[i] == sw[i] and C[i] < ma[i]) or i - last < 168: i += 1; continue
        last = i; gen = 1; start = i
        while True:                                   # track one support; re-arm after a break
            s = sw[start]; lowr, kl, pk, kf = L[start], start, H[start], None
            for q in range(start + 1, min(start + 240, n)):
                if L[q] < lowr: lowr, kl, pk = L[q], q, H[q]
                else: pk = max(pk, H[q])
                if pk / lowr - 1 >= s: kf = q; break
            if kf is None: i = start + 1; break
            res, ko = "none", None
            for q in range(kf + 1, min(kf + 720, n)):
                if C[q] < lowr * 0.99: res, ko = "break", q; break
                if H[q] > pk * (1 + 0.5 * s): res, ko = "hold", q; break
            out.append(dict(coin=sym[:3], gen=gen, t_low=t[kl], t_form=t[kf], L=lowr, P=pk, out=res, a_low=A[kl], a_form=A[kf]))
            if res == "break" and sw[ko] == sw[ko]: gen += 1; start = ko; continue
            i = (ko if ko else kf) + 1; break
    return pd.DataFrame(out), h


def major_lows(h):
    d = h.assign(day=pd.to_datetime(h.t, unit="s").dt.floor("D")).groupby("day").agg(low=("low", "min"), high=("high", "max"))
    return [(day, d.low.iloc[i]) for i, day in enumerate(d.index) if 60 <= i < len(d) - 1
            and d.low.iloc[i] <= d.low.iloc[max(0, i - 60):i + 61].min() and d.high.iloc[i + 1:i + 91].max() / d.low.iloc[i] - 1 >= 0.30]


def pc(g): return f"held {100 * (g.out == 'hold').mean():.0f}% (n={len(g)})" if len(g) else "-"


if __name__ == "__main__":
    allS = []
    for sym in sz.COINS:
        S, h = supports(sym, live=sym in ("BTCUSDT", "ETHUSDT")); S = S[S.t_low >= START]; allS.append(S)
        if sym in ("BTCUSDT", "ETHUSDT"):
            ml = [(d, lo) for d, lo in major_lows(h[h.t >= pd.Timestamp("2020-09-01").timestamp()]) ]
            hits = []
            for d, lo in ml:
                m = S[((S.L / lo - 1).abs() <= 0.01) & (S.t_low >= d.timestamp() - 86400) & (S.t_low < d.timestamp() + 2 * 86400)]
                hits.append(not m.empty)
                tag = "MISSED" if m.empty else f"caught: formed {pd.to_datetime(m.t_form.iloc[0] + 7 * 3600, unit='s'):%Y-%m-%d %H:%M} WIB, generation {m.gen.iloc[0]}, crowd {m.a_low.iloc[0]:.2f} -> {m.a_form.iloc[0]:.2f}, outcome {m.out.iloc[0]}"
                print(f"{sym[:3]} {d:%Y-%m-%d} {lo:>10,.1f}  {tag}")
            print(f"  T1 {sym[:3]}: caught {sum(hits)} of {len(hits)} major lows\n")
    A = pd.concat(allS); A = A[A.out != "none"].copy(); A["per"] = np.where(A.t_low >= CUT, "2024-26", "2020-23")
    A["thin"] = A.a_form < A.a_low; A["u25"] = A.a_form < 2.5
    print("T2 hold rates, 8 coins, all formed supports with an outcome")
    for lab, g0 in (("all generations", A), ("generation 1", A[A.gen == 1]), ("generation 2+ (after a break)", A[A.gen >= 2])):
        for per in ("2020-23", "2024-26"):
            g = g0[g0.per == per]
            print(f"  {lab:<30}{per}: crowd thinned {pc(g[g.thin])}; thinned and <2.5 {pc(g[g.thin & g.u25])}; not thinned {pc(g[~g.thin])}")
