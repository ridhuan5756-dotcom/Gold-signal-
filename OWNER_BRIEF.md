# OWNER BRIEF (plain language)
**What exists:** a signal-only gold bot. It reads closed candles, finds BBMA / SMC setups, applies risk rules, stores every
signal permanently, explains it, and can send it to Telegram. It **cannot place trades** - there is no trading code in it,
and an automated test checks that.

**The three strategies** are built separately so they can be compared fairly: A = BBMA only, B = BBMA with SMC as a
filter, C = SMC only. Same data, same costs, same rules, results judged on data the system never tuned on.

**What I can honestly tell you today:** nothing about which one is best. I had no real gold data here. On random
(synthetic) data none of the models has an edge - which is the correct answer and proves the report does not flatter
strategies. The report will say "NO MODEL RECOMMENDED" until a model shows a statistically significant profit after costs.

**What I need from you**
1. Real XAUUSD M5 history (CSV: `time,open,high,low,close,volume`, UTC; 2+ years) - then run
   `python main.py compare --csv yourfile.csv`.
2. Confirm your BBMA version (docs/BBMA_RULES.md lists 4 places where teachers differ - I did not guess silently).
3. A Telegram bot token + chat id in `.env` (never share them in chat) and, for live use, MetaTrader 5 on Windows (no login/password is ever asked).
4. News: live mode now pulls this week's economic calendar automatically (free, unofficial feed) and pauses signals 30 min around high-impact USD releases. If the feed is down or stale, signals are labelled "NEWS FILTER INACTIVE" instead. For backtests you may supply a historical calendar CSV (docs/NEWS_FILTER.md).

**Commands:** `python main.py compare|backtest|walkforward|scan|signals|update|cancel|dashboard|summary|init-db` - see README. `update` revises the stop/targets of an open signal and `cancel` withdraws it; both need a reason, notify Telegram subscribers and keep the original signal in the history. `cancel` withdraws an open signal with a mandatory reason and tells Telegram subscribers; the original signal stays in the history.
**Decision rights:** you choose the final strategy; the system only recommends from evidence and never changes live settings itself.
