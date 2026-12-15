# Walk-forward re-optimisation: C_SMC SCALPING

| Test window | Chosen on the past | Past R | Trades | Out-of-sample R |
|---|---|---|---|---|
| 2026-01-05..2026-04-01 | default | +0.219 | 41 | -0.182 |
| 2026-04-01..2026-06-26 | {'smc.sweep_window': 20, 'smc.pivot_left': 5} | +0.445 | 53 | +0.136 |
| 2026-06-26..2026-09-19 | {'smc.sweep_window': 20, 'smc.pivot_left': 5} | +0.257 | 43 | +0.001 |
| 2026-09-19..2026-12-14 | {'smc.sweep_window': 20, 'smc.pivot_left': 5} | +0.075 | 57 | +0.029 |

- Re-optimised: 194 trades, +0.007R each, +1.4R total
- Configured parameters: 187 trades, -0.064R each, -11.9R total

A large gap between past R and out-of-sample R means the optimiser is fitting noise. Nothing is applied to the configuration.

Data: MT5 broker export (data/mt5_*.csv)
