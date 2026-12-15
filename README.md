# Gold BBMA Intelligence (signal-only)

XAUUSD signal and research platform: Model A (pure BBMA), Model B (BBMA + SMC confirmation), Model C (pure SMC).
**No order execution exists in this project.** You trade manually.

```bash
pip install -r requirements.txt
python -m pytest                                   # 130 tests
python main.py compare --bars 40000                # SYNTHETIC demo -> reports/comparison_report.md
python main.py export                               # MT5 history -> data/mt5_*.csv (read-only; GBI_MT5_PATH in .env picks the broker)
python main.py compare --data-dir data --out reports/real_xauusd_report.md
python main.py compare --csv data/xauusd_m5.csv    # real research run (CSV: time,open,high,low,close,volume UTC)
cp .env.example .env                               # Telegram token/chat (optional)
python main.py scan --loop                         # live, read-only MT5 data (Windows) ; --csv for replay
python main.py forward-report [--send]              # A_BBMA vs A_BBMA_OA from the recorder database (read-only)
python main.py telegram-setup | telegram-test       # find your chat id, send a test message
python main.py scan --loop --paper --models C_SMC,D_ASIA --styles SCALPING   # record-only test run
python main.py news-update                          # download calendar, list coming US news
python main.py signals | cancel <id> [--no-notify] | note <id> "text"
python main.py update <id> --reason "breakeven" --sl 4100.0   # revise stop/targets, history kept
python main.py optimise --model C_SMC --data-dir data # walk-forward, report only
python main.py scan --loop --record A_BBMA,A_BBMA_OA   # both BBMA profiles, record only (docs/BBMA_RULES.md)
python main.py optimise --by-regime --model C_SMC --data-dir data   # parameters per market regime
python main.py research --data-dir data             # dated research report + baselines (docs/OPERATIONS.md)
python main.py drift                                # live vs last backtest, grade calibration
python main.py dashboard | summary --period daily [--send]
```
Config: `config/default.toml` (all strategy/risk/cost parameters). Docs: BLUEPRINT.md, docs/BBMA_RULES.md, docs/SMC_RULES.md,
DECISIONS.md, ROADMAP.md, PROGRESS.md, OWNER_BRIEF.md,
HANDOVER.md, docs/OPERATIONS.md, docs/NEWS_FILTER.md.

Trading gold with leverage is risky. Nothing here is financial advice or evidence of profitability.

## Auto-start and alerts (Windows)
```powershell
.\scripts\autostart.ps1            # register the task and start the paper-test scanner (C_SMC, D_ASIA scalping)
.\scripts\autostart.ps1 -Remove    # stop it and remove the task
Get-Content logs\scanner.out -Tail 20 -Wait   # watch it
```
It starts at logon, is checked every 5 minutes and never runs twice. After a VPS restart you still have to log in once
(MetaTrader 5 needs a desktop). Telegram messages: scanner started (with how long it was away), scanner broken
(3 failed cycles), no price data while the market is open, recovered. A cycle stuck for 10 minutes ends the process so
the task can restart it. Nothing can alert while the whole VPS is off; a missing daily report is the sign.
