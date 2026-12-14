# Walk-forward re-optimisation: A_BBMA / INTRADAY

> **SYNTHETIC DATA** - pipeline demonstration only, not evidence about real XAUUSD.

- Data: SYNTHETIC seed=7 bars=40000
- Grid (27 combinations): `{'bbma.touch_tol_atr': [0.1, 0.15, 0.25], 'bbma.mhv_window': [6, 10, 15], 'levels.sl_atr_buffer': [0.15, 0.25, 0.4]}`
- Per window: parameters chosen on TRAIN trades only (score = mean R - 1 SE, min-trade floor, ties -> defaults); evaluated on the next unseen TEST span; trades straddling span borders are purged.

| # | Test span | Chosen params | Train n / exp R | OOS n / exp R | Defaults OOS n / exp R |
|---|---|---|---|---|---|
| 1 | 2024-02-16..2024-03-10 | {'bbma.touch_tol_atr': 0.15, 'bbma.mhv_window': 10, 'levels.sl_atr_buffer': 0.25} (fallback: defaults) | 9 / -0.909 | 8 / -0.224 | 8 / -0.224 |
| 2 | 2024-03-10..2024-04-02 | {'bbma.touch_tol_atr': 0.25, 'bbma.mhv_window': 10, 'levels.sl_atr_buffer': 0.15} | 15 / -0.485 | 4 / -1.039 | 1 / -1.029 |
| 3 | 2024-04-02..2024-04-25 | {'bbma.touch_tol_atr': 0.25, 'bbma.mhv_window': 10, 'levels.sl_atr_buffer': 0.15} | 17 / -0.428 | 5 / +4.023 | 4 / +3.941 |
| 4 | 2024-04-25..2024-05-18 | {'bbma.touch_tol_atr': 0.15, 'bbma.mhv_window': 10, 'levels.sl_atr_buffer': 0.25} (fallback: defaults) | 5 / +2.947 | 9 / -0.611 | 9 / -0.611 |

## Stitched out-of-sample result

| Variant | Trades | Win% | PF | Mean R | 95% CI | p (H0 <= 0) |
|---|---|---|---|---|---|---|
| Re-optimised | 26 | 23% | 1.42 | +0.333 | [-0.648, +1.566] | 0.271 |
| Fixed defaults | 22 | 23% | 1.43 | +0.338 | [-0.713, +1.649] | 0.258 |

**Verdict:** INSUFFICIENT DATA (stitched OOS n=26 < 30)

## Parameter stability (how often each value was chosen)

- `bbma.touch_tol_atr`: 0.15: 2x, 0.25: 2x
- `bbma.mhv_window`: 10: 4x
- `levels.sl_atr_buffer`: 0.25: 2x, 0.15: 2x

Unstable choices (no value dominating) suggest the optimiser is fitting noise.

## Caveats
- Searching many combinations per window can still pick lucky parameters; only the stitched OOS result above is an honest estimate.
- Risk-gate state (daily caps) is simulated continuously over the full history, not reset per window.
- Report only: no parameter is applied automatically. Any change needs the promotion gate plus owner approval.