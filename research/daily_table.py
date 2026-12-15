"""Daily market table, BTC and ETH, last N days (WIB days). Data only, no rules. (Wahyu, 15 Dec 2026)
    python research/daily_table.py [days] -> research/daily_table_<coin>.csv and daily_table_shared.csv
"""
import glob, os, sys
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); WIB = 7 * 3600
N = int(sys.argv[1]) if len(sys.argv) > 1 else 31


def rd(kind, sym, sub="5min", ex=None, k=3):
    fs = sorted(glob.glob(f"{ROOT}/data/{kind}/{sub}/{sym}_{ex + '_' if ex else ''}20*.csv"))[-k:]
    return pd.concat([pd.read_csv(f) for f in fs]).drop_duplicates("t").sort_values("t").reset_index(drop=True)


def day(df): return pd.to_datetime(df.t + WIB, unit="s").dt.floor("D")


def coin(sym):
    o = rd("ohlcv", sym); o["d"] = day(o)
    g = o.groupby("d").agg(open=("o", "first"), high=("h", "max"), low=("l", "min"), close=("c", "last"),
                           fvol=("v", "sum"), fbuy=("bv", "sum"))
    out = g.copy()
    out["chg%"] = 100 * out.close.pct_change()
    med = out.fvol.rolling(30, min_periods=10).median().shift(1); out["vol_x"] = out.fvol / med
    out["fut_buy%"] = 100 * out.fbuy / out.fvol
    L = rd("long_short_ratio", sym); L["d"] = day(L)
    lg = L.groupby("d").agg(crowd_close=("r", "last"), crowd_avg=("r", "mean"), long_pct=("l", "last"))
    out = out.join(lg)
    oi = rd("open_interest", sym); oi["d"] = day(oi); oig = oi.groupby("d").c.last()
    out["oi_binance_coins"] = oig; out["oi_chg%"] = 100 * out.oi_binance_coins.pct_change()
    tot = out.oi_binance_coins * out.close
    for ex in ("bybit", "okx"):
        f = rd("markets", sym, "fut_oi/5min", ex); f["d"] = day(f); tot = tot + f.groupby("d").oi_usd.last().reindex(out.index)
    out["oi_3ex_usd_bn"] = tot / 1e9
    for ex in ("binance", "bybit", "okx"):
        f = rd("markets", sym, "funding/1hour", ex); f["d"] = day(f); out[f"fund_{ex}"] = f.groupby("d").c.mean()
    pr = rd("premium", sym); pr["d"] = day(pr); out["cb_premium%"] = pr.groupby("d").prem.mean()
    for ex in ("coinbase", "binance"):
        s = rd("spot", sym, "5min", ex).merge(o[["t", "c"]], on="t", how="left"); s["d"] = day(s); s["net"] = (2 * s.tb - s.v) * s.c
        out[f"spot_{ex}_net_$M"] = s.groupby("d").net.sum() / 1e6
        out[f"spot_{ex}_buy%"] = 100 * s.groupby("d").tb.sum() / s.groupby("d").v.sum()
    lq = rd("liquidations", sym); lq["d"] = day(lq)
    out["liq_longs_$M"] = lq.groupby("d").l.sum() / 1e6; out["liq_shorts_$M"] = lq.groupby("d").s.sum() / 1e6
    sys.path.insert(0, os.path.join(ROOT, "research")); import arena  # noqa: E402
    h = arena.load_live(sym); h["d"] = pd.to_datetime(h.t + WIB, unit="s").dt.floor("D")
    out["top_traders"] = h.groupby("d").top_lsr.last()
    dv = pd.read_csv(f"{ROOT}/data/options/deribit/dvol_{sym[:3]}.csv"); dv["d"] = day(dv); out["dvol"] = dv.groupby("d").close.last()
    out = out.drop(columns=["fbuy"], errors="ignore")
    return out.iloc[-N:]


def shared(idx):
    s = pd.DataFrame(index=idx)
    st = pd.read_csv(f"{ROOT}/data/stablecoins/daily.csv"); st.index = pd.to_datetime(st.iloc[:, 0])
    tot = st["total"].astype(float); unit = 1e9 if tot.iloc[-1] > 1e8 else (1e3 if tot.iloc[-1] > 1e5 else 1)
    s["stablecoins_bn"] = tot.reindex(idx) / unit; s["stable_chg_bn"] = (tot.diff() / unit).reindex(idx)
    for c in ("BTC", "ETH"):
        e = pd.read_csv(f"{ROOT}/data/etf/{c}.csv"); e.index = pd.to_datetime(e.date); s[f"etf_{c}_$M"] = e.total.reindex(idx)
    for k, name in (("nq", "nasdaq100"), ("dxy", "dollar"), ("us10y", "us10y")):
        u = pd.read_csv(f"{ROOT}/data/markets/us/{k}_1h.csv"); u["d"] = day(u); s[name] = u.groupby("d").close.last().reindex(idx)
        s[f"{name}_chg%"] = 100 * u.groupby("d").close.last().pct_change().reindex(idx) if k != "us10y" else u.groupby("d").close.last().diff().reindex(idx)
    return s


if __name__ == "__main__":
    tabs = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        t = coin(sym); tabs[sym[:3]] = t; t.round(4).to_csv(f"{ROOT}/research/daily_table_{sym[:3]}.csv")
    sh = shared(tabs["BTC"].index); sh.round(4).to_csv(f"{ROOT}/research/daily_table_shared.csv")
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    print(tabs["BTC"].round(2).tail(4).T); print(sh.round(2).tail(6))
