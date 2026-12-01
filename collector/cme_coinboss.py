"""CME Bitcoin and Ether futures, daily volume and open interest, from the CoinBoss public API (since 1 Dec 2026).

Why: CME's website refuses automated collection (HTTP 403, "Data Terms of Use", see collector/markets.py), so the daily
CME figures come from CoinBoss, a free public API without key that republishes CME's daily volume and open interest
report (its stated source: ftp.cmegroup.com/daily_volume/daily_volume_{YYYYMMDD}.xlsx). Checked 1 Dec 2026: trade date
30 Nov, Bitcoin futures volume 12,953 and open interest 16,549 contracts, Micro Bitcoin 78,091 and 20,918, equal to CME's
own figures. Docs: https://www.coinboss.com/api-docs/reference/sd-cme-overview
Limits: latest trade date only (no history), small provider that may change or stop, licence for CME data not stated.
Personal non-commercial research; stop if CoinBoss objects or blocks.

Asked at most once every 6 hours (CoinBoss updates 04:20, 11:20 and 17:20 UTC). Standard library only.
Output (same files and units as the old CME collector):
  data/markets/cme/{SYM}.csv           t (trade date 00:00 UTC), vol_coins, oi_coins, src (cme = old CME collector,
                                       coinboss = this one); contracts x coins per contract, standard + micro
  data/markets/cme/products_{SYM}.csv  t, product, multiplier, vol_contracts, globex_vol_contracts, oi_contracts
    python collector/cme_coinboss.py
"""
import csv, json, os, sys, time, urllib.request
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import status  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "data", "markets", "cme")
STATE = os.path.join(DIR, "coinboss_state.json")
URL = "https://www.coinboss.com/api/sd/cme/overview?coin={coin}"
UA = "liqmap-data/1.0 (+https://github.com/wahyunugi/liqmap-data)"
COINS = {"BTC": "BTCUSDT", "ETH": "ETHUSDT"}
EVERY = 6 * 3600


def fetch(coin):
    req = urllib.request.Request(URL.format(coin=coin), headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def check(j, coin):
    """answer -> (t, vol_coins, oi_coins, products) or raise"""
    if not j.get("success") or j.get("schema") != "coinboss.sd.cme/1" or j.get("coin") != coin:
        raise ValueError(f"unexpected answer: success={j.get('success')} schema={j.get('schema')} coin={j.get('coin')}")
    t = int(datetime.strptime(j["trade_date"], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
    prods = j["products"]
    vol = sum(p["volume_contracts"] * p["multiplier"] for p in prods)
    oi = sum(p["oi_contracts"] * p["multiplier"] for p in prods)
    if abs(vol - j["volume_coin"]) > 0.01 * max(vol, 1) or abs(oi - j["oi_coin"]) > 0.01 * max(oi, 1):
        raise ValueError(f"totals do not add up: {vol} vs {j['volume_coin']}, {oi} vs {j['oi_coin']}")
    if not prods or oi <= 0:
        raise ValueError("no products or zero open interest")
    return t, vol, oi, prods


def save(sym, t, vol, oi, prods):
    p = os.path.join(DIR, f"{sym}.csv"); rows = {}
    if os.path.exists(p):
        with open(p) as fh:
            for x in csv.DictReader(fh):
                rows[int(x["t"])] = {"vol_coins": x["vol_coins"], "oi_coins": x["oi_coins"], "src": x.get("src") or "cme"}
    rows[t] = {"vol_coins": round(vol, 2), "oi_coins": round(oi, 2), "src": "coinboss"}   # CME revises: keep the latest
    with open(p + ".tmp", "w") as fh:
        fh.write("t,vol_coins,oi_coins,src\n")
        for k in sorted(rows):
            fh.write(f"{k},{rows[k]['vol_coins']},{rows[k]['oi_coins']},{rows[k]['src']}\n")
    os.replace(p + ".tmp", p)
    q = os.path.join(DIR, f"products_{sym}.csv"); old = []
    if os.path.exists(q):
        with open(q) as fh:
            old = [x for x in csv.DictReader(fh) if int(x["t"]) != t]
    new = [{"t": t, "product": x["product"], "multiplier": x["multiplier"], "vol_contracts": x["volume_contracts"],
            "globex_vol_contracts": x.get("globex_volume_contracts", ""), "oi_contracts": x["oi_contracts"]} for x in prods]
    cols = ["t", "product", "multiplier", "vol_contracts", "globex_vol_contracts", "oi_contracts"]
    with open(q + ".tmp", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
        w.writerows(sorted(old + new, key=lambda x: (int(x["t"]), x["product"])))
    os.replace(q + ".tmp", q)


def run(now=None, fetch=fetch):
    now = now or int(time.time()); os.makedirs(DIR, exist_ok=True)
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    if now - st.get("last_try", 0) < EVERY:
        print("CME (CoinBoss): asked less than 6 hours ago, skipped"); return 0
    st["last_try"] = now; bad = 0
    for coin, sym in COINS.items():
        try:
            j = fetch(coin); t, vol, oi, prods = check(j, coin); save(sym, t, vol, oi, prods)
            stale = j.get("meta", {}).get("is_stale")
            msg = f"{coin} trade date {j['trade_date']}: volume {vol:,.1f} coins, open interest {oi:,.1f} coins{' (STALE)' if stale else ''}"
            status.record(f"cme_coinboss_{coin}", not stale, msg); print("CME (CoinBoss)", msg)
        except Exception as e:
            bad += 1; status.record(f"cme_coinboss_{coin}", False, repr(e)[:300]); print(f"CME (CoinBoss) {coin} FAILED {e!r}", file=sys.stderr)
    json.dump(st, open(STATE + ".tmp", "w")); os.replace(STATE + ".tmp", STATE)
    return bad


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
