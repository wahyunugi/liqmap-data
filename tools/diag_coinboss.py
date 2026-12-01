"""One-off check (1 Dec 2026): do CoinBoss's CME figures match CME's official numbers? Prints the API answer."""
import json, urllib.request
for coin in ("BTC", "ETH"):
    req = urllib.request.Request(f"https://www.coinboss.com/api/sd/cme/overview?coin={coin}",
                                 headers={"User-Agent": "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.load(r)
    print(f"===== {coin}\n" + json.dumps(j, indent=1)[:4000])
