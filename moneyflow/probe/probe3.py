import os, urllib.request
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
for name, u in [("slt_table1.txt", "https://treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table1.txt"),
                ("slt_table1b.txt", "https://ticdata.treasury.gov/resource-center/data-chart-center/tic/Documents/slt_table1.txt")]:
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
            b = r.read(); open("moneyflow/probe/" + name, "wb").write(b[:3_000_000]); print(name, r.status, len(b))
    except Exception as e:
        print(name, "ERR", e); open("moneyflow/probe/" + name + ".err", "w").write(repr(e))
