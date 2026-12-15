# ROADMAP
## V1 - functional signal bot  (code complete, awaiting real-data validation)
- [x] MT5 read-only source, CSV source, synthetic generator
- [x] BBMA indicators + setups (extreme, mhv, reentry, momentum; csak event)
- [x] Multi-timeframe bias, levels (entry/SL/TP1/TP2/RR), confidence + grades
- [x] SQLite immutable signal history + events + outcomes
- [x] Telegram format, events (TP/SL/cancel/update/expiry), daily/weekly summaries (CLI)
- [x] Text dashboard
- [x] Live run on a Windows MT5 terminal (Vantage, record-only, Telegram + daily/weekly reports)
## V2 - intelligence & filtering
- [x] Market-structure engine, Model B/C, risk gate, news filter framework, AI analyst (rule-based + optional LLM)
- [x] Backtester, metrics, bootstrap significance, cost sensitivity
- [x] Economic-calendar provider (ForexFactory weekly feed; off until enabled)
- [x] Signal-cancel command & manual update CLI
- [x] Recorded per-bar spread, with the configured spread as floor
## V3 - research
- [x] Train/val/test with purging, walk-forward windows, comparison report, optimiser harness, promotion gate
- [x] Walk-forward re-optimisation loop (`optimise`, report only)
- [x] Regime-conditional parameter sets (`optimise --by-regime`, report only)
- [x] Live-vs-backtest drift monitor (`drift`, and in the weekly report)
- [x] Scanner auto-start (Windows scheduled task, `scripts/autostart.ps1`) with Telegram health alerts
- [x] Repeatable research job (`research`, docs/OPERATIONS.md); not scheduled
## Later: PostgreSQL, web dashboard, TP-management variants (BE after TP1 / Zero Loss), Model variants per BBMA teacher.
