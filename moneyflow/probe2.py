import os, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
os.makedirs("moneyflow/probe_files", exist_ok=True)
for name, u in [("spy", "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-spy.xlsx"),
                ("gld_ssga", "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/navhist-us-en-gld.xlsx"),
                ("gld_api", "https://api.spdrgoldshares.com/api/v1/historical-archive?product=gld&exchange=NYSE&lang=en")]:
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
        open(f"moneyflow/probe_files/{name}.xlsx", "wb").write(r.read())
    print(name, "ok")
