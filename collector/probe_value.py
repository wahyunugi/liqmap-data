"""One-time history download to judge whether candidate data sources add VALUE before we collect them (Wahyu, 4 Dec 2026).

Runs inside the collect workflow only while data/probe/value_done.json does not exist (so once). Standard library only.
  1. Fear & Greed index, whole daily history (alternative.me, since Feb 2018)          -> data/probe/fng.json
  2. OKX accounts long per short (BTC, ETH), daily and hourly, as far back as the API gives -> data/probe/okx_ratio.json
  3. Hyperliquid stop / take-profit census: open orders of the 60 biggest BTC and 60 biggest ETH holders (from
     data/hyperliquid/whales), paced at one request per 1.1 s (weight 20, limit 1200 per minute)  -> data/probe/hl_orders.json
    python collector/probe_value.py
"""
import json, os, sys, time, urllib.error, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "probe")
UA = "liqmap-data collector (https://github.com/wahyunugi/liqmap-data)"


def get(url, body=None):
    hd = {"User-Agent": UA}; data = None
    if body is not None: data = json.dumps(body).encode(); hd["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=hd), timeout=40) as r:
        return json.loads(r.read())


def save(name, obj): json.dump(obj, open(os.path.join(OUT, name), "w"))


def okx(ccy, period):
    """page backwards with 'end' until the API returns nothing new"""
    rows, end = {}, None
    for _ in range(60):
        url = f"https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy={ccy}&period={period}" + (f"&end={end}" if end else "")
        d = get(url).get("data") or []
        new = [x for x in d if x[0] not in rows]
        if not new: break
        for ts, v in new: rows[ts] = v
        end = min(int(x[0]) for x in new) - 1; time.sleep(0.25)
    return sorted([int(k), float(v)] for k, v in rows.items())


def run():
    done = os.path.join(OUT, "value_done.json")
    if os.path.exists(done): print("probe_value: already done"); return
    os.makedirs(OUT, exist_ok=True); log = {}
    try:
        f = get("https://api.alternative.me/fng/?limit=0&format=json")["data"]; save("fng.json", f); log["fng"] = len(f)
    except Exception as e: log["fng"] = repr(e)[:200]
    res = {}
    for ccy in ("BTC", "ETH"):
        for per in ("1D", "1H"):
            try: res[f"{ccy}_{per}"] = okx(ccy, per)
            except Exception as e: res[f"{ccy}_{per}"] = repr(e)[:200]
    save("okx_ratio.json", res); log["okx"] = {k: (len(v) if isinstance(v, list) else v) for k, v in res.items()}
    out = {}
    for coin in ("BTC", "ETH"):
        try: top = json.load(open(os.path.join(ROOT, f"data/hyperliquid/whales/{coin}.json")))
        except Exception as e: log[f"hl_{coin}"] = repr(e)[:200]; continue
        for w in top["top"]:
            a = w["a"]
            if a in out: out[a]["pos"][coin] = w; continue
            try: od = get("https://api.hyperliquid.xyz/info", {"type": "frontendOpenOrders", "user": a})
            except Exception as e: od = repr(e)[:200]
            out[a] = {"pos": {coin: w}, "orders": od}; time.sleep(1.1)
    save("hl_orders.json", {"t": int(time.time()), "accounts": out})
    log["hl_accounts"] = len(out)
    json.dump(dict(t=int(time.time()), log=log), open(done, "w"), indent=1); print(json.dumps(log))


if __name__ == "__main__":
    run()
