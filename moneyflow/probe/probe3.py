"""Temporary probe: which 'complete flow' sources answer from GitHub Actions, and what their files look like."""
import json, os, re, urllib.parse, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/json,*/*"}
OUT = "moneyflow/probe"
res = {}

def get(u, timeout=90):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type"), r.read()

def links(page, pat):
    st, ct, b = get(page)
    html = b.decode("utf-8", "replace")
    found = sorted({urllib.parse.urljoin(page, m) for m in re.findall(r'href="([^"]+)"', html) if re.search(pat, m, re.I)})
    return found

def save(name, u, maxb=6_000_000):
    try:
        st, ct, b = get(u)
        info = {"url": u, "status": st, "type": ct, "len": len(b), "head": b[:200].decode("latin-1")}
        if len(b) <= maxb:
            open(os.path.join(OUT, name), "wb").write(b); info["saved"] = name
        return info
    except Exception as e:
        return {"url": u, "err": repr(e)[:200]}

for key, page, pat in [
    ("ici_mmf", "https://www.ici.org/research/stats/mmf", r"\.(xls|xlsx|csv)"),
    ("ici_combined", "https://www.ici.org/research/stats/combined_flows", r"\.(xls|xlsx|csv)"),
    ("ici_flows", "https://www.ici.org/research/stats/flows", r"\.(xls|xlsx|csv)"),
    ("fed_z1", "https://www.federalreserve.gov/releases/z1/default.htm", r"\.(zip|csv)"),
    ("tic_a", "https://home.treasury.gov/data/treasury-international-capital-tic-system-home-page/tic-forms-instructions/securities-a-us-transactions-with-foreign-residents-in-long-term-securities", r"\.(csv|txt|xls|xlsx)"),
]:
    try:
        L = links(page, pat); res[key] = {"links": L[:40]}
        for i, u in enumerate(L[:6]):
            ext = u.split("?")[0].rsplit(".", 1)[-1][:5]
            res[key][f"file{i}"] = save(f"{key}_{i}.{ext}", u, maxb=(2_000_000 if key != "fed_z1" else 30_000_000))
    except Exception as e:
        res[key] = "ERR " + repr(e)[:200]

def j(u):
    try:
        st, ct, b = get(u); return {"status": st, "head": b[:700].decode("utf-8", "replace")}
    except Exception as e:
        return "ERR " + repr(e)[:200]

w = urllib.parse.quote("upper(market_and_exchange_names) like '%GOLD - COMMODITY EXCHANGE%'")
res["cftc_disagg"] = j(f"https://publicreporting.cftc.gov/resource/72hh-3qpy.json?$limit=2&$order=report_date_as_yyyy_mm_dd%20DESC&$where={w}")
w2 = urllib.parse.quote("upper(market_and_exchange_names) like '%EURO FX%'")
res["cftc_tff_eur"] = j(f"https://publicreporting.cftc.gov/resource/gpe5-46if.json?$limit=1&$order=report_date_as_yyyy_mm_dd%20DESC&$where={w2}")
res["idx_foreign1"] = j("https://www.idx.co.id/primary/TradingSummary/GetForeignTrading?length=5&start=0")
res["idx_foreign2"] = j("https://www.idx.co.id/primary/TradingSummary/GetTradeSummary?length=5&start=0")
for sid in ["MMMFFAQ027S", "WRMFNS", "DPSACBW027SBOG"]:
    res["fred_" + sid] = j(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}")
json.dump(res, open(os.path.join(OUT, "result.json"), "w"), indent=1)
print(json.dumps(res, indent=1)[:6000])
