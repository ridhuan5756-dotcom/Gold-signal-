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
