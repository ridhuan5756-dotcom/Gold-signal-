# PROGRESS
## Session 1 - foundation + V1 core + research infrastructure
**Done** (39 tests passing, `python -m pytest`): all items ticked in ROADMAP.md.
**Checks run:** unit/causality/integrity/e2e tests; safety grep (no order API, no credential handling); dependency review
(numpy/pandas only at runtime); secrets only via env (`.env` git-ignored).
**Bugs found & fixed by testing:** (1) pandas 3 datetime resolution broke as-of lookup (`as_unit('ns')`); (2) consecutive-loss
breaker never reset (D7); (3) zero-width bands produced false extremes (D8).
**Known issues / not done**
- No real market data was available: the comparison report in `reports/` is on SYNTHETIC random-walk data and shows
  *no edge*, as it should. It validates the pipeline only.
- Trade counts are low (strict RR>=2 + HTF alignment); real multi-year data is required for any verdict.
- MT5 adapter, Telegram HTTP sender and Anthropic provider are untested against live services (no access here).
- BBMA rule variant unverified with the owner (see DECISIONS "needs OWNER").
- Cost multipliers >=2x can trip the spread filter, which removes trades rather than reducing R (noted in report).
**Next:** owner supplies data + BBMA variant -> run `python main.py compare --csv <file>`; wire walk-forward re-optimisation; calendar provider.

## Session 2 - walk-forward re-optimisation
**Done:** `gbi/research_engine/walkforward.py` + `main.py walkforward` (+ tests). Per rolling window: one backtest per grid
combination, parameters chosen on trades fully inside the TRAIN span (score = mean R - 1 SE, min-trade floor, fallback to
defaults), evaluated on the next unseen TEST span; stitched OOS series is bootstrapped and compared with fixed defaults;
parameter-stability table shows whether choices are noise. Test proves chosen params for early windows are unchanged when
all later data is deleted. Report-only: never edits config (D14).
**Limits:** synthetic data only so far (verdict INSUFFICIENT DATA, n=26); risk-gate state runs continuously over full history; grid is
small by design (27 combos) to limit selection luck - widen only with more data.

## Session 3 - real economic calendar
**Done:** `gbi/news_filter/providers.py` (FairEconomy feed, atomic JSON cache, fallback to cache), `NewsFilter` rewritten around a
`Calendar` object (coverage + fetched_at), `build_news_filter()` factory, scanner refreshes each cycle, `--news-csv` for backtests,
reports state whether news was applied. 53 tests (offline: real feed snapshot in `tests/fixtures`, network mocked).
**Verified live:** feed reachable from this environment; Core PPI blackout detected at the right UTC time.
**Caveats:** unofficial feed, current week only, no history (backtests need a CSV); weekly claims intentionally not blocking.

## Session 4 - signal cancel
**Done:** `python main.py signals` (list open) and `python main.py cancel <id|prefix> --reason "..." [--no-notify]`
(`gbi/signal_engine/admin.py`). Appends a CANCELLED event only - the signal row and earlier events are untouched (DB triggers still
enforce this); sends the standard cancellation Telegram notice unless `--no-notify`; cancelled signals get no outcome row so they never
count as wins/losses; the dashboard shows the cancelled count. 61 tests.
**Refusals (exit code 2):** missing reason, id < 4 hex chars or with wildcards, unknown/ambiguous prefix, signal already closed (TP2/SL/CANCELLED/EXPIRED/TIME).
**Note:** cancelling after TP1 is allowed but flagged in the event note; the remaining position's result is not recorded.

## Session 5 - manual signal update
**Done:** `python main.py update <id|prefix> --reason "..." [--sl X] [--tp1 X] [--tp2 X] [--allow-widen] [--no-notify]`.
Appends rows to the new append-only `signal_revisions` table (field, old, new, reason, time) plus an UPDATED event; the signal row is never
edited. Telegram "SIGNAL UPDATE" notice sent by default. The live tracker applies a revision only to bars that OPEN at/after it
(never retroactive) and always scores R against the ORIGINAL 1R, so a breakeven stop that is hit is 0R, not hidden. 71 tests.
**Rules enforced:** reason mandatory; open signals only; no-op rejected; stop may not move away from entry unless `--allow-widen` (recorded in the note);
stop beyond entry (locking profit) only after TP1; TP1/TP2 on the profit side, TP2 beyond TP1; TP1 frozen once reached; comment-only updates allowed.
**Note:** `entry` cannot be updated (a different entry is a different signal - cancel and let the engine issue a new one).

## Session 6 - regime-conditional walk-forward
**Done:** `gbi/research_engine/regime_wf.py` + `python main.py walkforward --by-regime`. Per window and per regime
(TREND_UP/TREND_DOWN/RANGE/VOLATILE) the best parameter set is chosen from TRAIN trades of that regime only (1-SE score, min-trade floor,
fallback to defaults) and scored on the next unseen span; stitched OOS series for defaults vs global vs regime-conditional are compared
with bootstrap significance. Refactored the combo-backtest loop into a shared helper (`_run_all_combos`), global WF unchanged.
**Finding on synthetic data:** both optimisers did WORSE out of sample than fixed defaults (classic overfit) - the report makes that visible.
**Caveats:** most regime-window choices fall back to defaults at realistic sample sizes; merged regime trades are de-overlapped (approximation of a live switch).

## Session 7 - research job + continuous quality evaluation
**Done:** `main.py research` (compare -> dated report -> OOS baselines + parameter-snapshot hash stored in DB -> live snapshot appended),
`main.py drift` (COLLECTING / NO BASELINE / SYNTHETIC BASELINE / OK / DRIFT per model x style; grade calibration A+>A>B check),
docs/OPERATIONS.md with cron / Task Scheduler recipes. Synthetic baselines are stored but deliberately never used for comparison.
**Caveat:** live samples stay tiny for months; DRIFT = "re-run research and look", never an automatic change.

## Session 8 - historical spread
**Done:** CSV `spread` column (MT5 points -> price via `costs.spread_point`, default 0.01 for 2-digit XAUUSD brokers) flows through the
backtester: entry fill (ask for buys), short exits at ask, time-exit, and the risk spread filter now use the actual bar spread, so spikes block
trades exactly like live. NaN/missing falls back to the constant. Cost-sensitivity multipliers scale per-bar spreads too. Reports state which spread
model was used. `use_bar_spread=false` forces the constant. 88 tests.
**Check your broker:** if your gold quotes have 3 decimals the point is 0.001 - set `costs.spread_point` accordingly (a wrong value silently mis-sizes costs).
**Caveat:** bar spread is the spread recorded at bar OPEN in the MT5 rate; intrabar spread widening is not captured.
