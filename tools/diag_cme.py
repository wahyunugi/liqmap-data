"""One-off diagnosis (1 Dec 2026): why does CME answer the collector with HTTP 403 since 28 Nov?
Honest requests only (the collector's usual header, no browser disguise). Run 1 showed: the first data request answered
HTTP 200, the next requests a few seconds later timed out. So this run asks for the collector's 4 products twice:
first back to back (as the collector does), then 30 seconds apart, and records each answer."""
import json, time, urllib.request, urllib.error
UA = "Mozilla/5.0 (liqmap-data collector)"
PIDS = [8478, 9024, 8995, 10065]
try: print("runner public IP:", urllib.request.urlopen("https://api.ipify.org?format=json", timeout=15).read().decode())
except Exception as e: print("ip", repr(e))
def ask(pid):
    req = urllib.request.Request(f"https://www.cmegroup.com/CmeWS/mvc/Volume/LastTotals/{pid}?days=30", headers={"User-Agent": UA, "Accept": "application/json"})
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=30); return f"HTTP {r.status} in {time.time()-t0:.1f}s, {len(r.read())} bytes"
    except urllib.error.HTTPError as e:
        h = {k: v for k, v in dict(e.headers).items() if k.lower() in ("server", "content-type", "retry-after", "akamai-grn", "x-reference-error")}
        return f"HTTP {e.code} in {time.time()-t0:.1f}s, headers {json.dumps(h)}, body {e.read(300)!r}"
    except Exception as e:
        return f"{e!r} after {time.time()-t0:.1f}s"
print("\n-- back to back")
for p in PIDS: print(p, ask(p))
print("\n-- pause 60 s, then 30 s apart")
time.sleep(60)
for p in PIDS:
    print(p, ask(p)); time.sleep(30)
