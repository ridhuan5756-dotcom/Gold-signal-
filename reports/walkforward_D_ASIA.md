# Walk-forward re-optimisation: D_ASIA SCALPING

| Test window | Chosen on the past | Past R | Trades | Out-of-sample R |
|---|---|---|---|---|
| 2026-01-05..2026-04-01 | {'levels.sl_lookback': 3, 'levels.min_sl_atr': 1.5} | -0.017 | 36 | -0.209 |
| 2026-04-01..2026-06-26 | {'levels.sl_lookback': 5, 'levels.min_sl_atr': 1.5} | -0.013 | 29 | -0.061 |
| 2026-06-26..2026-09-19 | {'levels.sl_lookback': 5, 'levels.min_sl_atr': 1.5} | -0.096 | 27 | -0.027 |
| 2026-09-19..2026-12-14 | {'levels.sl_lookback': 10, 'levels.min_sl_atr': 0.5} | -0.006 | 16 | +0.048 |

- Re-optimised: 108 trades, -0.086R each, -9.2R total
- Configured parameters: 110 trades, -0.015R each, -1.6R total

A large gap between past R and out-of-sample R means the optimiser is fitting noise. Nothing is applied to the configuration.

Data: MT5 broker export (data/mt5_*.csv)
