# Standards

Working standards for this project. Each one is dated. A standard changes only by writing the new version here, with
the date and the reason, so the old way of working can always be traced. Principles (findings) live on the website;
this file is about HOW we work and report.

Goal of the whole project: data backed, high quality decisions. Not commentary.

---

## S1. Market update (v2, 5 Dec 2026)

Why v2: on 5 Dec 2026 Wahyu pointed out that updates mixed tested signals with untested opinions ("but maybe"),
which made clear tested calls (for example the BTC short from 59k to 61k) look uncertain, and he missed them.
Trading here is for income, not fun, so every update must end in a decision he can act on.

### Order of the update
1. Data first, in tables, every number with its source:
   price, positioning (crowd, open interest, funding, top traders, Hyperliquid), longs and shorts opened and closed,
   liquidations, volume, flows (ETF, Coinbase premium, stablecoins, US markets), hour by hour when a big move happened,
   levels, tested signals, paper account and the result of the previous decisions.
2. Explanation: what happened and why, at three levels (micro = hours, medium = days, big = weeks).
   Untested observations may appear here, labelled "untested, context only". They never change the decision.
3. **Decision box, last.** It is the summary.
   Whenever a support is live, the update shows its scorecard (website "Support scorecard": flags, crowd thinned,
   fuel rebuilding, visits) with strong or weak on each line.

### Decision box rules
- For each coin, exactly one of three outcomes:
  1. **ENTER now**: a tested signal is active.
  2. **IF (trigger) THEN enter**: a tested setup that needs a price or crowd condition first.
  3. **WAIT**: no tested setup, or tested signals disagree. Always say what would end the wait.
- Every order states: tested or untested, entry, stop (invalidation), take profit or exit rule, close date if any,
  risk as % of capital, and position size as % of capital (position = risk / distance to stop).
- Every tested order states its evidence in one line: win rate, average result per trade in R (R = the amount risked),
  number of trades, and the two periods it was tested on.
- No "maybe", "watch" or "consider" without a concrete trigger and the action that follows it.

### Tested vs untested
- **Tested** = rule written down BEFORE looking at results, checked on past data in two separate periods, and it held
  in both (one-sided call: 65% or more in both periods; trade method: positive average result per trade), with its
  numbers on record (website principles, research/ scripts, System v1).
- **Untested** = an idea not checked against history. Allowed in the Decision box only when no tested order exists for
  that coin, always labelled "untested", and with at most half the normal risk (max 1% of capital).
- A WAIT is never the whole answer (Wahyu, 17 Dec 2026: 50 days with almost no trade). When no tested long exists, the
  Decision box also gives one ACTION FOR THOSE WHO WANT TO ACT: an untested order with entry, stop, target and risk at
  most 1% (0.5% when the money logic leans against it), with the odds we know and why it is untested. Wahyu decides.
- Claude's own judgement that is not tested never overrides a tested signal.

### Conflicts
- If tested rules point opposite ways: **WAIT**. No new trade, no flipping from short to long or back.
- Trades already open keep following their own stops and exits.
- Waiting is always an allowed decision.

### Risk
- Tested signals: System v1 sizing, 0.5% of capital per score point (score 3 to 5 = 1.5% to 2.5%).
- Tested setups outside System v1 (for example the support long, Principle 43/44): 1%.
- Untested: at most 1% (half of normal).
- Remind of the size every time: the edge only works when every trade uses the same size, losses included.

### Record keeping
- Every Decision box row is logged in `data/setups/log.csv` (time, coin, side, grade, entry, stop, take profit, close by,
  basis). Conditional orders are logged with grade "conditional".
- The next update reports what happened to the previous decisions (filled, stopped, hit target, expired).

### Style
- Data first, explanation at the bottom, never mixed.
- Plain words; any abbreviation explained once. No em dashes.
- Say "tidak tahu" (don't know) instead of guessing.
- End with "Not financial advice."

---

## S4. Phone notifications (6 Dec 2026)

Two kinds only:
1. Big move (collector/alerts.py): 24 h volume 2.6x = "big move likely", 4x = stronger; since 6 Dec 2026 also
   "fast move" (an hour that moved half a big move, Principle 38) and "big move STARTING" (an hour with 8x normal volume
   inside an episode that was already alerted, at most every 12 hours), so a second wave is not missed. Each carries the
   tested direction odds of the moment (risk table: crowd row x liquidation side within 2%) and the model's long and
   short liquidations within 2%, 5% and 10% of the price. These say WHEN, not a trade.
   Replay of the 30 days to 6 Dec: about 9 messages a week for BTC and ETH together.
2. Tested entries (collector/entry_alert.py), asked for by Wahyu on 6 Dec so tested entries are not missed:
   the morning System v1 signals (sent about 08:10 WIB, after the 07:00 to 08:00 candle the system enters on; score 3+, also a signal that fires again), System v1 resting orders, support longs
   (Principle 43 with 0 flags plus Principle 44 crowd thinner than at the low), and what happens to each entry sent
   (filled, stop hit, take profit hit, time or rule exit, cancel the order). Same conflict rule as S1: signals that
   disagree, or point against a trade System v1 still holds, send nothing.
   (The hourly crowd short of Principle 47 passed its test but is not sent: Wahyu, 6 Dec 2026, thin edge.)
   LONGS FIRST (Wahyu, 9 Dec 2026): every tested long is sent; a short only when it is a top short, i.e. a signal that
   earned +0.30R or more per trade in both periods (now only the Crowd ratio short). A long is blocked only by a NEW short
   entry the same morning (WAIT); a short already held, a short that only extends a held one, or a pending short order
   does not block it (research/hold_block_check.py, 15 Dec 2026). Same rule in the Decision box of a market update.
Message style: title = coin and action ("BTC: SHORT now", "ETH: SET BUY ORDER at 1,277"); body = entry, stop, take
profit or exit, risk and position size as % of capital, one line why, one line past record, "Not financial advice."
The past record is the method as the system takes it (score 3+, choppy filter), from research/method_stats.json.
Everything else (fast-move, lean flips, signal-board heads-ups) stays muted.

## S2. Adding new data (4 Dec 2026)

More data costs time and, worse, adds noise that muddles decisions. A source joins only if it passes the quality bar
on its own AND adds something the existing data does not already say. Pass/fail rules are written before the history is
looked at (`research/data_value.py`). Dropped sources are listed in the website's "tested and found not to work" note so
they are not checked again.

## S3. Research (Nov 2026, restated 5 Dec 2026)

- Rules are written before results are seen (pre-registered), committed to git before the run.
- Two periods; quality bar 65% in both for one-sided calls; 50/50 means skip.
- Findings that pass are appended to the end of the website principles, with the script in `research/`.
- A dry run on random numbers is used to check the code; the rules may be tightened before the real run (and that is
  written down), never after.
