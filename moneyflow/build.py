"""
Build the Money Flow page into _site/moneyflow/ (index.html + data.json) from data/moneyflow/ and the
ETF flow and stablecoin files already in this repo.

    python moneyflow/build.py            # writes _site/moneyflow/
    python moneyflow/build.py OUTDIR     # writes OUTDIR/ instead (used by the checks)

Three measures per asset (see moneyflow/README.md for the full method and limits):
  1. Value change (USD): change in the asset's total market value = size x price change.
     Size comes from data (CoinGecko, DefiLlama, US Treasury) or from one dated figure written in
     assets.json with its source (an "anchor"), moved with the price since that date.
  2. Buy/sell pressure: Chaikin Money Flow over 20 trading days (CMF20) on the proxy ETF's daily candles.
  3. Fund flow (USD): money that entered or left funds: spot BTC/ETH ETFs (Farside), stablecoin supply change
     (DefiLlama), and for other assets one State Street SPDR ETF's daily change in shares outstanding x NAV,
     from the issuer's own history file (ssga.com).
"""
import json, os, shutil, sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data", "moneyflow")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "_site", "moneyflow")
PERIODS = {"1D": None, "1W": pd.DateOffset(weeks=1), "1M": pd.DateOffset(months=1),
           "3M": pd.DateOffset(months=3), "YTD": "ytd"}
SERIES_DAYS = 400      # daily history sent to the page per asset
WEEKS = 26             # columns in the rotation heatmap
BAD_TICKS = {}         # symbol -> dates of candles dropped by load_candles


def safe(sym):
    return sym.replace("^", "_").replace("=", "_").replace("/", "_")


def load_meta():
    p = os.path.join(DATA, "meta.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def load_candles(sym, meta, data_dir=DATA):
    """Daily candles indexed by date; drops the latest candle if it is a trading day still in progress."""
    p = os.path.join(data_dir, "prices", safe(sym) + ".csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, parse_dates=["date"]).set_index("date").sort_index()
    df = df[df["close"].notna() & (df["close"] > 0)]
    if meta.get(sym, {}).get("last_is_partial") and len(df):
        df = df.iloc[:-1]
    # Bad ticks: Yahoo sometimes reports a close outside that day's own high-low range (seen on IDR=X,
    # 27 Nov 2026: close 17,708 with low 18,286). Such candles are dropped, not repaired.
    hl = df["high"].notna() & df["low"].notna() & (df["high"] > 0) & (df["low"] > 0)
    bad = hl & ((df["close"] > df["high"] * 1.001) | (df["close"] < df["low"] * 0.999))
    BAD_TICKS[sym] = [d.strftime("%Y-%m-%d") for d in df.index[bad]]
    return df[~bad]


def asof(s, d):
    """Last value of series s on or before date d (NaN if none)."""
    s = s.dropna()
    s = s[s.index <= d]
    return s.iloc[-1] if len(s) else np.nan


def start_date(idx_last, prev_date, period):
    if period is None:
        return prev_date
    if period == "ytd":
        return pd.Timestamp(year=idx_last.year, month=1, day=1) - pd.Timedelta(days=1)
    return idx_last - period


def changes(s):
    """Percent change of a level series over each period, measured on its own last date."""
    s = s.dropna()
    out = {}
    if len(s) < 2:
        return {k: None for k in PERIODS}
    last_d, last = s.index[-1], s.iloc[-1]
    for k, p in PERIODS.items():
        base = asof(s, start_date(last_d, s.index[-2], p))
        out[k] = None if not np.isfinite(base) or base == 0 else float(last / base - 1)
    return out


def diffs(s):
    """Absolute change of a level series over each period."""
    s = s.dropna()
    if len(s) < 2:
        return {k: None for k in PERIODS}
    last_d, last = s.index[-1], s.iloc[-1]
    out = {}
    for k, p in PERIODS.items():
        base = asof(s, start_date(last_d, s.index[-2], p))
        out[k] = None if not np.isfinite(base) else float(last - base)
    return out


def sums(flow, last_d):
    """Sum of a daily flow series over each period ending on last_d, plus the first date covered."""
    flow = flow.dropna()
    flow = flow[flow.index <= last_d]
    out = {}
    if not len(flow):
        return {k: None for k in PERIODS}, None
    for k, p in PERIODS.items():
        if p is None:
            out[k] = float(flow.iloc[-1]) if flow.index[-1] == last_d else 0.0
            continue
        st = start_date(last_d, None, p)
        out[k] = float(flow[flow.index > st].sum())
    return out, flow.index[0]


def cmf(c, n=20):
    """Chaikin Money Flow: sum over n days of volume x close location, divided by sum of volume.
    Close location = ((close-low) - (high-close)) / (high-low), from -1 (closed at the low) to +1 (at the high)."""
    hl = (c["high"] - c["low"]).replace(0, np.nan)
    loc = (((c["close"] - c["low"]) - (c["high"] - c["close"])) / hl).fillna(0.0)
    mfv = loc * c["volume"]
    v = c["volume"].rolling(n).sum()
    return (mfv.rolling(n).sum() / v.replace(0, np.nan))


def issuer_flows(df):
    """Daily creation/redemption flow (USD) of one ETF from the issuer's daily file:
    flow_t = (shares_t - shares_prev) x NAV_t. The first day has no flow.
    Also returns the share of days where shares x NAV differs from total net assets by more than 0.5%
    (a consistency check on the issuer file)."""
    df = df.sort_values("date").drop_duplicates("date", keep="last").set_index("date")
    flow = (df["shares"].diff() * df["nav"]).dropna()
    bad = np.nan
    if "tna" in df and df["tna"].notna().any():
        t = df.dropna(subset=["tna"])
        bad = float(((t["shares"] * t["nav"] / t["tna"] - 1).abs() > 0.005).mean())
    return flow, bad


def to_usd(local, ccy, cfg, meta, data_dir=DATA):
    if ccy == "USD":
        return local
    fx = cfg["fx"][ccy]
    r = load_candles(fx["symbol"], meta, data_dir)["close"]
    r = r.reindex(local.index.union(r.index)).ffill().reindex(local.index)
    return local / r if fx["op"] == "div" else local * r


def fx_factor(ccy, d, cfg, meta, data_dir=DATA):
    """Multiply an amount in ccy by this to get USD, using the rate on or before date d."""
    fx = cfg["fx"][ccy]
    r = asof(load_candles(fx["symbol"], meta, data_dir)["close"], d)
    return 1.0 / r if fx["op"] == "div" else r


def rnd(x, nd=None, sig=8):
    """Round for the page: nd decimal places if given, else 'sig' significant digits (keeps 1/16000 exact)."""
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), nd) if nd is not None else float(f"{float(x):.{sig}g}")


def build(data_dir=DATA, out=OUT, root=ROOT):
    cfg = json.load(open(os.path.join(HERE, "assets.json")))
    meta = json.load(open(os.path.join(data_dir, "meta.json"))) if os.path.exists(os.path.join(data_dir, "meta.json")) else {}
    status = json.load(open(os.path.join(data_dir, "status.json"))) if os.path.exists(os.path.join(data_dir, "status.json")) else {}

    etf_meta_p = os.path.join(data_dir, "etf_meta.json")
    etf_meta = json.load(open(etf_meta_p)) if os.path.exists(etf_meta_p) else {}
    caps_path = os.path.join(data_dir, "crypto_caps.csv")
    caps = pd.read_csv(caps_path, parse_dates=["date"]).set_index("date").sort_index() if os.path.exists(caps_path) else None
    tre_path = os.path.join(data_dir, "treasury.csv")
    tre = pd.read_csv(tre_path, parse_dates=["date"]).set_index("date").sort_index() if os.path.exists(tre_path) else None
    stab_path = os.path.join(root, "data", "stablecoins", "daily.csv")
    stab = pd.read_csv(stab_path, parse_dates=["date"]).set_index("date")["total"].sort_index() if os.path.exists(stab_path) else None

    assets, weekly = [], {}
    for a in cfg["assets"]:
        row = {"id": a["id"], "name": a["name"], "class": a["class"], "price_symbol": a.get("price"),
               "proxy": a.get("proxy"), "ccy": a["ccy"], "notes": []}
        size_cfg = a.get("size")
        # ---- price (local and USD) ----
        if a.get("price"):
            c = load_candles(a["price"], meta, data_dir)
            if c is None or len(c) < 30:
                row["error"] = "no price data yet"
                assets.append(row)
                continue
            local = c["close"]
            if a.get("invert"):
                local = 1.0 / local
            usd = to_usd(local, a["ccy"], cfg, meta, data_dir) if not a.get("invert") else local
            row["as_of"] = local.index[-1].strftime("%Y-%m-%d")
            row["pct_local"] = changes(local)
            row["pct_usd"] = changes(usd)
            row["last_local"] = rnd(local.iloc[-1])
        else:
            local = usd = None

        # ---- size (USD) and value change ----
        size = None
        if size_cfg:
            t = size_cfg["type"]
            if t == "anchor":
                ad = pd.Timestamp(size_cfg["date"])
                v_usd = size_cfg["value"]
                if size_cfg["ccy"] != "USD":
                    v_usd = v_usd * fx_factor(size_cfg["ccy"], ad, cfg, meta, data_dir)
                p_anchor = asof(usd, ad)
                if np.isfinite(p_anchor) and usd.index[0] <= ad:
                    size = v_usd * usd / p_anchor
                    row["size_note"] = (f"{size_cfg['what']}: {size_cfg['value']:,.0f} {size_cfg['ccy']} on {size_cfg['date']} "
                                        f"(source: {size_cfg['source']}); moved with the price since then")
                else:
                    row["notes"].append("anchor date is outside the price history; no value change")
            elif t == "stock":
                size = size_cfg["units"] * size_cfg["oz_per_unit"] * usd
                row["size_note"] = f"{size_cfg['what']} x price (source: {size_cfg['source']})"
            elif t == "coingecko" and caps is not None and size_cfg["id"] in caps:
                size = caps[size_cfg["id"]].astype(float)
                row["size_note"] = size_cfg["what"]
            elif t == "stablecoins" and stab is not None:
                size = stab.astype(float)
                row["size_note"] = size_cfg["what"]
                row["as_of"] = size.index[-1].strftime("%Y-%m-%d")
                row["pct_usd"] = row["pct_local"] = changes(size)
            elif t == "treasury" and tre is not None:
                # Only the face value outstanding is published (monthly). Market value differs from face value
                # (long bonds with old low coupons trade well below 100), so no value change is computed.
                o = (tre[size_cfg["class"].lower() + "_musd"].astype(float) * 1e6).dropna()
                if len(o):
                    row["size_usd"] = rnd(o.iloc[-1], 0)
                    row["size_kind"] = "face value"
                    row["size_note"] = (f"{size_cfg['what']}: face value {o.iloc[-1] / 1e12:.2f} trillion USD at "
                                        f"{o.index[-1]:%Y-%m-%d}; market value is not published free, so no value change")
        if size is not None:
            size = size.dropna()
            if len(size):
                row["size_usd"] = rnd(size.iloc[-1], 0)
                row["value_change"] = diffs(size)

        # ---- buy/sell pressure (CMF20) ----
        src = a.get("proxy") or (a.get("price") if a.get("price") in ("BTC-USD", "ETH-USD") else None)
        cmf_s = None
        if src:
            pc = load_candles(src, meta, data_dir)
            if pc is not None and (pc["volume"] > 0).sum() > 40:
                cmf_s = cmf(pc).dropna()
                if len(cmf_s):
                    row["cmf"] = rnd(cmf_s.iloc[-1], 4)
                    row["cmf_1w_ago"] = rnd(asof(cmf_s, cmf_s.index[-1] - pd.Timedelta(days=7)), 4)
                    row["cmf_source"] = src
                    row["cmf_as_of"] = cmf_s.index[-1].strftime("%Y-%m-%d")

        # ---- fund flow (USD per day) ----
        flow, flow_src = None, None
        fspec = a.get("flow")
        if fspec and fspec.startswith("farside:"):
            p = os.path.join(root, "data", "etf", fspec.split(":")[1] + ".csv")
            if os.path.exists(p):
                f = pd.read_csv(p, parse_dates=["date"]).set_index("date").sort_index()
                flow = f["total"].astype(float) * 1e6
                flow_src = f"US spot {fspec.split(':')[1]} ETFs, all issuers (Farside Investors)"
        elif fspec == "stablecoins" and stab is not None:
            flow = stab.astype(float).diff().dropna()
            flow_src = "Net new USD stablecoin supply (DefiLlama)"
        elif a.get("flow_etf"):
            p = os.path.join(data_dir, "etf", a["flow_etf"] + ".csv")
            if os.path.exists(p):
                flow, bad = issuer_flows(pd.read_csv(p, parse_dates=["date"]))
                nm = etf_meta.get(a["flow_etf"], {}).get("fund_name", a["flow_etf"])
                flow_src = (f"{a['flow_etf']} ({nm}): daily change in shares outstanding x NAV, from the issuer's "
                            f"file on ssga.com")
                if np.isfinite(bad) and bad > 0.01:
                    row["notes"].append(f"issuer file: shares x NAV differs from total net assets on {bad:.0%} of days")
        if flow is not None and len(flow):
            end = flow.index[-1]
            s, first = sums(flow, end)
            row["fund_flow"] = s
            row["flow_since"] = first.strftime("%Y-%m-%d")
            row["flow_as_of"] = end.strftime("%Y-%m-%d")
            row["flow_source"] = flow_src
            row["flow_label"] = a.get("flow_etf") or {"farside:BTC": "BTC ETFs", "farside:ETH": "ETH ETFs",
                                                     "stablecoins": "stablecoins"}.get(fspec, fspec)
        elif a.get("flow_etf"):
            row["flow_source"] = f"{a['flow_etf']} issuer file not downloaded yet"

        # ---- weekly USD change for the rotation heatmap ----
        lvl = usd if usd is not None else size
        if lvl is not None and len(lvl) > 10:
            w = lvl.resample("W-FRI").last().pct_change().dropna().iloc[-WEEKS:]
            weekly[a["id"]] = {d.strftime("%Y-%m-%d"): rnd(v, sig=5) for d, v in w.items()}

        # ---- series for the detail chart ----
        base = usd if usd is not None else size
        if base is not None:
            base = base.iloc[-SERIES_DAYS:]
            ser = {"d": [d.strftime("%Y-%m-%d") for d in base.index], "p": [rnd(v) for v in base]}
            if cmf_s is not None:
                ser["cmf"] = [rnd(asof(cmf_s, d), 4) for d in base.index]
            if flow is not None:
                fl = flow[flow.index >= base.index[0]]
                ser["fd"] = [d.strftime("%Y-%m-%d") for d in fl.index]
                ser["f"] = [rnd(v, 0) for v in fl]
            row["series"] = ser
        bad = sorted({d for sym in (a.get("price"), a.get("proxy")) if sym for d in BAD_TICKS.get(sym, [])})
        if bad:
            row["notes"].append(f"dropped {len(bad)} bad candle(s) (close outside the day's high-low): {', '.join(bad[-5:])}")
        assets.append(row)

    # ---- fund flow by class (sums of distinct funds, so they can be added) ----
    classes = {}
    for r in assets:
        ff = r.get("fund_flow")
        if not ff:
            continue
        c = classes.setdefault(r["class"], {k: 0.0 for k in PERIODS} | {"assets": []})
        for k in PERIODS:
            c[k] += ff[k] or 0.0
        c["assets"].append(r["id"])

    def price_fn(sym, d):
        """USD close of a Yahoo symbol on or before date d; '1/SYM' = inverse (e.g. USD per yen)."""
        inv = sym.startswith("1/")
        c = load_candles(sym[2:] if inv else sym, meta, data_dir)
        if c is None:
            return np.nan
        v = asof(c["close"], d)
        return 1.0 / v if inv and np.isfinite(v) and v else v

    acc = accounts.build(data_dir, price_fn)
    all_weeks = sorted({d for w in weekly.values() for d in w})[-WEEKS:]
    out_json = {"built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
                "collected_utc": status.get("run_utc"), "status": status,
                "periods": list(PERIODS), "assets": assets, "class_flows": classes,
                "weeks": all_weeks, "weekly": weekly, "accounts": acc}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "data.json"), "w") as f:
        json.dump(out_json, f, separators=(",", ":"), allow_nan=False)
    shutil.copy(os.path.join(HERE, "index.html"), os.path.join(out, "index.html"))
    print(f"built {out}: {len(assets)} assets, {sum(1 for a in assets if 'error' not in a)} with prices")
    return out_json


if __name__ == "__main__":
    build()
