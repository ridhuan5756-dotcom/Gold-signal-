# Operations: scheduled research and monitoring

Nothing here changes production settings. All jobs are read-only with respect to configuration.

## Daily/weekly research job
```
python main.py research --csv data/xauusd_m5.csv [--news-csv history.csv]
```
Runs the three-model comparison on the full history, writes `reports/research_YYYYMMDD.md`, stores each model x style
out-of-sample result (and a hash of the exact parameter snapshot, `params_version`) in `backtest_runs` / `strategy_params`,
and appends the live-vs-research snapshot to the report. Re-export your CSV first so new bars are included.

Schedule it with the OS scheduler (the process exits when done):
- Linux/macOS cron, Sundays 06:00 UTC: `0 6 * * 0  cd /path/to/Gold-signal- && python main.py research --csv data/xauusd_m5.csv`
- Windows Task Scheduler: weekly task running `python main.py research --csv data\xauusd_m5.csv` in the project folder.
- Optional Telegram digest: `python main.py summary --period weekly --send`.

## Continuous quality evaluation
```
python main.py drift [--min-live 20]
```
| Status | Meaning |
|---|---|
| COLLECTING | fewer than `min-live` closed live signals; nothing is judged |
| NO BASELINE | no stored research result for this model/style |
| SYNTHETIC BASELINE | baseline came from synthetic data, deliberately not compared |
| OK | live mean R within 2 standard errors of the research OOS mean |
| DRIFT | live mean R >= 2 SE **below** research OOS - re-run research and review; never auto-changed |
Also prints **grade calibration**: whether A+ > A > B live. If not, the confidence score is not predictive and should not drive sizing.
Cancelled signals have no outcome and are excluded. Live results are tiny samples for a long time; a flag is a prompt to look, not proof.
