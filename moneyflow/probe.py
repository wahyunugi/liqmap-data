"""Temporary probe: which free data sources answer from a GitHub Actions runner."""
import json, time, traceback, urllib.request, io
out = {}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}

def get(url, n=600):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read()
        return r.status, b

def t(name, fn):
    try:
        out[name] = fn()
    except Exception as e:
        out[name] = "ERR " + repr(e)[:300]

SYMS = ["^GSPC","^NDX","^STOXX50E","^N225","^HSI","^JKSE","^NSEI","EEM","TLT","BIL","LQD","HYG","DX-Y.NYB","IDR=X",
        "EURUSD=X","JPY=X","CNY=X","GC=F","SI=F","CL=F","HG=F","VNQ","BTC-USD","ETH-USD","SPY","QQQ","FEZ","EWJ","FXI",
        "EIDO","INDA","UUP","FXE","FXY","GLD","SLV","USO","CPER"]
def yahoo_chart():
    res = {}
    for s in SYMS:
        try:
            st, b = get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(s)}?range=2y&interval=1d")
            j = json.loads(b)["chart"]["result"][0]
            ts = j["timestamp"]; q = j["indicators"]["quote"][0]
            vol = [v for v in q["volume"] if v]
            res[s] = {"n": len(ts), "last": time.strftime("%Y-%m-%d", time.gmtime(ts[-1])), "close": q["close"][-1],
                      "vol_nonzero": len(vol), "cur": j["meta"].get("currency")}
        except Exception as e:
            res[s] = "ERR " + repr(e)[:200]
        time.sleep(0.4)
    return res
import urllib.parse
t("yahoo_chart", yahoo_chart)

def yf_test():
    import yfinance as yf
    r = {"version": yf.__version__}
    for s in ["GLD", "SPY", "EIDO", "TLT"]:
        try:
            tk = yf.Ticker(s); info = tk.info
            r[s] = {k: info.get(k) for k in ["sharesOutstanding", "totalAssets", "impliedSharesOutstanding", "navPrice", "marketCap"]}
            try:
                sh = tk.get_shares_full(start="2025-06-01")
                r[s]["shares_full_n"] = None if sh is None else len(sh)
                r[s]["shares_full_tail"] = None if sh is None else {str(k): int(v) for k, v in sh.tail(3).items()}
            except Exception as e:
                r[s]["shares_full"] = "ERR " + repr(e)[:200]
        except Exception as e:
            r[s] = "ERR " + repr(e)[:200]
    return r
t("yfinance", yf_test)

def stooq():
    st, b = get("https://stooq.com/q/d/l/?s=^spx&i=d")
    return b[:200].decode("utf-8", "replace")
t("stooq", stooq)

def fred():
    r = {}
    for sid in ["WRMFNS", "WIMFNS", "MMMFFAQ027S", "DTWEXBGS", "WRMFSL"]:
        try:
            st, b = get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")
            lines = b.decode().strip().splitlines()
            r[sid] = {"n": len(lines), "head": lines[0], "tail": lines[-2:]}
        except Exception as e:
            r[sid] = "ERR " + repr(e)[:200]
    return r
t("fred", fred)

def gecko():
    st, b = get("https://api.coingecko.com/api/v3/coins/bitcoin/market_chart?vs_currency=usd&days=365&interval=daily")
    j = json.loads(b); return {"n": len(j["market_caps"]), "last": j["market_caps"][-1]}
t("coingecko", gecko)

def gld():
    st, b = get("https://www.spdrgoldshares.com/assets/dynamic/GLD/GLD_US_archive_EN.csv")
    lines = b.decode("utf-8", "replace").splitlines()
    return {"n": len(lines), "head": lines[:3], "tail": lines[-3:]}
t("gld_archive", gld)

def ishares_slv():
    st, b = get("https://www.ishares.com/us/products/239855/ishares-silver-trust-fund/1467271812596.ajax?fileType=csv&fileName=SLV_holdings&dataType=fund")
    return b[:800].decode("utf-8", "replace")
t("ishares_slv", ishares_slv)

def treasury():
    st, b = get("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/debt/mspd/mspd_table_1?sort=-record_date&page[size]=3")
    return json.loads(b)["data"][:3]
t("treasury", treasury)

json.dump(out, open("moneyflow/probe_result.json", "w"), indent=1, default=str)
print(json.dumps(out, indent=1, default=str)[:3000])
