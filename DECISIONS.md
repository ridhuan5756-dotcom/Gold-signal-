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
| D18 | Walk-forward selection score = mean R - 1 SE with min-trade floor; ties/thin windows keep defaults | stops tiny-sample combos winning; 'no change' is the default action |
| D19 | WF verdict flags when re-optimisation does not beat fixed defaults OOS | optimisation must earn its complexity |
| D20 | FairEconomy weekly JSON as live provider; cache + 2h refresh; stale (48h)/out-of-coverage => INACTIVE | only no-key source reachable; unofficial so every failure mode degrades to an honest INACTIVE |
| D21 | Block USD >= high, plus medium only with keyword; "Unemployment Claims" excluded | broad keyword would block every Thursday |
| D22 | Backtests are news-blind unless `--news-csv` supplied; reports say so | feed has no history |
| D23 | Cancel = appended event; reason mandatory; closed signals cannot be cancelled; no outcome recorded | preserves immutable history; cancelled != loss |
| D24 | Cancellation notice is sent by default (opt-out `--no-notify`) | subscribers holding the trade must learn it was withdrawn |
| D25 | Updates stored as append-only `signal_revisions` + UPDATED event; effective levels derived | satisfies "never modify silently" while letting stop/targets be managed |
| D26 | Revisions apply from the next bar open; R measured vs ORIGINAL risk | no retroactive re-judging; breakeven exits show as 0R |
| D27 | Widening a stop needs `--allow-widen` and is flagged in the notice; entry is not updatable | discourages loss-chasing; keeps one signal = one entry |
| D28 | Regime-conditional selection must beat BOTH defaults and global optimisation OOS to be called supported | extra complexity has to earn its keep |
| D29 | Regime thresholds (ER 0.35, ATR ratio 2.0) stay untuned assumptions, flagged in the report | tuning them would add another overfitting degree of freedom |
| D30 | Drift = live mean R >= 2 SE below stored OOS baseline, only with >= 20 closed live signals; synthetic baselines ignored | avoid false alarms and apples-to-oranges comparisons |
| D31 | Scheduling left to OS cron/Task Scheduler; job only writes reports/DB rows | no resident daemon, no hidden automation |
| D32 | Per-bar spread replaces the constant when present; entry uses entry-bar spread, exits use exit-bar spread; decision uses signal-bar spread for the filter | closest candle-level approximation of real execution costs |
| D33 | `spread_point` configurable, default 0.01 | MT5 exports points, broker digits vary |

## Decisions that need the OWNER
1. Confirm/choose the BBMA variant (MA types, Reentry meaning, MHV/CSAK meaning, Zero Loss) - docs/BBMA_RULES.md.
2. Provide real XAUUSD history (>=2 years M5, ideally broker export) - needed before any conclusion.
3. Confirm the calendar source (unofficial free feed in place; an official/paid API is a drop-in swap) and the blackout window (30/30 min).
4. Final strategy selection (after seeing real-data report).
