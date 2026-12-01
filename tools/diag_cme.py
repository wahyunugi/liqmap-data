"""One-off diagnosis (1 Dec 2026), run 4: read CME's full refusal message once (one request)."""
import urllib.request, urllib.error
req = urllib.request.Request("https://www.cmegroup.com/CmeWS/mvc/Volume/LastTotals/8478?days=30", headers={"User-Agent": "Mozilla/5.0 (liqmap-data collector)", "Accept": "application/json"})
try: print(urllib.request.urlopen(req, timeout=30).status)
except urllib.error.HTTPError as e: print(e.code, e.read(3000).decode("utf-8", "replace"))
