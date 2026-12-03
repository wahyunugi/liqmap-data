"""Where does support form after a big fall, and does it hold or break? (Wahyu, 3 Dec 2026). Research only.

Wahyu's idea: after a major fall, predict the zone where support forms; once it has formed, judge with data whether it
will hold (then buy the zone) or break (then sell the next bounce top); trade only when the odds are clearly one-sided.

RULES WRITTEN BEFORE THE RESULTS WERE SEEN (3 Dec 2026). 8 coins, hourly, 2020 to Nov 2026. sw = normal weekly swing
(std of hourly returns over 720 hours x sqrt(168)), as in principles 22 to 27.
EVENT (a big fall): price breaks its 20-day low with 24-hour volume at least 2x normal, price below its 200-day average,
  events at least 7 days apart (the event set of principles 22 to 27).

A. WHERE: predictions made at the event hour for the lowest price of the next 10 days (the support low):
   A1 swing rule: event price x (1 - m x sw), m = median of (event price / later low - 1) / sw in 2020-2023
   A2 volume shelf: the 0.5%-wide price band with the most traded volume in the 90 days before, between 0.5 and 3 sw
      below the event price
   A3 old low: the lowest low of the 21 to 180 days before the event that lies below the event price (nearest one)
   Hit = the actual 10-day low lies within +/-0.5 sw of the prediction. Scored on 2024-2026 (A1 fitted on 2020-2023).
   WHEN: hours from the event to that 10-day low (median, middle half).

B. HOLD OR BREAK, judged when support has FORMED: the first hour after the event when price has bounced at least one sw
   from the lowest low so far (L = that low, P = highest high since L at that hour). Outcome within 30 days:
   BREAK = a close below L x 0.99 before price exceeds P x (1 + 0.5 sw); HOLD = the opposite; NONE = neither.
   Break flags, each written down with its expected direction before testing:
     F1 crowd (Binance accounts long per short) >= 2.5 at formation        (principles 20 and "stops at lows")
     F2 open interest higher at formation than at the event (new positions added, not flushed; Wahyu's "fuel")
     F3 crowd higher at formation than at the event (dip buyers piling in, as on 3 Dec 2026)
   flags = F1 + F2 + F3 (0 to 3). Break rate by flags, 2020-2023 and 2024-2026. A group counts as one-sided only if its
   break (or hold) rate is at least 65% in BOTH periods with at least 10 cases in each; otherwise it is "skip".

C. TRADES for the groups, fees 0.1% round trip, results in R (1R = amount lost if stopped), 30-day limit:
   LONG the zone (if hold): limit buy at L + 0.25 x (P - L) placed at formation, stop L x 0.99, target P.
   SHORT the next bounce top (if break): limit sell at P placed at formation (price must come back up to the first bounce
   top), stop P x (1 + 0.5 sw), target L x 0.99 - 0.5 sw x L (just through the support).
   Only fills within 10 days of formation count.
    python research/support_zones.py
"""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena  # noqa: E402

COINS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "LINKUSDT"]
CUT = pd.Timestamp("2024-01-01").timestamp()
FEE = 0.001


def trade(H, L, C, k0, entry, stop, tgt, side, fill_within=240, hold=720):
    """limit entry from hour k0+1; returns R or None if not filled"""
    n = len(C)
    for q in range(k0 + 1, min(k0 + 1 + fill_within, n)):
        if (side > 0 and L[q] <= entry) or (side < 0 and H[q] >= entry):
            risk = abs(entry - stop); fee = FEE * entry / risk
            for z in range(q, min(q + hold, n)):
                hit_stop = L[z] <= stop if side > 0 else H[z] >= stop
                hit_tgt = H[z] >= tgt if side > 0 else L[z] <= tgt
                if hit_stop: return -1 - fee
                if hit_tgt: return abs(tgt - entry) / risk - fee
            z = min(q + hold, n - 1)
            return side * (C[z] - entry) / risk - fee
    return None


def events(sym):
    h = arena.load(sym); H, L, C, t, V = h.high.values, h.low.values, h.close.values, h.t.values, h.vol.values
    n = len(C); sw = pd.Series(C).pct_change().rolling(720).std().values * np.sqrt(168)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    pl = pd.Series(L).rolling(480).min().shift(1).values
    ma = pd.Series(C).rolling(24 * 200, min_periods=24 * 150).mean().values
    acc, oi = h.acc_lsr.values, h.oi.values
    rows = []; last = -10**9
    for i in range(24 * 180, n - 24 * 40):
        if not (L[i] < pl[i] and volr[i] >= 2 and sw[i] == sw[i] and C[i] < ma[i]) or i - last < 168: continue
        last = i; e = C[i]; s = sw[i]
        low10 = L[i:i + 240].min(); k_low = i + int(np.argmin(L[i:i + 240]))
        # A2 volume shelf: 0.5% bands over the previous 90 days, between 0.5 and 3 sw below the event price
        lo_b, hi_b = e * (1 - 3 * s), e * (1 - 0.5 * s)
        w = slice(i - 24 * 90, i); mid = (H[w] + L[w]) / 2; vv = V[w]
        m = (mid >= lo_b) & (mid <= hi_b)
        shelf = np.nan
        if m.any():
            bins = np.floor(np.log(mid[m]) / np.log(1.005)); s_ = pd.Series(vv[m]).groupby(bins).sum()
            shelf = 1.005 ** (s_.idxmax() + 0.5)
        # A3 nearest old low below price (lows of 21 to 180 days before)
        old = L[i - 24 * 180:i - 24 * 21]; below = old[old < e]
        oldlow = below.max() if len(below) else np.nan
        # B: formation = first hour bounce from running low >= 1 sw (within 10 days)
        lowr, pk, kf = L[i], H[i], None
        for q in range(i + 1, min(i + 240, n)):
            if L[q] < lowr: lowr, pk = L[q], H[q]
            else: pk = max(pk, H[q])
            if pk / lowr - 1 >= s: kf = q; break
        r = dict(coin=sym[:3], t=t[i], e=e, sw=s, low10=low10, hours_to_low=k_low - i, shelf=shelf, oldlow=oldlow,
                 acc_e=acc[i], oi_e=oi[i])
        if kf is not None:
            Lf, Pf = lowr, pk; out = "none"
            for q in range(kf + 1, min(kf + 720, n)):
                if C[q] < Lf * 0.99: out = "break"; break
                if H[q] > Pf * (1 + 0.5 * s): out = "hold"; break
            long_r = trade(H, L, C, kf, Lf + 0.25 * (Pf - Lf), Lf * 0.99, Pf, +1)
            short_r = trade(H, L, C, kf, Pf, Pf * (1 + 0.5 * s), Lf * (0.99 - 0.5 * s), -1)
            r.update(kf=kf - i, L=Lf, P=Pf, out=out, acc_f=acc[kf], oi_f=oi[kf], long_r=long_r, short_r=short_r)
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    E = pd.concat([events(s) for s in COINS]).reset_index(drop=True)
    E["period"] = np.where(E.t < CUT, "2020-2023", "2024-2026")
    print(f"{len(E)} big-fall events (8 coins), {E.kf.notna().sum()} where support formed within 10 days\n")
    # A. WHERE
    tr = E[E.period == "2020-2023"]; m = ((tr.e / tr.low10 - 1) / tr.sw).median()
    E["A1"] = E.e * (1 - m * E.sw)
    print(f"A. WHERE (fitted m = {m:.2f} weekly swings below the event price; median actual drop to the 10-day low "
          f"{100 * (1 - (E.low10 / E.e)).median():.1f}%)")
    for per in ("2020-2023", "2024-2026"):
        P = E[E.period == per]
        for k in ("A1", "shelf", "oldlow"):
            x = P[P[k].notna()]; err = (x.low10 / x[k] - 1) / x.sw
            print(f"  {per} {k:6s} n={len(x):3d}: low within +/-0.5 swing {100 * (err.abs() <= 0.5).mean():4.0f}%,"
                  f" median miss {err.abs().median():.2f} swings (actual below prediction {100 * (err < 0).mean():.0f}%)")
    print(f"  WHEN: hours from event to the 10-day low: median {E.hours_to_low.median():.0f},"
          f" middle half {E.hours_to_low.quantile(.25):.0f} to {E.hours_to_low.quantile(.75):.0f}\n")
    # B. HOLD OR BREAK
    F = E[E.kf.notna() & E.acc_f.notna() & E.oi_f.notna()].copy()
    F["F1"] = F.acc_f >= 2.5; F["F2"] = F.oi_f > F.oi_e; F["F3"] = F.acc_f > F.acc_e
    F["nflags"] = F.F1.astype(int) + F.F2.astype(int) + F.F3.astype(int)
    print(f"B. HOLD OR BREAK ({len(F)} formed supports with crowd and open-interest data); outcome within 30 days")
    for per in ("all", "2020-2023", "2024-2026"):
        P = F if per == "all" else F[F.period == per]
        print(f"  {per}: all  break {100 * (P.out == 'break').mean():.0f}% hold {100 * (P.out == 'hold').mean():.0f}% (n={len(P)})")
        for f in ("F1", "F2", "F3"):
            a, b = P[P[f]], P[~P[f]]
            print(f"    {f} yes: break {100 * (a.out == 'break').mean():3.0f}% (n={len(a)})   no: break {100 * (b.out == 'break').mean():3.0f}% (n={len(b)})")
        for k in range(4):
            g = P[P.nflags == k]
            if len(g): print(f"    {k} flags: break {100 * (g.out == 'break').mean():3.0f}%  hold {100 * (g.out == 'hold').mean():3.0f}%  n={len(g)}")
    # C. TRADES
    print("\nC. TRADES (R per trade, fees in): long the zone / short the next bounce top, by number of break flags")
    for per in ("all", "2020-2023", "2024-2026"):
        P = F if per == "all" else F[F.period == per]
        for k in range(4):
            g = P[P.nflags == k]; lr = g.long_r.dropna(); sr = g.short_r.dropna()
            if len(g): print(f"  {per} {k} flags: long n={len(lr)} avg {lr.mean():+.2f}R win {100 * (lr > 0).mean():.0f}%"
                             f" | short n={len(sr)} avg {sr.mean():+.2f}R win {100 * (sr > 0).mean():.0f}%")
    b = F[F.coin.isin(["BTC", "ETH"])]
    print(f"\nBTC and ETH only: {len(b)} supports; break by flags " + ", ".join(
        f"{k}: {100 * (b[b.nflags == k].out == 'break').mean():.0f}% (n={(b.nflags == k).sum()})" for k in range(4)))
    F.to_csv(os.path.join(arena.ROOT, "research/results/support_zones.csv"), index=False)


if __name__ == "__main__":
    main()


def live(sym, days=30):
    """Big-fall events of the last `days` days on live data: formation, L, P, flags and the group's past odds."""
    h = arena.load_live(sym); H, L, C, t = h.high.values, h.low.values, h.close.values, h.t.values; n = len(C)
    sw = pd.Series(C).pct_change().rolling(720).std().values * np.sqrt(168)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    pl = pd.Series(L).rolling(480).min().shift(1).values
    ma = pd.Series(C).rolling(24 * 200, min_periods=24 * 150).mean().values
    acc, oi = h.acc_lsr.values, h.oi.values; out = []; last = -10**9
    for i in range(n - 24 * days, n):
        if not (L[i] < pl[i] and volr[i] >= 2 and sw[i] == sw[i] and C[i] < ma[i]) or i - last < 168: continue
        last = i; s = sw[i]; lowr, pk, kf = L[i], H[i], None
        for q in range(i + 1, n):
            if L[q] < lowr: lowr, pk = L[q], H[q]
            else: pk = max(pk, H[q])
            if pk / lowr - 1 >= s: kf = q; break
        k = kf if kf is not None else n - 1
        f1, f2, f3 = acc[k] >= 2.5, oi[k] > oi[i], acc[k] > acc[i]
        res = None; ko = n
        if kf is not None:
            res = "none"
            for q in range(kf + 1, n):
                if C[q] < lowr * 0.99: res = "break"; ko = q; break
                if H[q] > pk * (1 + 0.5 * s): res = "hold"; ko = q; break
        # money logic (principles 44 and 45): crowd at the hour of the low, at formation, and since formation
        k_low = i + int(np.argmin(L[i:(kf if kf is not None else n - 1) + 1]))
        end = ko   # watched from formation until the support held or broke (or until now), as tested
        w1 = w1b = None; first_w1 = None
        if kf is not None:
            for q in range(kf + 1, end):
                if acc[q] == acc[q] and acc[q] >= acc[k_low]:
                    w1b = True
                    if oi[q] > oi[kf] * 1.02 and first_w1 is None: first_w1 = q
            w1b = bool(w1b); w1 = first_w1 is not None
        money = dict(acc_low=round(acc[k_low], 2), acc_form=round(acc[kf], 2) if kf is not None else None,
                     acc_last=round(acc[n - 1], 2), oi_vs_form=round(100 * (oi[min(ko, n - 1)] / oi[kf] - 1), 1) if kf is not None else None,
                     P44_flush=(acc[kf] < acc[k_low]) if kf is not None else None, W1=w1, W1b=w1b,
                     W1_first=pd.to_datetime(t[first_w1] + 7 * 3600, unit="s").strftime("%d %b %H:%M") if first_w1 else None,
                     t_form=int(t[kf]) if kf is not None else None)
        out.append(dict(**money, coin=sym[:3], event=pd.to_datetime(t[i] + 7 * 3600, unit="s").strftime("%d %b %H:%M"), event_px=C[i], sw=round(s, 4),
                        formed=pd.to_datetime(t[kf] + 7 * 3600, unit="s").strftime("%d %b %H:%M") if kf else "not yet",
                        L=lowr, P=pk, need_for_formation=round(lowr * (1 + s), 1), F1=f1, F2=f2, F3=f3, flags=int(f1) + int(f2) + int(f3),
                        acc_event=round(acc[i], 2), acc_now=round(acc[k], 2), outcome_so_far=res,
                        long_entry=round(lowr + 0.25 * (pk - lowr), 1), long_stop=round(lowr * 0.99, 1), long_target=round(pk, 1)))
    return out
