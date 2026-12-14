# Gold BBMA Intelligence (signal-only)

XAUUSD signal and research platform: Model A (pure BBMA), Model B (BBMA + SMC confirmation), Model C (pure SMC).
**No order execution exists in this project.** You trade manually.

```bash
pip install -r requirements.txt
python -m pytest                                   # 64 tests
python main.py compare --bars 40000                # SYNTHETIC demo -> reports/comparison_report.md
python main.py export                               # MT5 history -> data/mt5_*.csv (read-only; GBI_MT5_PATH in .env picks the broker)
python main.py compare --data-dir data --out reports/real_xauusd_report.md
python main.py compare --csv data/xauusd_m5.csv    # real research run (CSV: time,open,high,low,close,volume UTC)
cp .env.example .env                               # Telegram token/chat (optional)
python main.py scan --loop                         # live, read-only MT5 data (Windows) ; --csv for replay
python main.py telegram-setup | telegram-test       # find your chat id, send a test message
python main.py scan --loop --paper --models C_SMC,D_ASIA --styles SCALPING   # record-only test run
python main.py dashboard | summary --period daily [--send]
```
Config: `config/default.toml` (all strategy/risk/cost parameters). Docs: BLUEPRINT.md, docs/BBMA_RULES.md, docs/SMC_RULES.md,
DECISIONS.md, ROADMAP.md, PROGRESS.md, OWNER_BRIEF.md.

Trading gold with leverage is risky. Nothing here is financial advice or evidence of profitability.
