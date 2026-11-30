"""
"Where the money went": the complete flow accounts that are published free, downloaded and summarised.

Three sources, each complete for what it covers:
  1. Federal Reserve Financial Accounts of the United States (Z.1), quarterly, about 10 weeks after the quarter.
     For each instrument (stocks, Treasuries, money market funds, bank deposits) it lists every sector that
     created new units and every sector that bought them. Total created = total bought (an accounting identity),
     apart from a statistical discrepancy. For stocks it also gives the market value, so value change can be
     split into money that came in and price change.
       source: https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip
       stored: data/moneyflow/z1/<table>.csv and <table>.txt (the Fed's data dictionary for that table)
  2. US Treasury International Capital (TIC), table SLT 1, monthly, about 6 weeks after the month.
     Foreign holdings of US securities by country, with net purchases (real money) and valuation change
     (price) for Treasuries, agency bonds, corporate bonds and stocks.
       source: https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table1.txt
       stored: data/moneyflow/tic.csv
  3. CFTC Commitments of Traders, weekly (Tuesday positions, published Friday): net futures positions of
     hedge funds and asset managers in gold, silver, oil, copper, euro, yen, S&P 500 and 10-year Treasury futures.
       source: publicreporting.cftc.gov datasets 72hh-3qpy (disaggregated) and gpe5-46if (financial futures)
       stored: data/moneyflow/cftc.csv

    collect(out_dir, status)   download (called by collect.py)
    build(data_dir, price_fn)  summary dict for the page (called by build.py)
"""
import csv, io, json, os, re, time, urllib.parse, urllib.request, zipfile
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
Z1_URL = "https://www.federalreserve.gov/releases/z1/current/z1_csv_files.zip"
TIC_URL = "https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table1.txt"
CFTC = {"disagg": "https://publicreporting.cftc.gov/resource/72hh-3qpy.json",
        "tff": "https://publicreporting.cftc.gov/resource/gpe5-46if.json"}
# Futures tracked. code = CFTC contract market code. mult x price = USD value of one contract.
# price: Yahoo symbol from data/moneyflow/prices, and how to turn its close into USD per contract unit.
FUTURES = [
    {"code": "088691", "name": "Gold (COMEX)", "set": "disagg", "mult": 100, "unit": "troy oz", "price": "GC=F"},
    {"code": "084691", "name": "Silver (COMEX)", "set": "disagg", "mult": 5000, "unit": "troy oz", "price": "SI=F"},
    {"code": "067651", "name": "Crude oil WTI (NYMEX)", "set": "disagg", "mult": 1000, "unit": "barrels", "price": "CL=F"},
    {"code": "085692", "name": "Copper (COMEX)", "set": "disagg", "mult": 25000, "unit": "pounds", "price": "HG=F"},
    {"code": "099741", "name": "Euro (CME)", "set": "tff", "mult": 125000, "unit": "euros", "price": "EURUSD=X"},
    {"code": "097741", "name": "Japanese yen (CME)", "set": "tff", "mult": 12500000, "unit": "yen", "price": "1/JPY=X"},
    {"code": "13874A", "name": "S&P 500 e-mini (CME)", "set": "tff", "mult": 50, "unit": "x index", "price": "^GSPC"},
    {"code": "043602", "name": "10-year Treasury note (CBOT)", "set": "tff", "mult": 100000, "unit": "USD face value", "price": None},
]
GROUPS = {"disagg": [("Hedge funds (managed money)", "m_money_positions_long_all", "m_money_positions_short_all")],
          "tff": [("Hedge funds (leveraged funds)", "lev_money_positions_long", "lev_money_positions_short"),
                  ("Asset managers", "asset_mgr_positions_long", "asset_mgr_positions_short")]}


def _get(url, timeout=120):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ------------------------------------------------------------------ collect
def collect_z1(out_dir, status):
    groups = json.load(open(os.path.join(HERE, "z1_groups.json")))
    tables = set()
    for k, g in groups.items():
        if k.startswith("_"):
            continue
        tables.add(g["table"])
        if g.get("level_table"):
            tables.add(g["level_table"])
    zdir = os.path.join(out_dir, "z1")
    os.makedirs(zdir, exist_ok=True)
    z = zipfile.ZipFile(io.BytesIO(_get(Z1_URL)))
    names = set(z.namelist())
    last = None
    for t in sorted(tables):
        for src, dst in [(f"csv/{t}.csv", f"{t}.csv"), (f"data_dictionary/{t}.txt", f"{t}.txt")]:
            if src not in names:
                raise ValueError(f"{src} not in the Z.1 zip; the Fed may have renamed its tables")
            open(os.path.join(zdir, dst), "wb").write(z.read(src))
        last = pd.read_csv(os.path.join(zdir, f"{t}.csv"), usecols=[0]).iloc[-1, 0]
    status["z1"] = {"ok": True, "tables": sorted(tables), "last_quarter": last}
    print(f"  Z.1: {len(tables)} tables, last quarter {last}")


def collect_tic(out_dir, status):
    lines = _get(TIC_URL).decode("utf-8", "replace").splitlines()
    hdr = next(i for i, l in enumerate(lines) if l.startswith("country\tcountry_code\tdate"))
    cols = lines[hdr].split("\t")
    rows = []
    for l in lines[hdr + 1:]:
        p = l.split("\t")
        if len(p) < len(cols) or not re.match(r"^\d{4}-\d{2}$", p[2].strip()):
            continue
        rows.append([x.strip() for x in p[:len(cols)]])
    df = pd.DataFrame(rows, columns=[c.strip() for c in cols])
    path = os.path.join(out_dir, "tic.csv")
    if os.path.exists(path):          # keep months that a newer file no longer lists; newer values win
        old = pd.read_csv(path, dtype=str)
        df = pd.concat([old, df]).drop_duplicates(["country", "date"], keep="last")
    df.sort_values(["country", "date"]).to_csv(path, index=False)
    status["tic"] = {"ok": True, "rows": len(df), "last_month": df["date"].max()}
    print(f"  TIC: {len(df)} rows, last month {df['date'].max()}")


def collect_cftc(out_dir, status):
    rows = []
    for ds in ("disagg", "tff"):
        codes = [f["code"] for f in FUTURES if f["set"] == ds]
        fields = ["report_date_as_yyyy_mm_dd", "cftc_contract_market_code", "market_and_exchange_names",
                  "contract_units", "open_interest_all"] + [x for g in GROUPS[ds] for x in g[1:]]
        where = "cftc_contract_market_code in(" + ",".join(f"'{c}'" for c in codes) + ")"
        q = {"$select": ",".join(fields), "$where": where, "$order": "report_date_as_yyyy_mm_dd", "$limit": "50000"}
        raw = json.loads(_get(CFTC[ds] + "?" + urllib.parse.urlencode(q)))
        for r in raw:
            for name, lf, sf in GROUPS[ds]:
                rows.append({"date": r["report_date_as_yyyy_mm_dd"][:10], "code": r["cftc_contract_market_code"],
                             "market": " ".join(r["market_and_exchange_names"].split()),
                             "units": " ".join((r.get("contract_units") or "").split()),
                             "oi": r.get("open_interest_all"), "group": name,
                             "long": r.get(lf), "short": r.get(sf)})
        time.sleep(1)
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(out_dir, "cftc.csv"), index=False)
    found = sorted(df["code"].unique())
    missing = [f["code"] for f in FUTURES if f["code"] not in found]
    status["cftc"] = {"ok": not missing, "rows": len(df), "last": df["date"].max(), "missing_codes": missing,
                      "markets": sorted(df.drop_duplicates("code")[["code", "market", "units"]].astype(str)
                                        .apply(" | ".join, axis=1))}
    print(f"  CFTC: {len(df)} rows, last {df['date'].max()}, missing codes {missing}")


def collect(out_dir, status):
    for name, fn in [("z1", collect_z1), ("tic", collect_tic), ("cftc", collect_cftc)]:
        print(name)
        try:
            fn(out_dir, status)
        except Exception as e:
            status[name] = {"ok": False, "error": repr(e)[:300]}
            print(f"  {name} FAILED {e!r}"[:300])


# ------------------------------------------------------------------ build
def _z1_table(zdir, t):
    df = pd.read_csv(os.path.join(zdir, f"{t}.csv"))
    df = df.loc[:, ~df.columns.duplicated()].set_index("date")
    df.columns = [c.replace(".Q", "") for c in df.columns]
    return df.apply(pd.to_numeric, errors="coerce")          # "ND" (no data) -> NaN


def _sum(df, codes):
    s = pd.Series(0.0, index=df.index)
    for c in codes:
        neg = c.startswith("-")
        c = c.lstrip("-")
        if c not in df:
            raise KeyError(f"Z.1 series {c} not found")
        s = s + (-1 if neg else 1) * df[c].fillna(0.0)
    return s


def build_z1(data_dir, n_quarters=8):
    zdir = os.path.join(data_dir, "z1")
    if not os.path.isdir(zdir):
        return None
    groups = json.load(open(os.path.join(HERE, "z1_groups.json")))
    out = {}
    for k, g in groups.items():
        if k.startswith("_"):
            continue
        df = _z1_table(zdir, g["table"]).iloc[-n_quarters:]
        q = list(df.index)
        conv = lambda v: [round(x / 1e3, 2) for x in v]        # millions -> billions USD
        iss = [{"label": x["label"], "v": conv(_sum(df, x["codes"]))} for x in g["issuers"]]
        hol = [{"label": x["label"], "v": conv(_sum(df, x["codes"]))} for x in g["holders"]]
        ti = np.sum([x["v"] for x in iss], axis=0)
        th = np.sum([x["v"] for x in hol], axis=0)
        item = {"title": g["title"], "quarters": q, "issuers": iss, "holders": hol,
                "issued_total": [round(v, 2) for v in ti], "bought_total": [round(v, 2) for v in th],
                "gap": [round(a - b, 2) for a, b in zip(ti, th)]}
        if g.get("level_table"):
            lv = _z1_table(zdir, g["level_table"])[g["level_code"]]
            fl = _z1_table(zdir, g["table"])[g["total_flow_code"]]
            dv = lv.diff()
            item["value_change"] = conv(dv.reindex(q))
            item["money_in"] = conv(fl.reindex(q))
            item["price_effect"] = conv((dv - fl).reindex(q))
            item["value_level"] = conv(lv.reindex(q))
        out[k] = item
    return out


def build_tic(data_dir, top=14):
    p = os.path.join(data_dir, "tic.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p)
    num = [c for c in df.columns if c.startswith("for_lt_")]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    months = sorted(df["date"].unique())[-12:]
    last = months[-1]
    cats = [("total", "All US long-term securities"), ("treas", "US Treasuries"), ("agcy", "US agency bonds"),
            ("corp", "US corporate bonds"), ("eqty", "US stocks")]

    def series(country):
        g = df[(df["country"] == country) & (df["date"].isin(months))].set_index("date").reindex(months)
        return {c: {"holdings": round(float(g[f"for_lt_{c}_pos"].iloc[-1]) / 1e3, 1),
                    "net": [None if pd.isna(v) else round(v / 1e3, 2) for v in g[f"for_lt_{c}_net"]],
                    "valchg": [None if pd.isna(v) else round(v / 1e3, 2) for v in g[f"for_lt_{c}_valchg"]]}
                for c, _ in cats}
    agg = {"Grand Total": "All foreigners", "Of Which: Foreign Official": "Foreign governments and central banks",
           "Of Which: Foreign Non-Official": "Foreign private investors"}
    totals = {lab: series(c) for c, lab in agg.items() if c in set(df["country"])}
    skip = re.compile(r"^(Grand Total|All Countries|Total |Of Which|Memo|International|Country Unknown)")
    cur = df[(df["date"].isin(months)) & ~df["country"].str.match(skip)]
    by = cur.groupby("country")
    rank = cur[cur["date"] == last].set_index("country")["for_lt_total_pos"].sort_values(ascending=False)
    keep = list(rank.index[:top]) + [c for c in ["Indonesia"] if c in rank.index and c not in rank.index[:top]]
    countries = []
    for c in keep:
        g = by.get_group(c)
        countries.append({"country": c, "holdings": round(float(rank[c]) / 1e3, 1),
                          "net12": {k: round(float(g[f"for_lt_{k}_net"].sum()) / 1e3, 2) for k, _ in cats},
                          "val12": {k: round(float(g[f"for_lt_{k}_valchg"].sum()) / 1e3, 2) for k, _ in cats}})
    return {"months": months, "categories": cats, "totals": totals, "countries": countries}


def build_cftc(data_dir, price_fn):
    p = os.path.join(data_dir, "cftc.csv")
    if not os.path.exists(p):
        return None
    df = pd.read_csv(p, dtype={"code": str})
    df["date"] = pd.to_datetime(df["date"])
    df["net"] = pd.to_numeric(df["long"], errors="coerce") - pd.to_numeric(df["short"], errors="coerce")
    out = []
    for f in FUTURES:
        g0 = df[df["code"] == f["code"]]
        if not len(g0):
            continue
        for grp, g in g0.groupby("group", sort=False):
            g = g.sort_values("date").set_index("date")
            last_d = g.index[-1]
            px = price_fn(f["price"], last_d) if f["price"] else 1.0
            usd = lambda n: None if n is None or not np.isfinite(n) or not np.isfinite(px) else round(n * f["mult"] * px / 1e9, 3)
            net = g["net"]
            ch = lambda w: float(net.iloc[-1] - net.iloc[-1 - w]) if len(net) > w else None
            out.append({"market": f["name"], "group": grp, "date": last_d.strftime("%Y-%m-%d"),
                        "units": g["units"].iloc[-1], "net": int(net.iloc[-1]), "oi": int(pd.to_numeric(g["oi"]).iloc[-1]),
                        "chg1w": ch(1), "chg4w": ch(4), "net_usd_b": usd(float(net.iloc[-1])),
                        "chg1w_usd_b": usd(ch(1)), "chg4w_usd_b": usd(ch(4)),
                        "usd_basis": ("face value" if not f["price"] else f"{f['mult']:,} {f['unit']} x {f['price']} close"),
                        "hist": [[d.strftime("%Y-%m-%d"), int(v)] for d, v in net.iloc[-104:].items()]})
    return out


def build(data_dir, price_fn):
    res = {}
    for name, fn in [("z1", lambda: build_z1(data_dir)), ("tic", lambda: build_tic(data_dir)),
                     ("cftc", lambda: build_cftc(data_dir, price_fn))]:
        try:
            res[name] = fn()
        except Exception as e:
            res[name] = {"error": repr(e)[:300]}
            print(f"  accounts/{name} FAILED {e!r}"[:300])
    return res
