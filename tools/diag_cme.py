"""One-off diagnosis (1 Dec 2026): why does CME answer the collector with HTTP 403 since 28 Nov?
Honest requests only (no browser disguise). Prints status, the response headers that show who refused the request
(CDN or bot protection), and the start of the body, for: the data address with the collector's usual header, the same
with a plainly named client, the CME home page and robots.txt (is the whole site refused from this server?)."""
import json, urllib.request, urllib.error
URLS = [("data, collector header", "https://www.cmegroup.com/CmeWS/mvc/Volume/LastTotals/8478?days=30", "Mozilla/5.0 (liqmap-data collector)"),
        ("data, plain client name", "https://www.cmegroup.com/CmeWS/mvc/Volume/LastTotals/8478?days=30", "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)"),
        ("home page", "https://www.cmegroup.com/", "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)"),
        ("robots.txt", "https://www.cmegroup.com/robots.txt", "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)")]
try:
    ip = urllib.request.urlopen("https://api.ipify.org?format=json", timeout=15).read().decode()
except Exception as e:
    ip = repr(e)
print("runner public IP:", ip)
for name, url, ua in URLS:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json, text/html"})
    try:
        r = urllib.request.urlopen(req, timeout=30); code, hdr, body = r.status, dict(r.headers), r.read(400)
    except urllib.error.HTTPError as e:
        code, hdr, body = e.code, dict(e.headers), e.read(600)
    except Exception as e:
        code, hdr, body = None, {}, repr(e).encode()
    keep = {k: v for k, v in hdr.items() if k.lower() in ("server", "content-type", "x-akamai-transformed", "akamai-grn",
            "x-reference-error", "set-cookie", "x-cache", "via", "x-iinfo", "cf-ray", "x-cdn", "retry-after", "date")}
    print(f"\n== {name}: HTTP {code}\n headers {json.dumps(keep)[:700]}\n body {body[:600]!r}")
