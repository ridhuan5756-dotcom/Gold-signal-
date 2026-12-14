# ROADMAP
## V1 - functional signal bot  (code complete, awaiting real-data validation)
- [x] MT5 read-only source, CSV source, synthetic generator
- [x] BBMA indicators + setups (extreme, mhv, reentry, momentum; csak event)
- [x] Multi-timeframe bias, levels (entry/SL/TP1/TP2/RR), confidence + grades
- [x] SQLite immutable signal history + events + outcomes
- [x] Telegram format, events (TP/SL/cancel/update/expiry), daily/weekly summaries (CLI)
- [x] Text dashboard
- [ ] Live run on a Windows MT5 terminal (cannot be tested in the Linux sandbox)
## V2 - intelligence & filtering
- [x] Market-structure engine, Model B/C, risk gate, news filter framework, AI analyst (rule-based + optional LLM)
- [x] Backtester, metrics, bootstrap significance, cost sensitivity
- [x] Real economic-calendar provider (FairEconomy weekly feed + cache + staleness/coverage handling; historical CSV for backtests) - see docs/NEWS_FILTER.md
- [x] Signal-cancel command (`main.py cancel`, `main.py signals`)
- [ ] Manual signal-update command (cancel is done; update still open)
- [ ] Spread from historical bid/ask instead of constant
## V3 - research
- [x] Train/val/test with purging, walk-forward windows, comparison report, optimiser harness, promotion gate
- [x] Walk-forward re-optimisation (`python main.py walkforward`; per-window selection on train only, stitched OOS vs fixed defaults)
- [ ] Regime-conditional parameter sets
- [ ] Scheduled research job + continuous live-vs-backtest drift monitor
## Later: PostgreSQL, web dashboard, TP-management variants (BE after TP1 / Zero Loss), Model variants per BBMA teacher.
