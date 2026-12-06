"""Numbers for a "market update": what changed since the previous update, from the collected data only.

    python research/market_update.py "2026-11-27 22:00"     # previous update time in WIB (UTC+7)

Prints per coin (BTC, ETH): price change and range since then, crowd (Binance accounts long per short), open positions,
funding per exchange (% per 8 hours), Coinbase premium, spot net aggressive buying, liquidations, Hyperliquid big-account
long share, liquidation clusters and large-account changes; then ETF flows and stablecoins; then the risk-panel cell with
the fresh crowd ratio, the liquidation map totals (research/bands.js), scores and the 200-day picture.
Run python site/build.py first so the liquidation map and the paper account use the newest data.
"""
import glob, json, os, subprocess, sys, time
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research"))
import arena  # noqa: E402

WIB = 7 * 3600
RISK = [[[73, 105], [59, 98], [132, 204]], [[50, 91], [39, 101], [91, 195]], [[19, 45], [8, 53], [27, 103]]]   # site/app.js
VOL_CUT, VOL_P = [0.6, 0.8, 1.0, 1.3, 1.8, 2.6, 4.0], [6.0, 7.7, 10.0, 12.1, 17.5, 25.4, 31.7, 47.0]   # site/app.js
HL_EDGES = {"BTC": list(range(52000, 72001, 2000)), "ETH": list(range(1450, 2001, 50))}


def rd(kind, sym, sub="5min", ex=None):
    pat = f"{ROOT}/data/{kind}/{sub}/{sym}_{ex + '_' if ex else ''}20*.csv"
    fs = sorted(glob.glob(pat))[-2:]
    return pd.concat([pd.read_csv(f) for f in fs]).drop_duplicates("t").sort_values("t").reset_index(drop=True)


def at(df, t, col):
    x = df[df.t <= t]
    return x[col].iloc[-1] if len(x) else np.nan


def wib(t):
    return pd.to_datetime(int(t) + WIB, unit="s").strftime("%d %b %H:%M")


def coin_block(sym, ref):
    c = sym[:3]; o = rd("ohlcv", sym); now = int(o.t.iloc[-1]); px = o.c.iloc[-1]
    p_ref = at(o, ref - 300, "c"); w = o[o.t >= ref]
    out = dict(coin=c, px=px, now=now, p_ref=p_ref)
    print(f"\n##### {c}  data to {wib(now + 300)} WIB  price {px}")
    print(f"  24h {100 * (px / at(o, now - 86400, 'c') - 1):+.2f}%  7d {100 * (px / at(o, now - 7 * 86400, 'c') - 1):+.2f}%")
    lo, hi = w.l.idxmin(), w.h.idxmax()
    print(f"  since prev: then {p_ref}, change {100 * (px / p_ref - 1):+.2f}%, low {w.l[lo]} at {wib(w.t[lo])}, high {w.h[hi]} at {wib(w.t[hi])} WIB")
    L = rd("long_short_ratio", sym)
    out["acc"] = L.r.iloc[-1]
    print(f"  crowd now {L.r.iloc[-1]:.2f} ({L.l.iloc[-1]:.1f}% long), at prev {at(L, ref, 'r'):.2f}, 24h ago {at(L, now - 86400, 'r'):.2f}")
    oi = rd("open_interest", sym)
    def oi_usd(t):
        v = at(oi, t, "c") * at(o, t, "c")
        for ex in ("bybit", "okx"):
            v += at(rd("markets", sym, "fut_oi/5min", ex), t, "oi_usd")
        return v
    a, b, d = oi_usd(now), oi_usd(now - 86400), oi_usd(ref)
    print(f"  open positions (Binance+Bybit+OKX, USD) {a / 1e9:.2f}B, 24h {100 * (a / b - 1):+.2f}%, since prev {100 * (a / d - 1):+.2f}%"
          f" | Binance in coins 24h {100 * (oi.c.iloc[-1] / at(oi, now - 86400, 'c') - 1):+.2f}%")
    fund = {ex: round(rd("markets", sym, "funding/1hour", ex).c.iloc[-1], 4) for ex in ("binance", "bybit", "okx")}
    print(f"  funding latest %/8h {fund}")
    pr = rd("premium", sym); p24 = pr[pr.t > now - 86400]
    print(f"  Coinbase premium 24h avg {p24.prem.mean():+.4f}% latest {pr.prem.iloc[-1]:+.4f}%")
    for ex in ("coinbase", "binance"):
        s = rd("spot", sym, "5min", ex); s = s[s.t > now - 86400].merge(o[["t", "c"]], on="t", how="left")
        print(f"  spot {ex} 24h net aggressive buy ${((2 * s.tb - s.v) * s.c).sum() / 1e6:+.0f}M")
    lq = rd("liquidations", sym); l24 = lq[lq.t > now - 86400]; lr = lq[lq.t >= ref]
    print(f"  liquidations 24h longs ${l24.l.sum() / 1e6:.1f}M shorts ${l24.s.sum() / 1e6:.1f}M | since prev longs ${lr.l.sum() / 1e6:.1f}M shorts ${lr.s.sum() / 1e6:.1f}M")
    hs = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{ROOT}/data/hyperliquid/summary/*.csv"))[-2:]]); hs = hs[hs.coin == c].sort_values("t")
    r, rp = hs.iloc[-1], hs[hs.t <= ref].iloc[-1]
    big = lambda r: 100 * r.big_szL / (r.big_szL + r.big_szS)
    print(f"  Hyperliquid big long share {big(r):.1f}% (prev {big(rp):.1f}%), all {100 * r.szL / (r.szL + r.szS):.1f}%")
    # LONGS AND SHORTS ADDED. (a) Hyperliquid tracked accounts: exact change in total long and short size (coins).
    r24 = hs[hs.t <= r.t - 86400].iloc[-1]
    for lab, a in (("since prev", rp), ("24h", r24)):
        print(f"  ADDED Hyperliquid tracked accounts {lab}: longs {r.szL - a.szL:+,.0f} {c} (${(r.szL - a.szL) * r.mark / 1e6:+,.0f}M),"
              f" shorts {r.szS - a.szS:+,.0f} {c} (${(r.szS - a.szS) * r.mark / 1e6:+,.0f}M) | big accounts: longs {r.big_szL - a.big_szL:+,.0f},"
              f" shorts {r.big_szS - a.big_szS:+,.0f} | small-account sample: longs {r.sm_szL - a.sm_szL:+,.1f}, shorts {r.sm_szS - a.sm_szS:+,.1f}")
    # (b) Binance estimate: every 5 minutes, open interest change (coins) sorted by the aggressive side of that bar:
    #     OI up + more aggressive buying = longs opened; OI up + more selling = shorts opened;
    #     OI down + more buying = shorts closed; OI down + more selling = longs closed. Approximation, not exact.
    m = o[["t", "c", "v", "bv"]].merge(oi[["t", "c"]].rename(columns={"c": "oi"}), on="t").sort_values("t")
    m["doi"] = m.oi.diff(); m["buy"] = (2 * m.bv - m.v) > 0
    for lab, t0 in (("since prev", ref), ("24h", now - 86400)):
        x = m[m.t > t0]
        q = {"longs opened": x[(x.doi > 0) & x.buy].doi.sum(), "shorts opened": x[(x.doi > 0) & ~x.buy].doi.sum(),
             "shorts closed": -x[(x.doi < 0) & x.buy].doi.sum(), "longs closed": -x[(x.doi < 0) & ~x.buy].doi.sum()}
        print(f"  ADDED Binance estimate {lab} ({c}): " + ", ".join(f"{k} {v:,.0f} (${v * px / 1e6:,.0f}M)" for k, v in q.items())
              + f" | net longs {q['longs opened'] - q['longs closed']:+,.0f}, net shorts {q['shorts opened'] - q['shorts closed']:+,.0f}")
    dh = arena.load(sym)[["t", "top_lsr"]].dropna()
    if len(dh):
        tl = dh.top_lsr.iloc[-1]; t24 = dh[dh.t <= dh.t.iloc[-1] - 86400].top_lsr.iloc[-1]
        print(f"  Binance top traders (position size) long/short {tl:.2f} = {100 * tl / (1 + tl):.1f}% long, 24h before {t24:.2f};"
              f" latest hour {wib(dh.t.iloc[-1])} WIB (archive, about 1 day behind)")
    pf = json.load(open(f"{ROOT}/data/hyperliquid/profile/{c}.json")); e = HL_EDGES[c]
    for side in ("liqL", "liqS"):
        bk = {f"{e[i]}-{e[i + 1]}": 0 for i in range(len(e) - 1)}
        for k, v in pf[side].items():
            for i in range(len(e) - 1):
                if e[i] <= float(k) < e[i + 1]: bk[f"{e[i]}-{e[i + 1]}"] += round(v)
        print(f"  HL {side} {c}: " + ", ".join(f"{k}:{v}" for k, v in bk.items() if v))
    wv = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f"{ROOT}/data/hyperliquid/whales/events_*.csv"))[-2:]])
    wv = wv[(wv.coin == c) & (wv.t >= ref)]; dv = (wv.sz1 - wv.sz0) * wv.mark
    print(f"  large accounts since prev: {len(wv)} changes, toward long ${dv[dv > 0].sum() / 1e6:.0f}M, toward short ${-dv[dv < 0].sum() / 1e6:.0f}M")
    h = arena.load_live(sym); v24 = h.vol.rolling(24).sum(); vr = v24 / v24.rolling(720, min_periods=360).median()
    volr = vr.iloc[-1]; out["volr"] = volr
    k = sum(volr >= x for x in VOL_CUT)
    oir = h.oi.rolling(720, min_periods=360).rank(pct=True).iloc[-1]
    print(f"  INTEREST open interest rank vs past 30 days {oir:.2f} ({'low' if oir <= .2 else 'high' if oir >= .8 else 'middle'}; Principle 39)")
    hm = h.vol.rolling(720, min_periods=360).median()
    print(f"  VOLUME futures 24h {v24.iloc[-1]:,.0f} coins = {volr:.2f}x 30-day median (7d ago {vr.iloc[-169]:.2f}x)"
          f" -> big-move chance next day {VOL_P[k]:.0f}% (average day 13%)")
    hh = h.tail(12); o["th"] = o.t // 3600 * 3600; g = o.groupby("th")[["v", "bv"]].sum()
    print("  hourly x normal / buy%: " + ", ".join(f"{wib(t)[-5:]} {v / m:.2f}/{100 * g.bv.get(t, np.nan) / g.v.get(t, np.nan):.0f}"
                                                for t, v, m in zip(hh.t, hh.vol, hm.tail(12))))
    for ex in ("coinbase", "binance"):
        sp = rd("spot", sym, "5min", ex); t1 = sp.t.iloc[-1]
        a = sp[sp.t > t1 - 86400]; prev = [sp[(sp.t > t1 - 86400 * (q + 1)) & (sp.t <= t1 - 86400 * q)].v.sum() for q in range(1, 15)]
        print(f"  spot {ex} 24h {a.v.sum() / np.median(prev):.2f}x (14-day median), buyers {100 * a.tb.sum() / a.v.sum():.0f}%")
    return out


def book(coin):
    """latest Hyperliquid order book snapshot (collector/orderbook.py): thick and thin levels at the fine step"""
    fs = sorted(glob.glob(f"{ROOT}/data/orderbook/hyperliquid/{coin}_*.csv"))
    if not fs: return
    d = pd.read_csv(fs[-1]); d = d[d.t == d.t.max()]; d = d[d.step == d.step.min()]
    d = d.drop_duplicates(["side", "px"], keep="last")          # two runs in one hour: keep the later snapshot
    med = d.usd.median()
    for side, word in (("bid", "buy orders below"), ("ask", "sell orders above")):
        x = d[d.side == side].sort_values("px", ascending=side == "ask")
        thick = ", ".join(f"{r.px:,.0f} ${r.usd / 1e6:.1f}M" for r in x.nlargest(3, "usd").itertuples())
        thin = ", ".join(f"{r.px:,.0f}" for r in x.itertuples() if r.usd < 0.2 * med)
        print(f"  ORDER BOOK (context only: book imbalance did not predict direction, see found-not-to-work note) {coin} (Hyperliquid, {wib(d.t.iloc[0])} WIB, ${d.step.iloc[0]:g} steps) {word}: total ${x.usd.sum() / 1e6:.0f}M;"
              f" thickest {thick}; thin (<20% of median level) {thin or 'none'}")


def main():
    ref = int((pd.Timestamp(sys.argv[1]) - pd.Timedelta(hours=7)).timestamp())
    res = [coin_block(s, ref) for s in ("BTCUSDT", "ETHUSDT")]
    st = pd.read_csv(f"{ROOT}/data/stablecoins/daily.csv")
    print(f"\nstablecoins {st.date.iloc[-1]} ${st.total.iloc[-1] / 1e9:.2f}B, 1d {(st.total.iloc[-1] - st.total.iloc[-2]) / 1e9:+.2f}B, 7d {(st.total.iloc[-1] - st.total.iloc[-8]) / 1e9:+.2f}B")
    for c in ("BTC", "ETH"):
        e = pd.read_csv(f"{ROOT}/data/etf/{c}.csv").tail(4)
        big = "IBIT" if c == "BTC" else "ETHA"
        print(f"ETF {c}: " + ", ".join(f"{r.date} {r.total:+.1f}{' (partial: ' + big + ' missing)' if r[big] != r[big] else ''}" for _, r in e.iterrows()))
    ev = pd.read_csv(f"{ROOT}/data/calendar/events.csv"); now_t = int(time.time())
    up = ev[(ev.t >= now_t - 3600) & (ev.t <= now_t + 14 * 86400)]
    print("EVENTS next 14 days (Principle 40: Fed decision and inflation report raise the big-move chance; expiries do not): "
          + ("; ".join(f"{r.date_wib} {r.time_wib} WIB {r.note}" for r in up.itertuples()) or "none"))
    # US markets hour by hour (collector/usmarkets.py, Yahoo; Principle 46: a Nasdaq shock hour = when, not which way)
    try:
        import us_markets_test as umt
        nq = umt.us("nq"); last = nq.iloc[-1]; d24 = nq[nq.t <= last.t - 86400 + 3600]
        z = last.r / last.sd; shock = nq[(nq.t > now_t - 6 * 3600) & ((nq.r / nq.sd).abs() >= 3)]
        parts = [f"Nasdaq 100 futures {last.close:,.0f}, last hour {100 * last.r:+.2f}% ({z:+.1f} normal swings), 24h "
                 + (f"{100 * (last.close / d24.close.iloc[-1] - 1):+.1f}%" if len(d24) else "-")]
        for nm, lab, unit in (("es", "S&P 500 futures", "%"), ("dxy", "dollar index", "%"), ("us10y", "10-year yield", "pt")):
            d = umt.us(nm); x = d.iloc[-1]; y = d[d.t <= x.t - 86400 + 3600]
            ch = (x.close - y.close.iloc[-1]) if unit == "pt" else 100 * (x.close / y.close.iloc[-1] - 1) if len(y) else float("nan")
            parts.append(f"{lab} {x.close:,.2f} (24h {ch:+.2f}{unit})")
        print(f"US MARKETS (candle {wib(int(last.t))} WIB): " + "; ".join(parts))
        print("  NASDAQ SHOCK in the last 6 hours (|hour| >= 3 normal swings): " + (
            ", ".join(f"{wib(int(r.t))} WIB {100 * r.r:+.2f}%" for r in shock.itertuples())
            + " -> BTC/ETH big move within 6h about 2.3x as likely (12% vs 5%), direction NOT predictable (Principle 46)" if len(shock) else "none"))
    except Exception as e:
        print(f"US MARKETS: not available ({e!r})"[:200])
    import dvol_test
    for s_ in ("BTCUSDT", "ETHUSDT"):
        Dd = dvol_test.days(s_); med = Dd.ratio.median()
        h = arena.load_live(s_); s1 = pd.Series(h.close.values).pct_change().rolling(720).std().iloc[-1]
        dv = pd.read_csv(f"{ROOT}/data/options/deribit/dvol_{s_[:3]}.csv").iloc[-1]
        ratio = (dv.close / 100) / (s1 * np.sqrt(8760)); v24 = h.vol.rolling(24).sum(); vr = (v24 / v24.rolling(720, min_periods=360).median()).iloc[-1]
        Dd["vb"] = pd.cut(Dd.volr, [0, 1, 1.5, 2.6, 99], right=False, labels=False); vb = int(pd.cut([vr], [0, 1, 1.5, 2.6, 99], right=False, labels=False)[0])
        g = Dd[(Dd.vb == vb) & ((Dd.ratio >= med) == (ratio >= med))]
        print(f"  DVOL {s_[:3]} {dv.close:.1f}% at {wib(int(dv.t) + 3600)} WIB; ratio to recent swings {ratio:.2f} ({'high' if ratio >= med else 'low'} half, median {med:.2f});"
              f" big move within 24h in this volume band and ratio half: {100 * g.big.mean():.0f}% (n={len(g)}, Principle 41)")
        import risk_combo
        T = risk_combo.table(s_); evt = ev[ev.kind.isin(["fomc", "cpi"])]
        E = bool(((evt.t >= now_t) & (evt.t < now_t + 86400)).any()); R = ratio >= med; V = vr >= 1.5; sc = int(E) + int(R) + int(V)
        print(f"  RISK SCORE {s_[:3]} (Principle 42): event in next 24h {'yes' if E else 'no'}, DVOL ratio high {'yes' if R else 'no'},"
              f" volume >=1.5x {'yes' if V else 'no'} -> {sc} of 3 flags: big move within 24h {100 * T.big[T.score == sc].mean():.0f}% in the past (n={(T.score == sc).sum()})")
    import support_zones as sz
    for s_ in ("BTCUSDT", "ETHUSDT"):
        ev_ = sz.live(s_, 10)[-1:]
        if not ev_: print(f"  SUPPORT WATCH {s_[:3]} (Principle 43): no big-fall event in the last 10 days")
        for r in ev_:
            verdict = {0: "HOLD likely (72%, Principle 43): long the zone", 1: "skip (hold 62%)", 2: "skip (about 50/50)", 3: "skip (about 50/50)"}[r["flags"]]
            print(f"  SUPPORT WATCH {r['coin']} (Principle 43): big-fall event {r['event']} WIB at {r['event_px']:,.1f}; support low {r['L']:,.1f};"
                  f" formed {r['formed']} (needs a bounce to {r['need_for_formation']:,.1f}); first bounce top {r['P']:,.1f};"
                  f" flags {r['flags']} (crowd>=2.5 {r['F1']}, open interest up since event {r['F2']}, crowd up since event {r['F3']}) -> {verdict};"
                  f" zone long: buy {r['long_entry']:,.1f}, stop {r['long_stop']:,.1f}, target {r['long_target']:,.1f}; outcome so far {r['outcome_so_far']}")
            # money logic, principles 44 and 45 (Wahyu, 3 Dec 2026): did the crowd thin out after the low, and are longs rebuilding?
            if r["acc_form"] is None:
                print(f"  MONEY LOGIC {r['coin']}: support not formed yet; crowd at the low {r['acc_low']}, now {r['acc_last']}"
                      f" (when it forms: crowd lower than at the low -> held ~80%, and under 2.5 -> ~92%; not lower -> coin flip)")
            else:
                p44 = ("crowd thinned after the low" + (" and is under 2.5 -> held ~92% (P44)" if r["acc_form"] < 2.5 else " but still >= 2.5 -> held ~73% (P44)")
                       ) if r["P44_flush"] else "crowd did NOT thin after the low -> coin flip, skip (P44)"
                w = (f"W1 FIRED {r['W1_first']} WIB: crowd back at its low level and open interest >2% above formation -> broke ~70% (P45)" if r["W1"]
                     else "W1 not fired" + ("; crowd is back at its low level (W1b) -> coin flip" if r["W1b"] else "; crowd never back at its low level -> held 80-90% so far (W1b)"))
                print(f"  MONEY LOGIC {r['coin']}: crowd at low {r['acc_low']}, at formation {r['acc_form']}, now {r['acc_last']}; open interest vs formation {r['oi_vs_form']:+.1f}%;"
                      f" {p44}; {w}. Also check: Nasdaq day of -2% or worse while waiting (weak, P45), ETF/spot flows (Principle 4)")
    for c in ("BTC", "ETH"): book(c)
    bands = json.loads(subprocess.run(["node", f"{ROOT}/research/bands.js"], capture_output=True, text=True, check=True).stdout)
    print("\nliquidation map totals $M within 1/2/3/5/8/10% (longs below | shorts above)")
    for r in res:
        b = bands[r["coin"] + "USDT"]; L, S = b["L"][1], b["S"][1]
        j = None if L + S <= 0 or abs(L - S) / (L + S) < 0.05 else (1 if S > L else 0)
        a = r["acc"]; i = 0 if a < 1.5 else 1 if a <= 2.5 else 2
        cell = RISK[i][2 if j is None else j]
        side = {None: "about even", 1: "more shorts above", 0: "more longs below"}[j]
        print(f"  {r['coin']} at {b['t']} px {b['px']}: L {b['L']} | S {b['S']}")
        print(f"     risk panel: crowd {a:.2f} (row {['<1.5', '1.5-2.5', '>2.5'][i]}), within 2% {side} -> {cell[0]} up of {cell[1]} = {100 * cell[0] / cell[1]:.0f}% up;"
              f" 24h volume {r['volr']:.1f}x normal")
    for s in ("BTCUSDT", "ETHUSDT"):
        P = arena.prepare(s, live=True); k = len(P["C"]) - 1; rc = P["rec"][-1]
        print(f"  {s[:3]} 200-day avg {rc.ma200:,.0f} ({100 * (P['C'][-1] / rc.ma200 - 1):+.1f}%), 28d {100 * rc.r28:+.1f}%, 20-day range {rc.lo20:,.0f} to {rc.hi20:,.0f},"
              f" 3-day funding {rc.f3:.4f}, score long {arena.rank_of(P, k, 1)} short {arena.rank_of(P, k, -1)}")


def _standard_reminder():
    print("\nREPORT FORMAT: STANDARDS.md S1 (data tables, explanation, then the Decision box: ENTER / IF-THEN / WAIT per coin; tested orders only, conflicts = WAIT)")


if __name__ == "__main__":
    main(); _standard_reminder()
