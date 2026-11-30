import json, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
out = {}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
            b = r.read(); return {"status": r.status, "type": r.headers.get("Content-Type"), "len": len(b), "head": b[:300].decode("latin-1")}
    except Exception as e:
        return "ERR " + repr(e)[:200]
for t in ["spy", "gld", "fez", "bil"]:
    for base in ["https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-%s.xlsx",
                 "https://www.ssga.com/us/en/individual/etfs/library-content/products/fund-data/etfs/us/navhist-us-en-%s.xlsx"]:
        out[base % t] = get(base % t)
ish = {"EEM": "239637/ishares-msci-emerging-markets-etf", "TLT": "239454/ishares-20-year-treasury-bond-etf",
       "SLV": "239855/ishares-silver-trust-fund"}
for t, p in ish.items():
    u = f"https://www.ishares.com/us/products/{p}/1521942788811.ajax?fileType=xls&fileName={t}_fund&dataType=fund"
    out[u] = get(u)
out["gld_spdrgold"] = get("https://www.spdrgoldshares.com/assets/dynamic/GLD/GLD_US_archive_EN.csv")
out["gld_api"] = get("https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en")
out["fred_dl"] = get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=WRMFNS")
json.dump(out, open("moneyflow/probe2.json", "w"), indent=1)
