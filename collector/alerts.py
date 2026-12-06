"""Peringatan "big move info" ke ponsel lewat ntfy (https://ntfy.sh), dijalankan tiap jam oleh workflow collect.

Aturan (Principles 14 dan 36, research/big_move_alert.py):
  - peringatan  = jam pertama volume futures 24 jam >= 2,6x median 30 hari, sekali per episode; episode berakhir sesudah
                  24 jam berturut-turut di bawah 2,6x
  - peringatan kuat = jam pertama >= 4x di dalam episode
  - pembaruan   = condong kerumunan berbalik di dalam episode (naik <-> turun)
  - ukuran gerakan besar BM = 3x ayunan 6 jam normal; pesan memberi level naik dan turun (harga +/- 1 BM)
  - condong (lemah): rasio akun Binance < 1,5 -> naik, > 2,5 -> turun, di antaranya tidak condong
  - minat (Principle 39): peringkat open interest 30 hari; minat rendah pada volume >= 2,6x = peluang 67% vs 55%
  - gerakan cepat (Principle 38, research/fast_move_alert.py) = jam lengkap dengan |perubahan 1 jam| >= 0,5 BM, jeda 12 jam
    per koin; tidak bergantung pada volume 24 jam. Memberi tahu gerakan SEDANG terjadi (biasanya sudah hampir selesai), dengan
    level lanjut dan balik +/- 0,5 BM. kolom lean = arah gerakan (+1 naik, -1 turun)
Hanya jam lengkap yang diproses, berurutan, sejak jam terakhir yang tercatat (data/alerts/state.json), sehingga dua jalan
dalam satu jam tidak mengirim dua kali. Peringatan untuk jam yang sudah lebih dari 6 jam lalu hanya dicatat (tidak dikirim).
Jalan pertama memutar ulang 30 hari terakhir tanpa mengirim, untuk mengisi status episode.
Topik ntfy dari rahasia NTFY_TOPIC; bila kosong, peringatan hanya dicatat di data/alerts/log.csv.

    python collector/alerts.py            # biasa
    python collector/alerts.py --test     # kirim satu pesan uji ke topik, lalu jalan biasa
"""
import csv, json, os, sys, time, urllib.request
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research"))
import arena  # noqa: E402

COINS = ["BTCUSDT", "ETHUSDT"]
DIR = os.path.join(ROOT, "data", "alerts")
STATE, LOG = os.path.join(DIR, "state.json"), os.path.join(DIR, "log.csv")
COLS = ["t", "time_wib", "coin", "kind", "volr", "price", "bm_pct", "up", "down", "acc", "lean", "sent"]
SITE = "https://wahyunugi.github.io/liqmap-data/"
# 3 Des 2026 (Wahyu): hanya "alert" dan "strong". 6 Des 2026 (Wahyu, sesudah squeeze 19.00 yang tidak sampai ke ponsel):
# gerakan cepat ("fast") dikirim lagi, dan "surge" baru = jam dengan volume >= 8x normal di tengah episode yang sudah
# diberi peringatan (jeda 12 jam), supaya gelombang kedua tetap sampai. Tiap pesan memuat peluang arah dari tabel risiko
# (kerumunan x sisi likuidasi dalam 2%, sama dengan market update). Condong berbalik ("flip") tetap hanya dicatat.
SEND = {"alert", "strong", "fast", "surge"}
SURGE_X = 8.0
RISK = [[[73, 105], [59, 98], [132, 204]], [[50, 91], [39, 101], [91, 195]], [[19, 45], [8, 53], [27, 103]]]   # site/app.js
_BANDS = {}


def odds_line(coin, acc):
    """Risk-panel direction odds (crowd row x liquidation side within 2%), as in research/market_update.py."""
    try:
        if "b" not in _BANDS:
            import subprocess
            subprocess.run([sys.executable, os.path.join(ROOT, "site", "build.py")], capture_output=True, check=True, timeout=300)
            _BANDS["b"] = json.loads(subprocess.run(["node", os.path.join(ROOT, "research", "bands.js")], capture_output=True,
                                                    text=True, check=True, timeout=120).stdout)
        b = _BANDS["b"][coin + "USDT"]; L, S = b["L"][1], b["S"][1]
        j = None if L + S <= 0 or abs(L - S) / (L + S) < 0.05 else (1 if S > L else 0)
        i = 0 if acc < 1.5 else 1 if acc <= 2.5 else 2; up, n = RISK[i][2 if j is None else j]
        side = {None: "liquidations about even", 1: "more shorts above", 0: "more longs below"}[j]
        liq = " | ".join(f"{q}%: ${b['L'][i]:,.0f}M / ${b['S'][i]:,.0f}M" for q, i in ((2, 1), (5, 3), (10, 5)) if i < len(b["L"]))
        return (f"Which way: up first {100 * up / n:.0f}% in the past ({up} of {n} cases: crowd {acc:.2f}, {side}).\n"
                f"Liquidations (model), longs below / shorts above: {liq}")
    except Exception as e:
        return f"Which way: odds unavailable ({type(e).__name__})."


def wib(ts):
    return pd.to_datetime(int(ts) + 7 * 3600, unit="s").strftime("%d %b %H:%M")


def fmt(v, coin):
    return f"{v:,.0f}" if coin == "BTC" else f"{v:,.2f}"


def lean_of(a):
    if a != a: return 0
    return 1 if a < 1.5 else -1 if a > 2.5 else 0


def interest_line(x):
    """Principle 39: at volume >= 2.6x, big move within 24h 67% (low interest), 58% (middle), 55% (high)."""
    if x != x: return "Interest (open interest vs last 30 days): unknown.\n"
    lv = "LOW" if x <= 0.2 else "HIGH" if x >= 0.8 else "middle"
    return (f"Interest (open interest vs last 30 days): {lv}, rank {x:.2f}. At volume 2.6x or more, big move within 24h "
            f"happened 67% of days with low interest, 58% middle, 55% high.\n")


def message(r):
    c = r["coin"]; kind = r["kind"]
    if kind in ("fast", "surge", "alert", "strong"):
        odds = odds_line(c, r["acc"]) if r["acc"] == r["acc"] else "Which way: crowd ratio missing."
        lv = f"Levels: up {fmt(r['up'], c)} / down {fmt(r['down'], c)}."
        if kind == "fast":
            word = "UP" if r["lean"] > 0 else "DOWN"
            return (f"{c}: fast move {word} ({r['r1']:+.1f}% in 1 hour)",
                    f"Price {fmt(r['price'], c)}. Most of the move is usually done when this arrives.\n"
                    f"Past fast moves: continued 56%, reversed 34%.\n{odds}\nNot a trade signal. Not financial advice.")
        if kind == "surge":
            return (f"{c}: big move STARTING ({r['hx']:.0f}x volume this hour)",
                    f"Price {fmt(r['price'], c)} ({r['r1']:+.1f}% in 1 hour). Big move size about {r['bm_pct']:.1f}%.\n{lv}\n"
                    f"{odds}\nNot a trade signal; tested entries come as separate alerts. Not financial advice.")
        chance = "74%" if kind == "strong" else "66%"
        return (f"{c}: big move likely ({r['volr']:.1f}x volume)",
                f"Price {fmt(r['price'], c)}. A big move (about {r['bm_pct']:.1f}%) followed within 24h in {chance} of past alerts.\n"
                f"{lv}\n{odds}\nNot a trade signal. Not financial advice.")
    if kind == "fast":
        d = r["lean"]; word = "UP" if d > 0 else "DOWN"; half = r["bm_pct"] / 2
        cont, rev = (r["up"], r["down"]) if d > 0 else (r["down"], r["up"])
        body = (f"{word} {r['r1']:+.1f}% in 1 hour. Price {fmt(r['price'], c)}.\n"
                f"Usually most of the move is done by the time this arrives.\n"
                f"Next 24h, half a big move ({half:.1f}%): continue to {fmt(cont, c)} / reverse to {fmt(rev, c)}\n"
                f"Past fast moves, BTC and ETH 2024 to 2026: continued first 56%, reversed first 34%, neither 10%. "
                f"Weak, not a setup.\n"
                f"For the full read, ask Claude: big move info. Not financial advice.")
        return f"{c} fast move {word} ({wib(r['t'])} WIB)", body
    head = {"alert": "big move likely", "strong": "very high volume", "flip": "crowd lean flipped"}[kind]
    lean = {1: f"slight UP lean (crowd {r['acc']:.2f} accounts long per short, under 1.5)",
            -1: f"slight DOWN lean (crowd {r['acc']:.2f} accounts long per short, over 2.5)",
            0: f"no lean (crowd {r['acc']:.2f})" if r["acc"] == r["acc"] else "no lean (crowd ratio missing)"}[r["lean"]]
    chance = "74%" if kind == "strong" else "66%"
    body = (f"Volume {r['volr']:.1f}x normal. Price {fmt(r['price'], c)}.\n"
            f"Big move size about {r['bm_pct']:.1f}%.\n"
            f"Up level {fmt(r['up'], c)} / Down level {fmt(r['down'], c)}\n"
            f"Past alerts: one level hit within 24h {chance}; up first 36%, down first 29%, neither 34%.\n"
            f"Direction: {lean}. Weak: right 56 to 60% on 8 coins, about 50% on BTC and ETH in 2024 to 2026.\n"
            f"{interest_line(r.get('oir', float('nan')))}"
            f"For the full read, ask Claude: big move info. Not financial advice.")
    return f"{c} {head} ({wib(r['t'])} WIB)", body


def send(topic, title, body, prio):
    req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=body.encode(), method="POST",
                                 headers={"Title": title, "Priority": str(prio), "Tags": "warning", "Click": SITE})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status == 200


def series(sym):
    h = arena.load_live(sym)
    C = h.close.values
    s6 = pd.Series(C).pct_change().rolling(720).std().values * np.sqrt(6)
    v24 = h.vol.rolling(24).sum(); volr = (v24 / v24.rolling(720, min_periods=360).median()).values
    oir = h.oi.rolling(720, min_periods=360).rank(pct=True).values      # interest: open interest rank, past 30 days
    hx = (h.vol / h.vol.rolling(720, min_periods=360).median()).values    # this hour's volume vs a normal hour
    return h.t.values, C, s6, volr, h.acc_lsr.values, oir, hx


def run(now=None, topic=None):
    os.makedirs(DIR, exist_ok=True)
    now = now or int(time.time()); topic = topic if topic is not None else os.environ.get("NTFY_TOPIC", "").strip()
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    new = []
    for sym in COINS:
        coin = sym[:3]; t, C, s6, volr, acc, oir, hx = series(sym)
        st = state.get(coin)
        first = st is None
        if first:
            st = dict(last_t=int(t[-1]) - 30 * 86400, inep=False, below=0, strong=False, lean=0)
        bm_of = lambda k: 3 * s6[k]
        for k in np.nonzero(t > st["last_t"])[0]:
            v = volr[k]; st["last_t"] = int(t[k])
            if not (v == v and s6[k] == s6[k]): continue
            kind = None; ln = lean_of(acc[k])
            if v >= 2.6:
                st["below"] = 0
                if not st["inep"]:
                    st.update(inep=True, strong=False, lean=ln); kind = "alert"
                elif v >= 4 and not st["strong"]:
                    kind = "strong"
                elif ln and st["lean"] and ln != st["lean"]:
                    kind = "flip"
                if v >= 4: st["strong"] = True
                if ln: st["lean"] = ln
            else:
                st["below"] += 1
                if st["below"] >= 24: st["inep"] = False
            if not kind and st["inep"] and hx[k] == hx[k] and hx[k] >= SURGE_X and int(t[k]) - st.get("surge_t", -10**9) >= 12 * 3600:
                kind = "surge"; st["surge_t"] = int(t[k])
            found = [(kind, ln, bm_of(k))] if kind else []
            r1 = C[k] / C[k - 1] - 1 if k > 0 else 0.0
            if abs(r1) >= 0.5 * 3 * s6[k] and int(t[k]) - st.get("fast_t", -10**9) >= 12 * 3600:
                st["fast_t"] = int(t[k])
                if not any(x[0] == "surge" for x in found): found.append(("fast", 1 if r1 > 0 else -1, 0.5 * 3 * s6[k]))
            for kind, ln, mv in found:
                bm = 3 * s6[k]; p = C[k]; tc = int(t[k]) + 3600          # jam selesai
                r = dict(t=tc, time_wib=wib(tc), coin=coin, kind=kind, volr=round(float(v), 2), price=float(p),
                         bm_pct=round(100 * bm, 2), up=float(p * (1 + mv)), down=float(p * (1 - mv)),
                         acc=float(acc[k]) if acc[k] == acc[k] else float("nan"), lean=ln, sent="", r1=100 * r1,
                         oir=float(oir[k]) if oir[k] == oir[k] else float("nan"), hx=float(hx[k]) if hx[k] == hx[k] else float("nan"))
                if first: r["sent"] = "replay"
                elif kind not in SEND: r["sent"] = "muted"            # Wahyu, 3 Dec 2026: only upcoming big-move warnings
                elif now - tc > 6 * 3600: r["sent"] = "late, not sent"
                elif not topic: r["sent"] = "no topic"
                else:
                    title, body = message(r)
                    try: r["sent"] = "yes" if send(topic, title, body, 5 if kind == "surge" else 4 if kind in ("strong", "fast") else 3) else "failed"
                    except Exception as e: r["sent"] = f"failed: {e!r}"[:80]
                new.append(r)
        state[coin] = st
    json.dump(state, open(STATE + ".tmp", "w"), indent=1); os.replace(STATE + ".tmp", STATE)
    if new:
        exists = os.path.exists(LOG)
        with open(LOG, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS)
            if not exists: w.writeheader()
            for r in new:
                w.writerow({k: (round(r[k], 4) if isinstance(r[k], float) else r[k]) for k in COLS})
    for r in new:
        print(f"{r['time_wib']} WIB {r['coin']} {r['kind']}: volume {r['volr']}x, price {r['price']:.2f}, sent={r['sent']}")
    print(f"alerts: {len(new)} new; state " + ", ".join(f"{c} inep={s['inep']} last={wib(s['last_t'])}" for c, s in state.items()))
    return new


if __name__ == "__main__":
    if "--test" in sys.argv:
        tp = os.environ.get("NTFY_TOPIC", "").strip()
        if tp: print("pesan uji terkirim:", send(tp, "Liqmap test alert", "If you can read this, big move alerts will reach this phone.", 3))
        else: print("NTFY_TOPIC kosong: pesan uji tidak dikirim")
    run()
