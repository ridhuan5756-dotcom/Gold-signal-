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

## Session 2 - live/backtest parity (49 tests passing)
**Fixed:** (1) live loss breakers never fired (outcomes were not fed to the risk manager); (2) daily limits reset on
restart; (3) live allowed overlapping signals per model x style; (4) live signals never timed out; (5) live R ignored
spread/slippage and scored entries that could not have filled; (6) MT5 bar times were treated as UTC
(`mt5_server_clock = "NY+7"`, verified against the Vantage terminal).
**Added:** `export` command, `compare --data-dir`, `GBI_MT5_PATH`; resampling no longer deletes H1/H4 bars that contain the
daily market break. Real-data report: `reports/real_xauusd_report.md`.
**Note:** outcomes recorded in a database before this change are optimistic and should not be mixed with new ones.

**First real-data result (Vantage XAUUSD, run 2026-12-15):** NO MODEL RECOMMENDED for scalping or intraday. Best
out-of-sample cell was A_BBMA scalping (+0.125R, n=66), not significant and negative in train and validation.
**Next:** owner confirms BBMA variant (docs/BBMA_RULES.md); any rule change must be re-tested on data not used to pick it.

## Session 3 - candidate strategies (56 tests passing)
**Fixed:** targets floored at 2R were measured before costs, so most such signals were dropped at entry (Model C: 237 of
369 on scalping). The floor now holds after spread/slippage; earlier Model C figures are superseded.
**Added:** D_ASIA (Asian-range breakout), E_PULLBACK (EMA20 pullback with HTF trend), F_SWEEP (previous-day sweep);
`compare --models`. Not enabled for the live scanner.
**Result** (`reports/real_xauusd_6models.md`): NO MODEL RECOMMENDED. This data has now been looked at; judge any further
change on new data (forward record, or older M5 history).

## Session 4 - remaining roadmap items (72 tests passing)
**Added:** opt-in economic calendar (`news.provider`, US news only), `signals` / `cancel` / `note`, recorded per-bar
spread, `optimise` (walk-forward re-optimisation), `drift` (live vs last backtest, also in the weekly report).
**Results on Vantage data:** per-bar spread changes little (M5 median 0.21, floor 0.30). Re-optimising did not produce an
edge: C_SMC scalping +0.007R (configured -0.064R); D_ASIA -0.086R (configured -0.015R).
`reports/real_xauusd_report.md` (3 models) is superseded by `reports/real_xauusd_6models.md`.
**Calendar:** enabled with owner approval (`news.provider = "forexfactory"`).
**Bug fixed:** the daily report crashed (`KeyError: side`) and retried every 30 s while no signal had ever been recorded.
**Auto-start and alerts:** scheduled task `GoldSignalScanner` registered with owner approval; health alerts added.
**Open:** BBMA variant (owner asked for research and a settings search).

## Session 5 - reconcile with `main`
**Ported:** manual `update` with revisions, regime-conditional walk-forward, `research` job, grade calibration,
historical news for backtests, spread unit option for CSV files, HANDOVER.md and two docs.
**Kept from the live line:** walk-forward selection rule, drift verdicts, per-bar spread model, news relevance rules.
repo_v1 signals and trades are unchanged (golden test). Nothing was tuned on real data.
