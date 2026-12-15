# Operations: research and monitoring

Signal-only and paper-only. No job here places orders or changes the configuration.

## Research job
```
python main.py research --data-dir data            # MT5 files written by `export`
python main.py research --csv data/xauusd_m5.csv [--news-csv history.csv]
```
Runs the model comparison, writes `reports/research_YYYYMMDD.md` (`--out-dir`), and appends the live-vs-research
snapshot to it. For real data it also stores each out-of-sample result in `backtest_runs`, with a hash of the settings
that produced it (`params_version`, full settings in `strategy_params`). Synthetic runs store nothing.

It is not scheduled. `export` pulls a lot of history from the MT5 terminal; run it when the scanner can afford a pause.

## Live against research
```
python main.py drift
```
Per model and style: needs 20 closed live trades before judging, and flags only a live mean clearly below the last
saved backtest. Also prints grade calibration (does A+ beat A beat B?). A flag means "look", nothing changes by itself.

## Owner actions on an open signal
```
python main.py signals
python main.py update <id> --reason "breakeven" --sl 4100.0 [--tp1 X] [--tp2 X] [--allow-widen] [--no-notify]
python main.py cancel <id> [--note "news risk"] [--no-notify]
python main.py note <id> "text"
```
Nothing is edited: changes are appended (`signal_revisions`, `signal_events`). A revision applies only to bars that
open after it, and R is always measured against the original stop.

## Parameter studies (report only)
```
python main.py optimise --model C_SMC --data-dir data                 # walk-forward
python main.py optimise --model C_SMC --data-dir data --by-regime     # parameters per market regime
```
