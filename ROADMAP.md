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
- [x] Manual signal-update command (`main.py update`)
- [x] Per-bar historical spread in backtests (CSV `spread` column in MT5 points; fills, exits, spread filter and cost-sensitivity all use it; constant fallback)
## V3 - research
- [x] Train/val/test with purging, walk-forward windows, comparison report, optimiser harness, promotion gate
- [x] Walk-forward re-optimisation (`python main.py walkforward`; per-window selection on train only, stitched OOS vs fixed defaults)
- [x] Regime-conditional parameter sets (`main.py walkforward --by-regime`; compared against defaults and global optimisation)
- [x] Repeatable research job (`main.py research`, scheduling in docs/OPERATIONS.md) + live-vs-research drift monitor and grade calibration (`main.py drift`)
## Later: PostgreSQL, web dashboard, TP-management variants (BE after TP1 / Zero Loss), Model variants per BBMA teacher.
