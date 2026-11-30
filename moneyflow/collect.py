"""
Money flow collector: downloads the raw data for the 25 assets in moneyflow/assets.json and stores it in
data/moneyflow/. Old rows are never deleted; a row with the same date is replaced by the newer download
(sources revise the latest day while a market is open).

What it downloads (all free, no API key):
  1. Daily candles (open, high, low, close, volume) from Yahoo Finance chart API, for every price symbol,
     every proxy ETF and every currency used for conversion. First run: 5 years. Later runs: last 3 months.
     -> data/moneyflow/prices/<symbol>.csv   (+ "partial" flag in data/moneyflow/meta.json when the
        latest candle is a trading day that has not closed yet)
  2. ETF snapshot from Yahoo Finance (via yfinance): shares outstanding, total assets, NAV, for each proxy ETF.
     Yahoo gives only today's value, no history, so the history starts on the first run and grows every run.
     -> data/moneyflow/etf_snapshots.csv
  3. Bitcoin and Ethereum market cap, daily, from CoinGecko (last 365 days each run).
     -> data/moneyflow/crypto_caps.csv
  4. US Treasury marketable bills and bonds outstanding, monthly, from the US Treasury Fiscal Data API.
     -> data/moneyflow/treasury.csv

Already collected elsewhere in this repo and reused by build.py (not downloaded here):
  data/etf/BTC.csv, data/etf/ETH.csv   spot Bitcoin / Ether ETF daily flows (Farside)
  data/stablecoins/daily.csv           USD stablecoin supply (DefiLlama)

Each source is independent: one failing does not stop the others. A summary is written to
data/moneyflow/status.json, and the script exits with code 1 only if price downloads failed for more than
a quarter of the symbols.

    python moneyflow/collect.py
"""
import csv, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "data", "moneyflow")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0 Safari/537.36"}
NOW = datetime.now(timezone.utc)


def get_json(url, timeout=40, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except Exception as e:  # network errors, 429, bad JSON
            last = e
            time.sleep(3 * (i + 1))
    raise last


def safe(sym):
    return sym.replace("^", "_").replace("=", "_").replace("/", "_")


def read_rows(path, key):
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as f:
        return {r[key]: r for r in csv.DictReader(f)}


def write_rows(path, rows, fields, key):
    tmp = path + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for k in sorted(rows):
            w.writerow({c: rows[k].get(c, "") for c in fields})
    os.replace(tmp, path)


def symbols(cfg):
    s = set()
    for a in cfg["assets"]:
        if a.get("price"):
            s.add(a["price"])
        if a.get("proxy"):
            s.add(a["proxy"])
    for v in cfg["fx"].values():
        if v:
            s.add(v["symbol"])
    return sorted(s)


def fetch_prices(syms, status):
    pdir = os.path.join(OUT, "prices")
    os.makedirs(pdir, exist_ok=True)
    meta_path = os.path.join(OUT, "meta.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    fails = []
    for s in syms:
        path = os.path.join(pdir, safe(s) + ".csv")
        rng = "3mo" if os.path.exists(path) else "5y"
        try:
            j = get_json("https://query1.finance.yahoo.com/v8/finance/chart/"
                         f"{urllib.parse.quote(s)}?range={rng}&interval=1d&includePrePost=false")
            res = j["chart"]["result"][0]
            m = res["meta"]
            tz_off = m.get("gmtoffset", 0)
            ts = res.get("timestamp") or []
            q = res["indicators"]["quote"][0]
            rows = read_rows(path, "date")
            n_new = 0
            for i, t in enumerate(ts):
                c = q["close"][i]
                if c is None:
                    continue
                # Candle date in the exchange's own time zone (a Tokyo candle at 00:00 UTC is that Tokyo day).
                d = datetime.fromtimestamp(t + tz_off, timezone.utc).strftime("%Y-%m-%d")
                rows[d] = {"date": d, "open": q["open"][i], "high": q["high"][i], "low": q["low"][i],
                           "close": c, "volume": q["volume"][i] or 0}
                n_new += 1
            write_rows(path, rows, ["date", "open", "high", "low", "close", "volume"], "date")
            per = (m.get("currentTradingPeriod") or {}).get("regular") or {}
            start, end = per.get("start"), per.get("end")
            now = NOW.timestamp()
            last_d = max(rows) if rows else None
            trade_day = (datetime.fromtimestamp(start + tz_off, timezone.utc).strftime("%Y-%m-%d")
                         if start else None)
            partial = bool(start and end and start <= now < end and last_d == trade_day)
            meta[s] = {"fetched_utc": NOW.strftime("%Y-%m-%dT%H:%MZ"), "currency": m.get("currency"),
                       "exchange_tz": m.get("exchangeTimezoneName"), "last_date": last_d,
                       "last_is_partial": partial, "rows": len(rows)}
            print(f"  {s:10s} {rng:3s} {n_new:4d} candles, last {last_d}{' (in progress)' if partial else ''}")
        except Exception as e:
            fails.append(s)
            print(f"  {s:10s} FAILED {e!r}"[:200])
        time.sleep(0.5)
    json.dump(meta, open(meta_path, "w"), indent=1, sort_keys=True)
    status["prices"] = {"ok": len(syms) - len(fails), "failed": fails}
    return fails


def fetch_etf_snapshots(cfg, status):
    import yfinance as yf
    tickers = sorted({a["proxy"] for a in cfg["assets"] if a.get("proxy")})
    path = os.path.join(OUT, "etf_snapshots.csv")
    key = "key"
    rows = read_rows(path, key)
    day = NOW.strftime("%Y-%m-%d")
    got, fails = 0, []
    for t in tickers:
        try:
            info = yf.Ticker(t).info
            shares, aum, nav = info.get("sharesOutstanding"), info.get("totalAssets"), info.get("navPrice")
            price = info.get("regularMarketPreviousClose") if NOW.hour < 21 else info.get("regularMarketPrice")
            if not (shares or aum):
                raise ValueError("no shares or total assets in Yahoo info")
            k = f"{day}|{t}"
            rows[k] = {"key": k, "snap_date": day, "snap_utc": NOW.strftime("%Y-%m-%dT%H:%MZ"), "ticker": t,
                       "shares": shares or "", "aum": aum or "", "nav": nav or "", "price": price or ""}
            got += 1
        except Exception as e:
            fails.append(t)
            print(f"  ETF {t} FAILED {e!r}"[:200])
        time.sleep(0.7)
    write_rows(path, rows, ["key", "snap_date", "snap_utc", "ticker", "shares", "aum", "nav", "price"], key)
    status["etf_snapshots"] = {"ok": got, "failed": fails}
    print(f"  ETF snapshots: {got} ok, {len(fails)} failed")


def fetch_crypto_caps(cfg, status):
    ids = [a["size"]["id"] for a in cfg["assets"] if (a.get("size") or {}).get("type") == "coingecko"]
    path = os.path.join(OUT, "crypto_caps.csv")
    rows = read_rows(path, "date")
    for cid in ids:
        j = get_json(f"https://api.coingecko.com/api/v3/coins/{cid}/market_chart?vs_currency=usd&days=365&interval=daily")
        for t, v in j["market_caps"]:
            d = datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m-%d")
            rows.setdefault(d, {"date": d})[cid] = round(v)
        time.sleep(6)   # CoinGecko free tier: keep well under the rate limit
    write_rows(path, rows, ["date"] + ids, "date")
    status["crypto_caps"] = {"ok": True, "last": max(rows)}
    print(f"  crypto caps: {len(rows)} days, last {max(rows)}")


def fetch_treasury(status):
    url = ("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/mspd_table_1"
           "?fields=record_date,security_type_desc,security_class_desc,total_mil_amt"
           "&filter=security_type_desc:eq:Marketable&sort=-record_date&page[size]=400")
    j = get_json(url)
    path = os.path.join(OUT, "treasury.csv")
    rows = read_rows(path, "date")
    for r in j["data"]:
        cls = r["security_class_desc"]
        if cls not in ("Bills", "Bonds"):
            continue
        rows.setdefault(r["record_date"], {"date": r["record_date"]})[cls.lower() + "_musd"] = r["total_mil_amt"]
    write_rows(path, rows, ["date", "bills_musd", "bonds_musd"], "date")
    status["treasury"] = {"ok": True, "last": max(rows)}
    print(f"  treasury: {len(rows)} months, last {max(rows)}")


def main():
    cfg = json.load(open(os.path.join(HERE, "assets.json")))
    os.makedirs(OUT, exist_ok=True)
    status = {"run_utc": NOW.strftime("%Y-%m-%dT%H:%MZ")}
    syms = symbols(cfg)
    print(f"prices ({len(syms)} symbols)")
    fails = fetch_prices(syms, status)
    for name, fn in [("etf_snapshots", lambda: fetch_etf_snapshots(cfg, status)),
                     ("crypto_caps", lambda: fetch_crypto_caps(cfg, status)),
                     ("treasury", lambda: fetch_treasury(status))]:
        print(name)
        try:
            fn()
        except Exception as e:
            status[name] = {"ok": False, "error": repr(e)[:300]}
            print(f"  {name} FAILED {e!r}"[:300])
    json.dump(status, open(os.path.join(OUT, "status.json"), "w"), indent=1)
    if len(fails) > len(syms) / 4:
        print(f"::error::price download failed for {len(fails)} of {len(syms)} symbols")
        sys.exit(1)


if __name__ == "__main__":
    main()
