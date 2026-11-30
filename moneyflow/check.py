"""
Checks for the money flow formulas on synthetic data with known answers. Run before every build:
if any check fails, the workflow stops and the page is not updated with wrong numbers.

    python moneyflow/check.py
"""
import json, os, sys, tempfile
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402

fails = []


def ok(name, got, want, tol=1e-9):
    good = got is not None and np.isfinite(got) and abs(got - want) <= tol * max(1.0, abs(want))
    print(f"  {'OK  ' if good else 'FAIL'} {name}: got {got}, want {want}")
    if not good:
        fails.append(name)


def candles(dates, close, high=None, low=None, vol=1000):
    close = np.asarray(close, float)
    return pd.DataFrame({"date": dates, "open": close, "high": close if high is None else high,
                         "low": close if low is None else low, "close": close, "volume": vol})


print("1. Chaikin Money Flow")
d = pd.bdate_range("2026-01-01", periods=60)
c = candles(d, [10.0] * 60, high=[11.0] * 60, low=[9.0] * 60).set_index("date")
c_hi = c.copy(); c_hi["close"] = 11.0
c_lo = c.copy(); c_lo["close"] = 9.0
ok("closes at the high every day -> +1", build.cmf(c_hi).iloc[-1], 1.0)
ok("closes at the low every day -> -1", build.cmf(c_lo).iloc[-1], -1.0)
ok("closes in the middle every day -> 0", build.cmf(c).iloc[-1], 0.0)
mix = c.copy(); mix.loc[mix.index[-20:-10], "close"] = 11.0; mix.loc[mix.index[-10:], "close"] = 9.0
mix.loc[mix.index[-20:-10], "volume"] = 3000                      # 10 days at the high with 3x volume
ok("10 days +1 at 3000 volume, 10 days -1 at 1000 -> (30000-10000)/40000 = 0.5", build.cmf(mix).iloc[-1], 0.5)

print("2. ETF flows from the issuer file")
etf = pd.DataFrame({"date": pd.to_datetime(["2026-03-02", "2026-03-03", "2026-03-04"]),
                    "nav": [50.0, 52.0, 51.0], "shares": [1000, 1100, 1050], "tna": [50000.0, 57200.0, 53550.0]})
fl, bad = build.issuer_flows(etf)
ok("shares +100 at NAV 52 -> +5,200", fl.loc["2026-03-03"], 5200.0)
ok("shares -50 at NAV 51 -> -2,550", fl.loc["2026-03-04"], -2550.0)
ok("first day has no flow (2 flow days)", len(fl), 2)
ok("shares x NAV = total net assets on every day -> 0% inconsistent", bad, 0.0)

print("3. Period changes and sums")
s = pd.Series([100.0, 110.0, 121.0], index=pd.to_datetime(["2026-02-27", "2026-03-27", "2026-04-03"]))
ch = build.changes(s)
ok("1D: 121/110 - 1", ch["1D"], 0.1)
ok("1W: last on/before 27 Mar = 110 -> 0.1", ch["1W"], 0.1)
ok("1M: last on/before 3 Mar = 100 -> 0.21", ch["1M"], 0.21)
ok("YTD: no value on/before 31 Dec -> None", 0.0 if ch["YTD"] is None else np.nan, 0.0)
f = pd.Series([5.0, -2.0, 7.0, 1.0], index=pd.to_datetime(["2026-03-20", "2026-03-30", "2026-04-01", "2026-04-03"]))
sm, first = build.sums(f, pd.Timestamp("2026-04-03"))
ok("1W flow sum: days after 27 Mar = -2+7+1 = 6", sm["1W"], 6.0)
ok("1D flow = last day = 1", sm["1D"], 1.0)
ok("YTD sum = 11", sm["YTD"], 11.0)

print("4. End-to-end build on synthetic files (anchor size, currency conversion, inverted FX, partial candle)")
cfg = json.load(open(os.path.join(HERE, "assets.json")))
with tempfile.TemporaryDirectory() as tmp:
    data = os.path.join(tmp, "data", "moneyflow"); os.makedirs(os.path.join(data, "prices"))
    dates = pd.bdate_range("2026-01-01", "2026-11-27")
    n = len(dates)
    after = dates > pd.Timestamp(cfg["assets"][0]["size"]["date"])           # S&P anchor date
    spx = np.where(after, 1100.0, 1000.0)
    candles(dates, spx).to_csv(os.path.join(data, "prices", "_GSPC.csv"), index=False)
    jk = np.full(n, 5000.0); jk[-1] = 5500.0
    candles(dates, jk).to_csv(os.path.join(data, "prices", "_JKSE.csv"), index=False)
    candles(dates, np.full(n, 16000.0)).to_csv(os.path.join(data, "prices", "IDR_X.csv"), index=False)
    gold = np.full(n, 4000.0)
    # an extra in-progress candle that must be ignored
    g = candles(list(dates) + [pd.Timestamp("2026-11-30")], list(gold) + [9999.0])
    g.to_csv(os.path.join(data, "prices", "GC_F.csv"), index=False)
    json.dump({"GC=F": {"last_is_partial": True}}, open(os.path.join(data, "meta.json"), "w"))
    idr = candles(dates, np.full(n, 16000.0), high=np.full(n, 16100.0), low=np.full(n, 15900.0))
    idr.loc[n - 1, "close"] = 15000.0          # bad tick: close below the day's low
    idr.to_csv(os.path.join(data, "prices", "IDR_X.csv"), index=False)
    candles(dates, np.full(n, 90.0)).to_csv(os.path.join(data, "prices", "BIL.csv"), index=False)
    pd.DataFrame({"date": ["2026-09-30", "2026-10-31"], "bills_musd": [7000000.0, 7381670.6965],
                  "bonds_musd": [5500000.0, 5562539.833]}).to_csv(os.path.join(data, "treasury.csv"), index=False)
    os.makedirs(os.path.join(data, "etf"))
    pd.DataFrame({"date": ["2026-11-25", "2026-11-27"], "nav": [700.0, 710.0], "shares": [1_000_000, 1_002_000],
                  "tna": [700e6, 711.42e6]}).to_csv(os.path.join(data, "etf", "SPY.csv"), index=False)
    out = build.build(data_dir=data, out=os.path.join(tmp, "site"), root=tmp)
    A = {a["id"]: a for a in out["assets"]}
    v = cfg["assets"][0]["size"]["value"]
    ok("S&P size = anchor x 1100/1000", A["spx"]["size_usd"], round(v * 1.1), tol=1e-12)
    ok("S&P 3M value change = anchor x 0.1", A["spx"]["value_change"]["3M"], v * 0.1, tol=1e-9)
    ihsg_anchor = [a for a in cfg["assets"] if a["id"] == "ihsg"][0]["size"]["value"]
    ok("IHSG size in USD = Rp anchor / 16000 x 5500/5000", A["ihsg"]["size_usd"], round(ihsg_anchor / 16000 * 1.1), tol=1e-12)
    ok("IHSG 1D USD change = +10%", A["ihsg"]["pct_usd"]["1D"], 0.1)
    ok("Rupiah shown as 1/16000", A["idr"]["last_local"], 1 / 16000, tol=1e-7)
    ok("partial gold candle dropped: last price 4000", A["gold"]["last_local"], 4000.0)
    ok("gold size = 224,200 t x 32,150.7466 oz x 4000", A["gold"]["size_usd"], round(224200 * 32150.7466 * 4000), tol=1e-12)
    ok("asset with no data marked, not crashed", 1.0 if A["oil"].get("error") else 0.0, 1.0)
    ok("SPY fund flow on 27 Nov = 2,000 shares x 710 = 1,420,000", A["spx"]["fund_flow"]["1D"], 1_420_000.0)
    ok("bad IDR tick dropped: rupiah 1D change = 0 (not +6.7%)", A["idr"]["pct_usd"]["1D"], 0.0)
    ok("bad tick reported in notes", 1.0 if any("bad candle" in x for x in A["idr"]["notes"]) else 0.0, 1.0)
    ok("T-bills size = latest face value 7,381,670.6965 million", A["ust_bills"]["size_usd"], round(7381670.6965e6), tol=1e-12)
    ok("T-bills: no value change from face value", 0.0 if "value_change" not in A["ust_bills"] else 1.0, 0.0)

print("5. Where the money went: Fed accounts identity, TIC parsing, futures value")
import accounts  # noqa: E402
df = pd.DataFrame({"A": [10.0, 20.0], "B": [3.0, np.nan], "C": [1.0, 2.0]}, index=["2026:Q1", "2026:Q2"])
ok("group sum A + B - C, missing data counted as 0: 20 + 0 - 2 = 18", accounts._sum(df, ["A", "B", "-C"]).iloc[-1], 18.0)
with tempfile.TemporaryDirectory() as tmp:
    z = os.path.join(tmp, "z1"); os.makedirs(z)
    groups = json.load(open(os.path.join(HERE, "z1_groups.json")))
    g = groups["stocks"]
    codes = sorted({c.lstrip("-") for grp in g["issuers"] + g["holders"] for c in grp["codes"]} | {g["total_flow_code"]})
    rows = {c: [1000.0, 2000.0] for c in codes}
    pd.DataFrame({"date": ["2026:Q1", "2026:Q2"], **{c + ".Q": v for c, v in rows.items()}}).to_csv(os.path.join(z, g["table"] + ".csv"), index=False)
    pd.DataFrame({"date": ["2026:Q1", "2026:Q2"], g["level_code"] + ".Q": [100000.0, 110000.0]}).to_csv(os.path.join(z, g["level_table"] + ".csv"), index=False)
    for k in [k for k in groups if not k.startswith("_") and k != "stocks"]:
        groups.pop(k)
    real = accounts.HERE
    json.dump(groups, open(os.path.join(tmp, "z1_groups.json"), "w"))
    accounts.HERE = tmp
    try:
        st = accounts.build_z1(tmp)["stocks"]
    finally:
        accounts.HERE = real
    ok("stocks value change Q2 = 110,000 - 100,000 million = 10 billion", st["value_change"][-1], 10.0)
    ok("stocks money in Q2 = total flow 2,000 million = 2 billion", st["money_in"][-1], 2.0)
    ok("stocks price effect = 10 - 2 = 8 billion", st["price_effect"][-1], 8.0)
    tic = ("Table 1\n\ncountry\tcountry_code\tdate\tfor_lt_total_pos\tfor_lt_total_net\tfor_lt_total_valchg\n"
           "Grand Total\t99996\t2026-09\t1000\t50\t-20\nGrand Total\t99996\t2026-08\t970\t10\t5\n").encode()
    real_get = accounts._get
    accounts._get = lambda url, timeout=120: tic
    try:
        accounts.collect_tic(tmp, {})
    finally:
        accounts._get = real_get
    t = pd.read_csv(os.path.join(tmp, "tic.csv"))
    ok("TIC: 2 rows parsed", len(t), 2)
    ok("TIC: Sep 2026 net buying = 50", float(t[t["date"] == "2026-09"]["for_lt_total_net"].iloc[0]), 50.0)
    pd.DataFrame({"date": ["2026-11-10", "2026-11-17"], "code": ["088691"] * 2, "market": ["GOLD"] * 2, "units": ["100 oz"] * 2,
                  "oi": [1000, 1000], "group": ["Hedge funds (managed money)"] * 2, "long": [600, 700], "short": [100, 100]}
                 ).to_csv(os.path.join(tmp, "cftc.csv"), index=False)
    c = accounts.build_cftc(tmp, lambda sym, d: 4000.0)
    gold = [r for r in c if r["market"].startswith("Gold")][0]
    ok("futures net = 700 - 100 = 600 contracts", gold["net"], 600)
    ok("futures value = 600 x 100 oz x $4,000 = $0.24 billion", gold["net_usd_b"], 0.24)
    ok("futures 1-week change = +100 contracts = $0.04 billion", gold["chg1w_usd_b"], 0.04)

if fails:
    print(f"\n{len(fails)} check(s) FAILED: {fails}")
    sys.exit(1)
print("\nall checks passed")
