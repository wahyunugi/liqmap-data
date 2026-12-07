"""Calibration check: did the real major lows of the past meet our support rules? (Wahyu, 7 Dec 2026). Research only.

Question: "in all previous low cycles, does the low meet your requirements, or is it not calibrated well enough?"
RULES WRITTEN BEFORE THE RESULTS (7 Dec 2026):
MAJOR LOW (chosen without our rules): a daily low that is the lowest daily low from 60 days before to 60 days after,
and is followed by a rise of 30% or more within 90 days. BTC and ETH, Sep 2020 (crowd data) to Nov 2026.
For each major low, our rules (research/support_zones.py, principles 43 to 45) are checked as they would have run live:
  1 DETECTED: a support event (new 20-day low, 24 h volume 2x normal, price under the 200-day average) within the 10
    days before the low, whose support FORMED at a low within 1% of the major low.
  2 COST OF WAITING: hours from the low to formation, and how far above the low price was at formation.
  3 FLAGS (principle 43): crowd 2.5+ at formation, open interest up since the event, crowd up since the event.
  4 CROWD THINNED (principle 44): crowd at formation lower than at the hour of the low; and under 2.5.
  5 VERDICT our rules would have given: STRONG = 0 flags and crowd thinned; MEDIUM = crowd thinned but 1+ flags;
    WEAK = crowd not thinned (or missing).
Calibration is good if most major lows are DETECTED and rated STRONG or MEDIUM; poor if many are missed or rated WEAK.
This checks one side only (real bottoms); how often supports that looked strong still broke is in principles 43 to 45.
    python research/cycle_lows_check.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, support_zones as sz  # noqa: E402


def major_lows(h):
    d = h.assign(day=pd.to_datetime(h.t, unit="s").dt.floor("D")).groupby("day").agg(low=("low", "min"), high=("high", "max"))
    out = []
    for i in range(60, len(d) - 1):
        lo = d.low.iloc[i]
        if lo > d.low.iloc[max(0, i - 60):i + 61].min(): continue
        up = d.high.iloc[i + 1:i + 91].max() / lo - 1
        if up >= 0.30: out.append((d.index[i], lo, up))
    return out


for sym in ("BTCUSDT", "ETHUSDT"):
    h = arena.load_live(sym).reset_index(drop=True); h = h[h.t >= pd.Timestamp("2020-09-01").timestamp()].reset_index(drop=True)
    ix = {int(t): i for i, t in enumerate(h.t.values)}
    ev = sz.events(sym).dropna(subset=["kf"])
    print(f"\n===== {sym[:3]}")
    print(f"{'major low':<22}{'rise 90d':>9}  {'detected':<9}{'formed':<17}{'hrs':>5}{'above low':>10}  flags  crowd low->form  verdict")
    rows = []
    for day, lo, up in major_lows(h):
        w = h[(h.t >= day.timestamp()) & (h.t < day.timestamp() + 86400)]; k_low = w.low.idxmin(); t_low = int(h.t[k_low])
        e = ev[(ev.t <= t_low) & (ev.t >= t_low - 10 * 86400) & ((ev.L / lo - 1).abs() <= 0.01)]
        a_low = h.acc_lsr[k_low]
        if e.empty:
            print(f"{day:%Y-%m-%d} {lo:>12,.1f}{100 * up:>8.0f}%  NO"); rows.append(dict(det=False)); continue
        r = e.iloc[0]; i0 = ix[int(r.t)]; kf = i0 + int(r.kf); tf = int(h.t[kf])
        flags = int((r.acc_f >= 2.5) if r.acc_f == r.acc_f else 0) + int(r.oi_f > r.oi_e if r.oi_e == r.oi_e else 0) \
            + int(r.acc_f > r.acc_e if r.acc_e == r.acc_e else 0)
        thin = (r.acc_f < a_low) if (r.acc_f == r.acc_f and a_low == a_low) else None
        verdict = "STRONG" if (thin and flags == 0) else "MEDIUM" if thin else "WEAK"
        rows.append(dict(det=True, verdict=verdict, hrs=(tf - t_low) / 3600, above=r.P / lo - 1 if False else h.close[kf] / lo - 1, out=r.out))
        print(f"{day:%Y-%m-%d} {lo:>12,.1f}{100 * up:>8.0f}%  yes      {pd.to_datetime(tf + 7 * 3600, unit='s'):%Y-%m-%d %H:%M}"
              f"{(tf - t_low) / 3600:>5.0f}{100 * (h.close[kf] / lo - 1):>9.1f}%  {flags:>5}  {a_low:.2f} -> {r.acc_f:.2f}"
              f"{' (<2.5)' if r.acc_f < 2.5 else '       '}  {verdict}   [rule outcome: {r.out}]")
    R = pd.DataFrame(rows)
    if len(R):
        det = R[R.det]
        print(f"  detected {len(det)} of {len(R)} major lows; " + ", ".join(f"{v} {int((det.verdict == v).sum())}" for v in ("STRONG", "MEDIUM", "WEAK"))
              + (f"; median wait {det.hrs.median():.0f} h, price {100 * det.above.median():.1f}% above the low at formation" if len(det) else ""))
