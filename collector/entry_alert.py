"""Phone alerts for TESTED ENTRIES only (Wahyu, 6 Dec 2026). Runs every hour in the collect workflow.

Why: Wahyu cannot ask for a market update every hour and was missing tested entries. Rule (STANDARDS.md S1): only
tested orders, never "maybe"; tested signals that disagree = WAIT = no message. Big-move alerts (collector/alerts.py)
are separate and unchanged. The older signal-board messages (collector/board_alert.py) stay muted.

Three kinds of message, each short:
1. Morning check (the run after the 07:00 to 08:00 WIB candle closes, about 08:10 WIB): System v1 signals that the system takes (score 3 or more, not
   filtered as choppy), including a signal that fires again on a trade the paper account already holds (still a valid
   entry for someone without the trade), and System v1 resting orders (breakdown sell, bounce-pullback buy).
   No message for a coin when its signals point both ways, or when they point against a trade System v1 still holds.
2. Any hour: a support long (Principles 43 and 44): support formed, 0 flags, crowd at formation lower than at the low,
   rebuild warning not fired, and no System v1 short open or short signal today on that coin. A buy order in the zone.
2b. Any hour, BTC only: the hourly crowd short (research/hourly_entry_test.py rule E1, passed 6 Dec 2026): crowd above
   2.5 and more short liquidations than long ones within 2% (hourly website model). Short at the hour close, stop and
   take profit 1 big move (3 x normal 6-hour swing) away, exit after 24 hours. One trade at a time. Thin edge, so the
   message asks for half the usual risk (0.5%). Not for ETH (its edge was about zero, +0.04 to +0.05R).
3. Any hour, for every entry sent: order filled, stop hit, take profit hit, time exit, rule exit (when the System v1 paper
   trade of the same signal closes), or "cancel the order" (not filled in time, or price reached the target first).
State data/alerts/entry_state.json, log data/alerts/entry_log.csv. Messages older than 3 hours are only logged.
    python collector/entry_alert.py
"""
import csv, json, os, sys, time
from datetime import datetime
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "research")); sys.path.insert(0, os.path.join(ROOT, "collector"))

DIR = os.path.join(ROOT, "data", "alerts")
STATE, LOG = os.path.join(DIR, "entry_state.json"), os.path.join(DIR, "entry_log.csv")
COLS = ["t", "time_wib", "coin", "kind", "title", "sent", "body"]
SEND_ENTRY = True
# Shorts are sent only for signals that earned +0.30R or more per trade in BOTH periods (System v1 replay, BTC and ETH,
# Oct 2020 to Nov 2026, conflicts as WAIT; checked 9 Dec 2026): Crowd ratio short +0.69R (15 trades) / +1.04R (29).
# Not sent: Breakdown +0.13R / +0.81R, 20-day breakout +0.22R / +0.26R, Funding extremes +0.12R / +0.19R,
# Momentum 28d +0.01R / +0.15R, Overreaction +0.05R / +0.01R. A weak short still blocks a long that morning (WAIT).
SHORT_OK = {"Crowd ratio"}
LATE = 3 * 3600
STATS = os.path.join(ROOT, "research", "method_stats.json")
CODE = {"Momentum 28d": "M1", "20-day breakout": "M2", "50-day average": "M3", "Overreaction": "M4", "RSI extremes": "M5",
        "Funding extremes": "M6", "Crowd ratio": "M7", "Capitulation day": "M8", "Bounce pullback": "M9", "Breakdown short": "M10"}
DAYS = {"M4": 3, "M5": 10, "M6": 7, "M7": 7, "M8": 7, "M9": 30, "M10": 30}     # fixed time exits (M5: or RSI crosses 50)


def f(v, coin): return f"{v:,.0f}" if coin == "BTC" else f"{v:,.2f}"


def wib(ts): return pd.to_datetime(int(ts) + 7 * 3600, unit="s").strftime("%d %b %H:%M")


def evidence(signal, side, stats):
    s = stats.get(CODE.get(signal, ""), {}).get("taken", {}).get("long" if side == "Long" else "short", {})
    parts = [f"{p}: {v[0]} trades, {round(100 * v[1])}% won, {v[2]:+.2f}R avg" for p, v in sorted(s.items(), reverse=True)]
    return "Past record: " + "; ".join(parts) + "." if parts else "Past record: not enough trades."


def size_line(risk_pct, entry, stop):
    dist = abs(entry - stop) / entry
    return f"Risk: {risk_pct:.1f}% of your capital (position about {100 * risk_pct / 100 / dist:.0f}% of capital)."


# ---------- 1. morning check ----------
def plan_morning(b, coin, stats):
    """-> (messages, live items, note). b = research/board.board() output."""
    cands = [r for r in b["today"] if r["coin"] == coin and r.get("why") is None and (r.get("taken") or r.get("extends"))]
    orders = [o for o in b["orders"] if o["coin"] == coin and o.get("active")]
    held = {o["side"] for o in b["open"] if o["coin"] == coin}
    sides = {r["side"] for r in cands} | {o["side"] for o in orders}
    if not sides: return [], [], "no tested signal"
    # Longs first (research/hold_block_check.py, 15 Dec 2026): a long is blocked ONLY by a NEW short entry the same
    # morning (tested: those longs -9.5R). A short System v1 already holds, a short signal that only extends a held short,
    # or a pending short order far below do NOT block it (longs taken while a short was held: +0.47R / +0.33R per trade).
    lc = [r for r in cands if r["side"] == "Long"]; lo = [o for o in orders if o["side"] == "Long"]
    short_new = [r["signal"] for r in cands if r["side"] == "Short" and r.get("taken")]
    if lc or lo:
        if short_new: return [], [], f"WAIT: long signal and a new short entry today ({', '.join(short_new)})"
        cands, orders, side = lc, lo, "Long"
    else:
        if held - sides: return [], [], f"WAIT: signals {sorted(sides)} vs System v1 holding {sorted(held)}"
        side = "Short"
    msgs, live = [], []
    if side == "Short":   # Wahyu, 9 Dec 2026: longs first; a short only when it is a top short (see SHORT_OK)
        cands = [r for r in cands if r["signal"] in SHORT_OK]; orders = [o for o in orders if o["signal"] in SHORT_OK]
        if not cands and not orders: return [], [], "short signal, not a top short: not sent"
    if cands:
        top = max(cands, key=lambda r: r["score"]); others = [r["signal"] for r in cands if r is not top]
        e, st = top["price"], top["stop"]; d = -1 if side == "Short" else 1
        great = top["score"] >= 5 or len(cands) >= 2
        title = f"{coin}: {side.upper()} now" + (" (GREAT)" if great else "")
        tp = f"Take profit: {f(top['target'], coin)}\n" if top.get("target") else ""
        body = (f"Entry: now, about {f(e, coin)} (price at the 08:00 WIB check)\n"
                f"Stop: {f(st, coin)} ({100 * (st / e - 1):+.1f}%)\n{tp}"
                f"Exit: {top['exit']}\n{size_line(top['score'] * 0.5, e, st)}\n"
                f"Why: {top['signal']}, score {top['score']} of 5" + (f", also {', '.join(others)}" if others else "") + ".\n"
                f"{evidence(top['signal'], side, stats)}\nNot financial advice.")
        msgs.append((title, body, 5 if great else 4))
        live.append(dict(coin=coin, d=d, kind="market", signal=top["signal"], entry=e, stop=st, tp=top.get("target"),
                         days=DAYS.get(CODE.get(top["signal"], ""))))
    for o in orders:
        d = -1 if o["side"] == "Short" else 1; verb = "SELL" if d < 0 else "BUY"
        how = "fills only if price drops to it" if d < 0 else "fills only if price dips to it"
        title = f"{coin}: SET {verb} ORDER at {f(o['level'], coin)}"
        body = (f"Order: {o['kind'].lower()} {f(o['level'], coin)} ({how}). Valid until 07:00 WIB tomorrow.\n"
                f"Stop: {f(o['stop'], coin)}\nTake profit: {f(o['target'], coin)}\n"
                f"{size_line(o['score'] * 0.5, o['level'], o['stop'])}\n"
                f"Why: {o['signal']}, score {o['score']} of 5.\n{evidence(o['signal'], o['side'], stats)}\nNot financial advice.")
        msgs.append((title, body, 4))
        live.append(dict(coin=coin, d=d, kind="stop" if d < 0 else "limit", signal=o["signal"], entry=o["level"], stop=o["stop"],
                         tp=o["target"], days=DAYS.get(CODE.get(o["signal"], "")), expire=True))
    return msgs, live, "sent"


# ---------- 2. support long ----------
def plan_support(rows, coin, price, b, sent_keys):
    out = []
    short_today = any(r["coin"] == coin and r["side"] == "Short" and r.get("why") is None and r.get("taken")
                      for r in b["today"])
    for r in rows:
        if r.get("formed") is None or r.get("outcome_so_far") != "none" or r.get("flags") != 0: continue
        if r.get("acc_form") is None or not (r["acc_form"] < r["acc_low"]) or r.get("W1"): continue
        key = f"{coin}:{round(float(r['L']), 2)}"
        if key in sent_keys: continue
        e, st, tp = float(r["long_entry"]), float(r["long_stop"]), float(r["long_target"])
        if not (st < price < tp): continue
        if short_today:
            out.append(("wait", key, None)); continue
        strong = r["acc_form"] < 2.5
        now_buy = price <= e
        title = f"{coin}: {'BUY now' if now_buy else f'SET BUY ORDER at {f(e, coin)}'} (support)"
        body = ((f"Entry: now, about {f(price, coin)}\n" if now_buy else f"Order: limit buy {f(e, coin)} (fills only if price dips to it).\n")
                + f"Stop: {f(st, coin)}\nTake profit: {f(tp, coin)}\n{size_line(1.0, min(e, price), st)}\n"
                f"Why: support formed at {f(float(r['L']), coin)}, 0 flags, crowd thinned {r['acc_low']} -> {r['acc_form']}"
                + (" (under 2.5)" if strong else "") + ".\n"
                f"Past record: supports like this held about {'92' if strong else '80'}%; zone longs +0.73R avg over 15 trades.\n"
                "Cancel it if price reaches the take profit before filling.\nNot financial advice.")
        item = dict(coin=coin, d=1, kind="market" if now_buy else "limit", signal="Support long", entry=price if now_buy else e,
                    stop=st, tp=tp, days=None)
        out.append(("send", key, (title, body, 4, item)))
    return out


# ---------- 2b. hourly crowd short (BTC) ----------
HOURLY_ON = False   # Wahyu, 6 Dec 2026: "no need" (the edge is thin); the rule stays below for the record
HOURLY = dict(sig="Hourly crowd short", rec="Past record (hourly rule, 2% liquidation side): 2024-26: 116 trades, 53% won, +0.14R avg; "
              "2020-23: 190 trades, 53% won, +0.10R avg. Thin edge: half the usual risk.")


def plan_hourly(h, b, live):
    """h: recent hourly BTC frame with columns close, acc_lsr, Lb, Sa, bm (last row = last complete hour)."""
    if any(x["coin"] == "BTC" and x["signal"] == HOURLY["sig"] and not x.get("done") for x in live): return None
    r = h.iloc[-1]; tot = r.Lb + r.Sa
    more_shorts = tot > 0 and (r.Sa - r.Lb) / tot > 0.05
    if not (r.acc_lsr > 2.5 and more_shorts and r.bm == r.bm): return None
    if any(o["coin"] == "BTC" and o["side"] == "Long" for o in b["open"]): return "wait"
    e = float(r.close); st = e * (1 + r.bm); tp = e * (1 - r.bm)
    title = "BTC: SHORT now (hourly rule)"
    body = (f"Entry: now, about {f(e, 'BTC')}\nStop: {f(st, 'BTC')} (+{100 * r.bm:.1f}%)\nTake profit: {f(tp, 'BTC')}\n"
            f"Exit: after 24 hours if neither is hit\n{size_line(0.5, e, st)}\n"
            f"Why: crowd {r.acc_lsr:.2f} (above 2.5) and more short liquidations than long ones within 2%.\n"
            f"{HOURLY['rec']}\nNot financial advice.")
    return title, body, dict(coin="BTC", d=-1, kind="market", signal=HOURLY["sig"], entry=e, stop=st, tp=tp, days=1)


# ---------- 3. tracking ----------
def track(item, bars, closed, now):
    """bars: list of (t, high, low, close) after item['t']. -> list of (title, body) and updates item in place."""
    coin, d = item["coin"], item["d"]; side = "long" if d > 0 else "short"; msgs = []
    for t, hi, lo, cl in bars:
        if item.get("done"): break
        if item.get("filled") is None:
            if item.get("tp") and ((d > 0 and hi >= item["tp"]) or (d < 0 and lo <= item["tp"])) and item["kind"] == "limit" \
                    and not (lo <= item["entry"]):
                item["done"] = True
                msgs.append((t, f"{coin}: CANCEL buy order at {f(item['entry'], coin)}", "Price reached the take profit without dipping to the order. Not filled, nothing to do but cancel it."))
                break
            hit = (item["kind"] == "limit" and lo <= item["entry"]) or (item["kind"] == "stop" and lo <= item["entry"])
            if hit:
                item["filled"] = int(t)
                msgs.append((t, f"{coin}: {side.upper()} order FILLED at {f(item['entry'], coin)}",
                             f"Stop {f(item['stop'], coin)}, take profit {f(item['tp'], coin) if item.get('tp') else '-'}. Make sure your stop is set."))
            elif item.get("expire_t") and t >= item["expire_t"]:
                item["done"] = True
                msgs.append((t, f"{coin}: CANCEL {'sell' if d < 0 else 'buy'} order at {f(item['entry'], coin)}", "Not filled by 07:00 WIB. Cancel it; new orders come with the morning check."))
                break
            else:
                continue
        r_unit = abs(item["entry"] - item["stop"])
        if (d < 0 and hi >= item["stop"]) or (d > 0 and lo <= item["stop"]):
            item["done"] = True
            msgs.append((t, f"{coin} {side}: STOP HIT at {f(item['stop'], coin)}", "Close the trade if your stop did not fill. Result about -1R (the planned loss)."))
            break
        if item.get("tp") and ((d < 0 and lo <= item["tp"]) or (d > 0 and hi >= item["tp"])):
            item["done"] = True; R = abs(item["tp"] - item["entry"]) / r_unit
            msgs.append((t, f"{coin} {side}: TAKE PROFIT hit at {f(item['tp'], coin)}", f"Close the trade if your order did not fill. Result about +{R:.1f}R."))
            break
        if item.get("days") and t + 3600 >= item["filled"] + item["days"] * 86400:
            item["done"] = True; R = d * (cl - item["entry"]) / r_unit
            msgs.append((t, f"{coin} {side}: EXIT now (time is up)", f"{item['days']} days are over. Price about {f(cl, coin)}, result about {R:+.1f}R."))
            break
    if not item.get("done") and item.get("filled") is not None and not item.get("days"):
        for c in closed:      # rule exits: the System v1 paper trade of the same signal closed after our entry
            if c["coin"] == coin and c["signal"] == item["signal"]:
                # Only the paper trade that was opened at our entry. Matching on the signal alone closed a NEW weekly
                # momentum short on the old week's close (bug, 8 Dec 2026: "EXIT now" sent right after "SHORT now").
                te = int(pd.Timestamp(c["entered"]).timestamp()) - 7 * 3600
                tc = int(pd.Timestamp(c["closed"]).timestamp()) - 7 * 3600
                if abs(te - item["filled"]) <= 3600 and tc > item["filled"]:
                    item["done"] = True; px = c["exit"]; R = d * (px - item["entry"]) / abs(item["entry"] - item["stop"])
                    msgs.append((tc, f"{coin} {side}: EXIT now (system rule)", f"{item['signal']}: exit rule met ({c.get('why', '')}). Price about {f(px, coin)}, result about {R:+.1f}R."))
                    break
    return msgs


# ---------- run ----------
def run(now=None, topic=None):
    import arena, board, support_zones as sz
    from alerts import send
    now = now or int(time.time()); topic = topic if topic is not None else os.environ.get("NTFY_TOPIC", "").strip()
    stats = json.load(open(STATS)) if os.path.exists(STATS) else {}
    state = json.load(open(STATE)) if os.path.exists(STATE) else {"day": {}, "support": [], "live": []}
    PS = [arena.prepare(s, live=True) for s in arena.COINS]; b = board.board(PS); out = []

    def emit(tc, coin, kind, title, body, prio=4):
        if not SEND_ENTRY: sent = "muted"
        elif now - tc > LATE: sent = "late, not sent"
        elif not topic: sent = "no topic"
        else:
            try: sent = "yes" if send(topic, title, body, prio) else "failed"
            except Exception as e: sent = f"failed: {e!r}"[:80]
        out.append(dict(t=tc, time_wib=wib(tc), coin=coin, kind=kind, title=title, sent=sent, body=body))

    for P in PS:
        coin = P["sym"][:3]; D = P["D"]; day_close = int(D.t.values[-1]) + 3600; price = float(P["C"][-1]); t_last = int(P["t"][-1])
        # The morning check uses the 07:00 to 08:00 WIB candle (research/board.py morning_hours), which exists only from
        # the 08:00 WIB run. Keying on the daily row instead re-sent the previous day's signals at 07:00 (bug, 7 Dec 2026).
        mh = board.morning_hours(P); day_close = int(P["t"][mh[-1]]) + 3600 if mh else 0
        if state["day"].get(coin, 0) < day_close:
            state["day"][coin] = day_close
            msgs, live, note = plan_morning(b, coin, stats)
            for (title, body, prio), it in zip(msgs, live):
                for o in state["live"]:   # the same order sent again today replaces yesterday's: no "cancel" message
                    if (o["coin"] == coin and not o.get("done") and o.get("filled") is None and o["signal"] == it["signal"]
                            and o["kind"] == it["kind"] and abs(o["entry"] / it["entry"] - 1) < 0.001):
                        o["done"] = True; o["renewed"] = True
                emit(day_close, coin, "entry", title, body, prio)
                it.update(t=day_close, filled=day_close if it["kind"] == "market" else None,
                          expire_t=day_close + 86400 if it.get("expire") else None)
                state["live"].append(it)
            if note and not msgs:   # every morning decision is logged, also "nothing sent" (record keeping, 16 Dec 2026)
                out.append(dict(t=day_close, time_wib=wib(day_close), coin=coin, kind="wait" if note.startswith("WAIT") else "none", title=note, sent="-", body=""))
        for act, key, x in plan_support(sz.live(P["sym"], 3), coin, price, b, set(state["support"])):
            if act == "send":
                title, body, prio, it = x; emit(t_last + 3600, coin, "support", title, body, prio)
                it.update(t=t_last + 3600, filled=t_last + 3600 if it["kind"] == "market" else None, expire_t=None)
                state["live"].append(it); state["support"].append(key)
        if coin == "BTC" and HOURLY_ON:
            import money_map as mm, numpy as np
            hh = arena.load_live(P["sym"]).reset_index(drop=True).iloc[-1000:].reset_index(drop=True)
            hh["Lb"], hh["Sa"] = mm.sides(hh, 24, 0.02); hh["bm"] = 3 * hh.close.pct_change().rolling(720).std() * np.sqrt(6)
            ph = plan_hourly(hh, b, state["live"]); tk = int(hh.t.iloc[-1]) + 3600
            if isinstance(ph, tuple) and state.get("hourly_t", 0) < tk:
                title, body, it = ph; emit(tk, coin, "hourly", title, body, 4)
                it.update(t=tk, filled=tk, expire_t=None); state["live"].append(it); state["hourly_t"] = tk
        H, L, C, T = P["H"], P["L"], P["C"], P["t"]
        for it in [x for x in state["live"] if x["coin"] == coin and not x.get("done")]:
            start = max(it["t"], it.get("checked", it["t"]))
            bars = [(int(T[k]), float(H[k]), float(L[k]), float(C[k])) for k in range(len(T)) if int(T[k]) >= start]
            for tc, title, body in track(it, bars, b.get("closed", []), now):
                emit(int(tc) + 3600, coin, "track", title, body + "\nNot financial advice." if "financial" not in body else body, 4)
            it["checked"] = t_last + 3600
    state["live"] = [x for x in state["live"] if not x.get("done") or now - x.get("t", 0) < 40 * 86400]
    os.makedirs(DIR, exist_ok=True)
    json.dump(state, open(STATE + ".tmp", "w"), indent=1); os.replace(STATE + ".tmp", STATE)
    if out:
        new = not os.path.exists(LOG)
        with open(LOG, "a", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COLS, extrasaction="ignore")
            if new: w.writeheader()
            w.writerows(out)
    for r in out: print(f"{r['time_wib']} WIB {r['coin']} {r['kind']}: {r['title']} sent={r['sent']}")
    print(f"entry alerts: {len(out)} rows")
    return out


if __name__ == "__main__":
    run()
