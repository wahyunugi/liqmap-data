"""Is a candidate data source worth adding? (Wahyu, 4 Dec 2026). Research only.

Wahyu's rule: more data takes time and, worse, adds noise that muddles decisions and lowers the quality of the final
product. A source joins only if it is truly good: it must pass the usual quality bar on its own AND add something the
data we already have does not say. Otherwise: why bother.

RULES WRITTEN BEFORE THE RESULTS (4 Dec 2026, before any of these histories were downloaded or looked at):
V1 ESTIMATED LEVERAGE RATIO (paid sites sell it) = Binance BTC open interest in coins / BTC held on Binance (DefiLlama
   reserves, daily, Nov 2022 onwards). Redundant if its daily correlation with open interest itself is 0.9 or more.
   Otherwise useful only if its top fifth vs bottom fifth gives (a) a big move within 7 days at least 1.5x as often, in
   both periods (Nov 2022 to Dec 2024, 2025 to Nov 2026), and still inside each crowd band (accounts long per short <2,
   2 to 2.5, 2.5+), or (b) a 14-day direction of 65%+ in both periods.
V2 HYPERLIQUID REAL LIQUIDATION MAP vs our model (the hourly model of research/money_map.py on Binance, 24-hour window):
   for every hourly Hyperliquid snapshot in git (data/hyperliquid/profile, since 26 Nov 2026): which side holds more
   liquidations within 5% of price (longs below or shorts above), real vs model, and the correlation of the share
   longs/(longs+shorts). With about one week of snapshots this cannot show predictive value; it only shows whether the
   real map says something different from the model (agreement 80%+ = mostly the same picture).
V3 OKX CROWD (accounts long per short on OKX) vs Binance's: redundant if the daily levels correlate 0.8 or more.
   Otherwise: on days they disagree (one 2.5+ and the other under 2), which one called the 14-day direction?
V4 FEAR AND GREED INDEX (alternative.me, daily since Feb 2018; built partly from volatility, volume, social media,
   dominance and search trends). Useful only if extreme fear (20 or less) or extreme greed (80 or more) gives a 14-day
   direction of 65%+ in both periods (2018 to 2022, 2023 to Nov 2026), or its top/bottom fifth changes the 7-day big-move
   rate by 1.5x in both periods; and if, from Sep 2020, the effect survives inside the crowd bands.
V5 HYPERLIQUID STOP ORDERS (census of the 60 biggest BTC and ETH holders): worth a collector only if the stop orders
   within 10% of price add up to at least 10% of those holders' open positions in that coin (smaller than that cannot
   move the market) .
Not tested, dropped by reasoning (written here so the decision is on record):
   OKX liquidation orders: the price of a liquidation is the market price at that moment; we already have prices and
   liquidation totals, so the only new piece would be OKX's share. Headlines (RSS): no history to test (the GDELT news
   API keeps about 3 months), and Wikipedia attention, the long history we have, was already weak (principles).
   Polymarket: event dates are already in the calendar and event direction is not predictable (principle 40).
   dYdX: about 0.3% of Binance's open positions.
    python research/data_value.py
"""
import glob, json, os, subprocess, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arena, money_map as mm  # noqa: E402
ROOT = arena.ROOT
PROBE = os.path.join(ROOT, "data", "probe")


def daily_btc():
    h = arena.load_live("BTCUSDT").reset_index(drop=True)
    s1 = h.close.pct_change().rolling(720).std(); h["bm"] = 3 * s1 * np.sqrt(6)
    C, H, L, t = h.close.values, h.high.values, h.low.values, h.t.values; rows = []
    for k in range(721, len(C) - 337):
        if t[k] % 86400: continue
        e = C[k - 1]; b = h.bm.values[k - 1]; w = slice(k, k + 168)
        rows.append(dict(t=t[k], d=pd.to_datetime(t[k], unit="s"), oi=h.oi.values[k - 1], crowd=h.acc_lsr.values[k - 1],
                         big7=(H[w].max() >= e * (1 + b)) or (L[w].min() <= e * (1 - b)), r14=C[k + 335] / e - 1))
    return pd.DataFrame(rows)


def pc(x, n): return f"{100 * x:.0f}% (n={n})" if n else "-"


def band(c): return np.where(c < 2, "<2", np.where(c < 2.5, "2-2.5", "2.5+"))


def v1(D):
    rs = pd.read_csv(os.path.join(ROOT, "data/exchanges/reserves.csv")); b = rs[rs.exchange == "binance-cex"]
    m = dict(zip(pd.to_datetime(b.date), b.btc)); D = D.copy()
    D["res"] = [m.get(d - pd.Timedelta(days=1)) for d in D.d]; D = D.dropna(subset=["res"]); D["elr"] = D.oi / D.res
    D["per"] = np.where(D.d < "2025-01-01", "2022-24", "2025-26")
    print(f"\nV1 estimated leverage ratio: {len(D)} days from {D.d.min():%Y-%m-%d}; correlation with open interest {D.elr.corr(D.oi):.2f}")
    for p in ("2022-24", "2025-26"):
        g = D[D.per == p]; q = pd.qcut(g.elr, 5, labels=False); hi, lo = g[q == 4], g[q == 0]
        print(f"  {p}: big move in 7 days top fifth {pc(hi.big7.mean(), len(hi))} vs bottom {pc(lo.big7.mean(), len(lo))};"
              f" 14 days later lower: top {pc((hi.r14 < 0).mean(), len(hi))}, bottom {pc((lo.r14 < 0).mean(), len(lo))}")
        for bd in ("<2", "2-2.5", "2.5+"):
            gb = g[band(g.crowd.values) == bd]
            if len(gb) < 20: continue
            qb = gb.elr >= g.elr.quantile(0.8); ql = gb.elr <= g.elr.quantile(0.2)
            print(f"     crowd {bd}: big move top fifth {pc(gb[qb].big7.mean(), qb.sum())} vs bottom {pc(gb[ql].big7.mean(), ql.sum())}")


def v2():
    log = subprocess.run(["git", "log", "--format=%H", "--", "data/hyperliquid/profile/BTC.json"], cwd=ROOT,
                         capture_output=True, text=True).stdout.split()
    snaps = []
    for hsh in log:
        try: p = json.loads(subprocess.run(["git", "show", f"{hsh}:data/hyperliquid/profile/BTC.json"], cwd=ROOT,
                                           capture_output=True, text=True).stdout)
        except Exception: continue
        mk, st = p["mark"], p["step"]
        lb = sum(v for k, v in p["liqL"].items() if mk * 0.95 <= float(k) + st / 2 < mk)
        sa = sum(v for k, v in p["liqS"].items() if mk < float(k) + st / 2 <= mk * 1.05)
        snaps.append(dict(t=int(p["t"]) // 3600 * 3600, hl_lb=lb * mk, hl_sa=sa * mk))
    S = pd.DataFrame(snaps).drop_duplicates("t").sort_values("t")
    h = arena.load_live("BTCUSDT"); h = h[h.t >= S.t.min() - 3 * 86400].reset_index(drop=True)
    h["Lb"], h["Sa"] = mm.sides(h, 24, 0.05); S = S.merge(h[["t", "Lb", "Sa"]], on="t", how="inner")
    S = S[(S.hl_lb + S.hl_sa > 0) & (S.Lb + S.Sa > 0)]
    S["real"] = S.hl_lb / (S.hl_lb + S.hl_sa); S["model"] = S.Lb / (S.Lb + S.Sa)
    agree = ((S.real > 0.5) == (S.model > 0.5)).mean()
    print(f"\nV2 Hyperliquid real liquidations vs our model, BTC, within 5%: {len(S)} hourly snapshots "
          f"{pd.to_datetime(S.t.min(), unit='s'):%d %b} to {pd.to_datetime(S.t.max(), unit='s'):%d %b}")
    print(f"  same bigger side {100 * agree:.0f}% of hours; correlation of the long share {S.real.corr(S.model):.2f};"
          f" real: more longs below {100 * (S.real > 0.5).mean():.0f}% of hours, model: {100 * (S.model > 0.5).mean():.0f}%;"
          f" median real total ${np.median(S.hl_lb + S.hl_sa) / 1e6:.0f}M, model ${np.median(S.Lb + S.Sa) / 1e6:.0f}M")


def v3(D):
    p = os.path.join(PROBE, "okx_ratio.json")
    if not os.path.exists(p): print("\nV3 OKX crowd: history not downloaded yet"); return
    r = json.load(open(p))["BTC_1D"]
    if not isinstance(r, list): print(f"\nV3 OKX crowd: download failed {r}"); return
    o = pd.DataFrame(r, columns=["ms", "okx"]); o["d"] = pd.to_datetime(o.ms // 1000, unit="s").dt.floor("D") + pd.Timedelta(days=1)
    M = D.merge(o[["d", "okx"]], on="d").dropna(subset=["crowd"])
    print(f"\nV3 OKX crowd vs Binance crowd, BTC daily: {len(M)} days from {M.d.min():%Y-%m-%d}; correlation {M.okx.corr(M.crowd):.2f}")
    dis1 = M[(M.okx >= 2.5) & (M.crowd < 2)]; dis2 = M[(M.crowd >= 2.5) & (M.okx < 2)]
    print(f"  OKX 2.5+ while Binance <2: 14 days later lower {pc((dis1.r14 < 0).mean(), len(dis1))};"
          f" Binance 2.5+ while OKX <2: lower {pc((dis2.r14 < 0).mean(), len(dis2))}")


def v4(D):
    p = os.path.join(PROBE, "fng.json")
    if not os.path.exists(p): print("\nV4 Fear and Greed: history not downloaded yet"); return
    f = pd.DataFrame(json.load(open(p))); f["d"] = pd.to_datetime(f.timestamp.astype(int), unit="s") + pd.Timedelta(days=1)
    f["fng"] = f.value.astype(int)
    # long BTC history (Bitstamp daily via the money-flow file) for 2018-2020, our hourly data from 2020
    b = pd.read_csv(os.path.join(ROOT, "data/moneyflow/prices/BTC-USD.csv")); b["d"] = pd.to_datetime(b.date)
    bs = pd.read_csv(os.path.join(ROOT, "research/data/daily_bitstamp.csv")); bs = bs[bs.pair == "btcusd"]; bs["d"] = pd.to_datetime(bs.date)
    b = pd.concat([bs[bs.d < b.d.min()][["d", "close"]], b[["d", "close"]]]).set_index("d").close   # Bitstamp before Dec 2021
    b = b[~b.index.duplicated()].sort_index(); r14 = (b.shift(-14) / b - 1).rename("r14b")
    rr = b.pct_change(); bm7 = (b.shift(-7) / b - 1).abs() >= 3 * rr.rolling(30).std() * np.sqrt(7)
    M = f.set_index("d")[["fng"]].join(r14).join(bm7.rename("big7b")).dropna()
    M["per"] = np.where(M.index < "2023-01-01", "2018-22", "2023-26")
    print(f"\nV4 Fear and Greed: {len(M)} days from {M.index.min():%Y-%m-%d} (prices: Bitstamp daily to Nov 2021, then money-flow BTC-USD)")
    for per in ("2018-22", "2023-26"):
        g = M[M.per == per]; ef, eg = g[g.fng <= 20], g[g.fng >= 80]; q = pd.qcut(g.fng, 5, labels=False, duplicates="drop")
        print(f"  {per}: extreme fear -> 14 days later higher {pc((ef.r14b > 0).mean(), len(ef))};"
              f" extreme greed -> lower {pc((eg.r14b < 0).mean(), len(eg))}; all days higher {pc((g.r14b > 0).mean(), len(g))};"
              f" big 7-day move: top fifth {pc(g.big7b[q == q.max()].mean(), (q == q.max()).sum())} vs bottom {pc(g.big7b[q == 0].mean(), (q == 0).sum())}")
    J = D.merge(f[["d", "fng"]], on="d")
    for bd in ("<2", "2-2.5", "2.5+"):
        g = J[band(J.crowd.values) == bd]; ef, eg = g[g.fng <= 20], g[g.fng >= 80]
        print(f"  inside crowd {bd} (Sep 2020+): extreme fear -> higher {pc((ef.r14 > 0).mean(), len(ef))}; extreme greed -> lower {pc((eg.r14 < 0).mean(), len(eg))};"
              f" others higher {pc((g[(g.fng > 20) & (g.fng < 80)].r14 > 0).mean(), ((g.fng > 20) & (g.fng < 80)).sum())}")


def v5():
    p = os.path.join(PROBE, "hl_orders.json")
    if not os.path.exists(p): print("\nV5 Hyperliquid stops: census not downloaded yet"); return
    A = json.load(open(p))["accounts"]
    for coin in ("BTC", "ETH"):
        pos = trig = near = 0.0; n_with = n = 0
        for a, x in A.items():
            w = x["pos"].get(coin)
            if not w: continue
            n += 1; pos += abs(w["sz"]); mk = None
            od = x["orders"] if isinstance(x["orders"], list) else []
            tr = [o for o in od if o.get("coin") == coin and o.get("isTrigger")]
            if tr: n_with += 1
            for o in tr:
                sz = float(o.get("sz") or 0) or abs(w["sz"]) * (1 if o.get("isPositionTpsl") else 0)
                trig += sz; px = float(o.get("triggerPx") or 0)
                if px and abs(px / w["e"] - 1) <= 0.25: pass
            mk = json.load(open(os.path.join(ROOT, f"data/hyperliquid/whales/{coin}.json")))["mark"]
            near += sum((float(o.get("sz") or 0) or abs(w["sz"]) * (1 if o.get("isPositionTpsl") else 0))
                        for o in tr if abs(float(o.get("triggerPx") or 0) / mk - 1) <= 0.10)
        print(f"\nV5 Hyperliquid stop/take-profit orders, {coin}: {n} big holders, {n_with} with trigger orders;"
              f" trigger size {trig:,.0f} vs positions {pos:,.0f} ({100 * trig / pos:.1f}%); within 10% of price {near:,.0f} ({100 * near / pos:.1f}%)")


def main():
    D = daily_btc(); v1(D); v2(); v3(D); v4(D); v5()


if __name__ == "__main__":
    main()
