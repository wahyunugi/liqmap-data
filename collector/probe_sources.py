"""One-time reachability check of free data sources from GitHub's servers (Wahyu, 3 Dec 2026). Standard library only.

Question: can "subscription-worthy" data (real positions and leverage, real stop orders, real liquidations, news) be read
for free from where our collector runs? This records, for each candidate public endpoint, the HTTP status, size and the
start of the answer. Runs inside the collect workflow only while data/probe/sources.json does not exist (so once).
Only official public APIs and public feeds are probed; no login, no unofficial website APIs.
    python collector/probe_sources.py
"""
import json, os, sys, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "probe", "sources.json")
UA = "liqmap-data collector (https://github.com/wahyunugi/liqmap-data)"


def whale():
    try: return json.load(open(os.path.join(ROOT, "data/hyperliquid/whales/BTC.json")))["top"][0]["a"]
    except Exception: return "0x0000000000000000000000000000000000000000"


CHECKS = [
    # real stop and take-profit orders (trigger orders) of a Hyperliquid account: public on-chain
    ("hyperliquid_trigger_orders", "https://api.hyperliquid.xyz/info", {"type": "frontendOpenOrders", "user": None}),
    # real liquidation orders, per order with price: OKX public API (last 7 days)
    ("okx_liquidation_orders", "https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly=BTC-USDT&state=filled&limit=5", None),
    ("okx_account_ratio", "https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy=BTC&period=1H", None),
    ("okx_open_interest", "https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP", None),
    ("bybit_account_ratio", "https://api.bybit.com/v5/market/account-ratio?category=linear&symbol=BTCUSDT&period=1h&limit=2", None),
    ("dydx_markets", "https://indexer.dydx.trade/v4/perpetualMarkets?ticker=BTC-USD", None),
    # news and crowd mood
    ("gdelt_bitcoin_volume", "https://api.gdeltproject.org/api/v2/doc/doc?query=bitcoin&mode=timelinevolraw&format=json&timespan=1d", None),
    ("gdelt_bitcoin_articles", "https://api.gdeltproject.org/api/v2/doc/doc?query=bitcoin&mode=artlist&maxrecords=3&format=json&timespan=6h", None),
    ("coindesk_rss", "https://www.coindesk.com/arc/outboundfeeds/rss/", None),
    ("cointelegraph_rss", "https://cointelegraph.com/rss", None),
    ("theblock_rss", "https://www.theblock.co/rss.xml", None),
    ("decrypt_rss", "https://decrypt.co/feed", None),
    ("google_news_rss", "https://news.google.com/rss/search?q=bitcoin&hl=en-US&gl=US&ceid=US:en", None),
    ("polymarket_markets", "https://gamma-api.polymarket.com/markets?limit=2&closed=false&order=volume24hr&ascending=false", None),
    ("fear_greed", "https://api.alternative.me/fng/?limit=2", None),
]


def one(name, url, body):
    t0 = time.time()
    try:
        data = None; hd = {"User-Agent": UA}
        if body is not None:
            if body.get("user", 1) is None: body = dict(body, user=whale())
            data = json.dumps(body).encode(); hd["Content-Type"] = "application/json"
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=hd), timeout=30) as r:
            raw = r.read(); code = r.status
    except urllib.error.HTTPError as e:
        raw = e.read() if hasattr(e, "read") else b""; code = e.code
    except Exception as e:
        raw = repr(e).encode(); code = None
    return dict(name=name, url=url, status=code, bytes=len(raw), seconds=round(time.time() - t0, 1),
                start=raw[:600].decode("utf-8", "replace"))


def run():
    if os.path.exists(OUT): print("probe: already done"); return
    res = [one(*c) for c in CHECKS]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(dict(t=int(time.time()), results=res), open(OUT, "w"), indent=1)
    for r in res: print(f"{r['name']}: {r['status']} {r['bytes']} bytes")


if __name__ == "__main__":
    run()
