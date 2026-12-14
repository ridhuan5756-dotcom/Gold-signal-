# Gold BBMA Intelligence (signal-only)

XAUUSD signal and research platform: Model A (pure BBMA), Model B (BBMA + SMC confirmation), Model C (pure SMC).
**No order execution exists in this project.** You trade manually.

```bash
pip install -r requirements.txt
python -m pytest                                   # 39 tests
python main.py compare --bars 40000                # SYNTHETIC demo -> reports/comparison_report.md
python main.py compare --csv data/xauusd_m5.csv    # real research run (CSV: time,open,high,low,close,volume[,spread] UTC; spread in MT5 points)
cp .env.example .env                               # Telegram token/chat (optional)
python main.py walkforward --model A_BBMA --style INTRADAY --csv data/xauusd_m5.csv  # walk-forward re-optimisation report
python main.py walkforward --by-regime --csv data/xauusd_m5.csv   # per-regime parameter selection
python main.py research --csv data/xauusd_m5.csv   # repeatable research job (see docs/OPERATIONS.md)
python main.py drift                                 # live results vs research baseline
python main.py scan --loop                         # live, read-only MT5 data (Windows) ; --csv for replay
python main.py signals                              # list open signals
python main.py update <id> --reason "breakeven" --sl 2350.0   # revise stop/targets (history preserved)
python main.py cancel <id> --reason "news risk"     # withdraw an open signal (history preserved)
python main.py dashboard | summary --period daily [--send]
```
News: live economic-calendar blackout (docs/NEWS_FILTER.md). Config: `config/default.toml` (all strategy/risk/cost parameters). Docs: BLUEPRINT.md, docs/BBMA_RULES.md, docs/SMC_RULES.md,
DECISIONS.md, ROADMAP.md, PROGRESS.md, OWNER_BRIEF.md.

Trading gold with leverage is risky. Nothing here is financial advice or evidence of profitability.
