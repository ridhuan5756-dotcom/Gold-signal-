# DECISIONS (ADR log)

| # | Decision | Reason / consequence |
|---|---|---|
| D1 | Code under package `gbi/` | avoids shadowing `telegram`, `data`, `config` |
| D2 | Decide on closed bar, fill at next open, costs on every trade | no look-ahead; identical for all models |
| D3 | One open trade per model x style; entry missed if fill breaks SL or RR<2 | realistic, avoids overlapping-outcome bias |
| D4 | SL checked before TP in the same bar | conservative |
| D5 | Outcome = SL or TP2 (TP1 flagged) | simple, comparable; Zero-Loss/BE management not modelled yet |
| D6 | Signals immutable via DB triggers; changes = events | owner requirement "never modify silently" |
| D7 | Consecutive-loss breaker resets next UTC day | first version never reset and locked the system out permanently (found in testing) |
| D8 | Zero-width BB (flat data) never yields a setup | test with flat prices produced spurious extremes both ways |
| D9 | MHV implemented as failure-to-re-extreme, volume ignored | tick volume unreliable; name ambiguity flagged |
| D10 | CSAK = event + optional veto (off); Zero Loss not implemented | no defensible rule; "if applicable" in brief |
| D11 | Model C TP2 floored at 2R / capped 4R | SMC targets discretionary; floor equals the min-RR rule |
| D12 | News filter has no bundled provider; reports INACTIVE | avoids fabricating "checked" status |
| D13 | AI = text only, after the gate | cannot override rules by construction |
| D14 | Optimiser never reads TEST; promotion is report-only | no automatic strategy deployment |
| D15 | Bonferroni over model x style cells | 6 comparisons on one dataset |
| D16 | No credentials of any kind for MT5 (attaches to running terminal) | brief safety rule |
| D17 | tomllib config + minimal .env loader, no extra deps | small supply-chain surface |
| D18 | Live scanner follows backtest rules: next-bar fill with costs, time exit, one open trade per model x style, daily limits read from the DB | live statistics and circuit breakers must match what was tested |
| D19 | MT5 server clock is a setting, default NY+7 (follows US DST) | bar times are broker time; verified on Vantage: daily break always ends 01:00 server |
| D20 | Each style is split over its own base-timeframe history | intraday (M15) has far more data than scalping (M5) |
| D21 | Real runs use the broker's native H1/H4 bars | same bars the live scanner reads |
| D22 | Per-bar spread = max(configured, recorded) | MT5 history records tight spreads; using it alone would flatter results |
| D23 | Calendar download is opt-in (`news.provider`) | external source; the owner chooses it |
| D24 | Regime-conditional parameter sets not built | with no proven edge they would mainly fit noise |

D25. Unattended scanner: one instance (file lock), Telegram alerts after 3 failed cycles or 30 min without data while the
market is open (holidays can raise a false alert), hang guard via `faulthandler`, restart by a 5-minute scheduled task.

Ported from `main` (renumbered here):

| # | Decision | Why |
|---|---|---|
| D26 | Stop/target changes are append-only `signal_revisions` plus an UPDATED event | never modify silently |
| D27 | A revision applies from the next bar open; R is measured against the ORIGINAL risk | no retroactive re-judging |
| D28 | Widening a stop needs `--allow-widen`; entry cannot be changed | discourages loss-chasing |
| D29 | Regime-conditional walk-forward is a report; "better" means beating configured AND re-optimised out of sample (replaces D24's "not built") | extra complexity has to earn its keep |
| D30 | Backtests are news-blind unless `--news-csv` is given, and the report says so | the feed has no history |
| D31 | Kept from the live line over `main`: walk-forward selection rule, drift verdicts, news relevance rules, cancel note default | one implementation each; no behaviour change to signals |
| D32 | Two record-only candidates, `H_DONCHIAN` (20-bar Donchian breakout) and `I_LDN_NY` (London range continuation into New York), M15 only, rules fixed in `forward_models.py` before any real-data run; recorded and tracked, never sent to Telegram; no search over variants | owner asked for them on 2026-12-15; `docs/INDICATOR_RESEARCH.md` has the (weak) evidence; judged on forward data only, >= 30 closed trades per model x style |
| D33 | Two more record-only candidates, `J_MOMENTUM` (first M5 impulse bar of a move: body >= 1 ATR, close in the outer quarter, breaks the 10-bar extreme) and `K_PYRAMID` (add-on entry 3-12 bars after an impulse, pullback within 50% of its range, first close beyond the pullback extreme), M5 scalping only, rules fixed in `scalp_models.py` before any real-data run; same shared stop and 2R target as H and I; recorded, never sent to Telegram; K is a trade of its own, not position stacking | owner asked on 2026-12-18 for a higher-risk, more frequent style; no evidence yet; judged on forward data only, >= 30 closed trades per model, no tuning |

## Decisions that need the OWNER
1. Confirm/choose the BBMA variant (MA types, Reentry meaning, MHV/CSAK meaning, Zero Loss) - docs/BBMA_RULES.md.
2. Provide real XAUUSD history (>=2 years M5, ideally broker export) - needed before any conclusion.
3. Choose an economic-calendar source. (Done: ForexFactory weekly feed, enabled.)
4. Final strategy selection (after seeing real-data report).
