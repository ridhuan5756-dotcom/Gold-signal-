# Comparative Research Report: Model A (BBMA) vs Model B (BBMA+SMC) vs Model C (SMC)

- Data: MT5 broker export (data/mt5_*.csv)
- Identical data, spread/slippage, risk rules and split for every model. Trades straddling segment borders are purged.
- Statistics in R (1R = initial risk). Verdicts use the OOS segment only, Bonferroni-adjusted across all model x style cells.

## SCALPING

Range 2025-07-17 -> 2026-12-14. Train ..2026-04-01; validation ..2026-07-13; **out-of-sample test** ..2026-12-14

| Model | Segment | Trades | Win% | PF | Expectancy R | Max DD R |
|---|---|---|---|---|---|---|
| A_BBMA | train | 109 | 29% | 0.95 | -0.036 | 17.8 |
| A_BBMA | val | 51 | 18% | 0.58 | -0.354 | 25.4 |
| A_BBMA | test | 66 | 29% | 1.17 | +0.125 | 14.4 |
| B_HYBRID | train | 44 | 30% | 0.91 | -0.062 | 10.2 |
| B_HYBRID | val | 18 | 17% | 0.57 | -0.366 | 10.4 |
| B_HYBRID | test | 15 | 13% | 0.52 | -0.423 | 9.7 |
| C_SMC | train | 66 | 39% | 1.26 | +0.149 | 5.9 |
| C_SMC | val | 30 | 33% | 0.87 | -0.086 | 7.3 |
| C_SMC | test | 36 | 33% | 0.94 | -0.040 | 10.7 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | +0.125 | [-0.324, +0.621] | 0.293 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| B_HYBRID | -0.423 | [-1.013, +0.520] | 1.000 | INSUFFICIENT DATA (n=15 < 30) |
| C_SMC | -0.040 | [-0.496, +0.467] | 1.000 | NO EDGE (OOS expectancy <= 0) |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | +0.264 | +0.125 | +0.046 | n/a |
| B_HYBRID | -0.139 | -0.423 | -0.412 | n/a |
| C_SMC | +0.077 | -0.040 | -0.108 | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2026-01-05..2026-04-01: n=46 -0.37, 2026-04-01..2026-06-26: n=39 -0.15, 2026-06-26..2026-09-19: n=45 -0.37, 2026-09-19..2026-12-14: n=33 +0.39
- B_HYBRID: 2026-01-05..2026-04-01: n=18 -0.56, 2026-04-01..2026-06-26: n=15 -0.24, 2026-06-26..2026-09-19: n=10 -0.48, 2026-09-19..2026-12-14: n=8 -0.58
- C_SMC: 2026-01-05..2026-04-01: n=18 -0.06, 2026-04-01..2026-06-26: n=25 -0.26, 2026-06-26..2026-09-19: n=15 +0.01, 2026-09-19..2026-12-14: n=26 +0.09

**Recommendation (SCALPING):** NO MODEL RECOMMENDED: none shows a statistically supported out-of-sample edge after costs. Do not trade this style on these results.

## INTRADAY

Range 2022-09-20 -> 2026-12-14. Train ..2024-11-01; validation ..2025-09-06; **out-of-sample test** ..2026-12-14

| Model | Segment | Trades | Win% | PF | Expectancy R | Max DD R |
|---|---|---|---|---|---|---|
| A_BBMA | train | 152 | 23% | 0.86 | -0.109 | 33.8 |
| A_BBMA | val | 65 | 22% | 0.77 | -0.180 | 16.8 |
| A_BBMA | test | 87 | 18% | 0.81 | -0.155 | 18.6 |
| B_HYBRID | train | 57 | 18% | 0.61 | -0.323 | 19.7 |
| B_HYBRID | val | 20 | 25% | 0.98 | -0.012 | 11.1 |
| B_HYBRID | test | 27 | 15% | 0.57 | -0.372 | 14.2 |
| C_SMC | train | 64 | 27% | 0.91 | -0.062 | 16.5 |
| C_SMC | val | 21 | 14% | 0.56 | -0.378 | 11.0 |
| C_SMC | test | 48 | 27% | 1.02 | +0.013 | 8.6 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | -0.155 | [-0.540, +0.302] | 1.000 | NO EDGE (OOS expectancy <= 0) |
| B_HYBRID | -0.372 | [-0.863, +0.281] | 1.000 | INSUFFICIENT DATA (n=27 < 30) |
| C_SMC | +0.013 | [-0.445, +0.524] | 0.465 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | -0.157 | -0.155 | -0.097 | n/a |
| B_HYBRID | -0.335 | -0.372 | -0.313 | n/a |
| C_SMC | +0.157 | +0.013 | -0.019 | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2024-02-18..2024-11-01: n=63 -0.36, 2024-11-01..2025-07-17: n=54 -0.17, 2025-07-17..2026-04-01: n=53 -0.12, 2026-04-01..2026-12-14: n=45 -0.22
- B_HYBRID: 2024-02-18..2024-11-01: n=23 -0.41, 2024-11-01..2025-07-17: n=17 +0.16, 2025-07-17..2026-04-01: n=13 -0.43, 2026-04-01..2026-12-14: n=17 -0.44
- C_SMC: 2024-02-18..2024-11-01: n=20 -0.42, 2024-11-01..2025-07-17: n=20 -0.35, 2025-07-17..2026-04-01: n=18 +0.18, 2026-04-01..2026-12-14: n=31 -0.12

**Recommendation (INTRADAY):** NO MODEL RECOMMENDED: none shows a statistically supported out-of-sample edge after costs. Do not trade this style on these results.

## Breakdown by setup / regime (all segments pooled; diagnostic, not evidence)

**A_BBMA/SCALPING by setup**

```
  setup  trades  win_rate  profit_factor  expectancy_r  total_r
REENTRY      93     0.301          1.127         0.089    8.238
    MHV     133     0.241          0.786        -0.165  -21.880
```

**A_BBMA/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
     RANGE     179     0.274          0.942        -0.042   -7.567
  TREND_UP      14     0.143          0.941        -0.051   -0.714
TREND_DOWN      23     0.304          0.857        -0.100   -2.310
  VOLATILE      10     0.200          0.622        -0.305   -3.050
```

**B_HYBRID/SCALPING by setup**

```
           setup  trades  win_rate  profit_factor  expectancy_r  total_r
BBMA-REENTRY+SMC      42     0.238          0.902        -0.073   -3.077
    BBMA-MHV+SMC      35     0.229          0.539        -0.359  -12.570
```

**B_HYBRID/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  VOLATILE       4      0.25          1.306         0.232    0.927
     RANGE      68      0.25          0.773        -0.169  -11.525
TREND_DOWN       3      0.00          0.000        -1.008   -3.024
  TREND_UP       2      0.00          0.000        -1.013   -2.026
```

**C_SMC/SCALPING by setup**

```
      setup  trades  win_rate  profit_factor  expectancy_r  total_r
SWEEP+CHOCH     132     0.364          1.071         0.044    5.799
```

**C_SMC/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
     RANGE     129     0.372          1.111         0.068    8.813
  TREND_UP       1     0.000          0.000        -1.004   -1.004
  VOLATILE       1     0.000          0.000        -1.005   -1.005
TREND_DOWN       1     0.000          0.000        -1.005   -1.005
```

**A_BBMA/INTRADAY by setup**

```
  setup  trades  win_rate  profit_factor  expectancy_r  total_r
REENTRY     119     0.252          0.895        -0.080   -9.514
    MHV     185     0.189          0.787        -0.174  -32.217
```

**A_BBMA/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
TREND_DOWN      38     0.237          1.088         0.068    2.598
  TREND_UP      38     0.211          1.061         0.049    1.846
     RANGE     221     0.213          0.758        -0.192  -42.487
  VOLATILE       7     0.143          0.393        -0.527   -3.689
```

**B_HYBRID/INTRADAY by setup**

```
           setup  trades  win_rate  profit_factor  expectancy_r  total_r
BBMA-REENTRY+SMC      42     0.262          0.956        -0.033   -1.396
    BBMA-MHV+SMC      62     0.129          0.494        -0.440  -27.310
```

**B_HYBRID/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  TREND_UP       6     0.333          1.242         0.165    0.988
     RANGE      86     0.186          0.670        -0.270  -23.179
TREND_DOWN       8     0.125          0.654        -0.308   -2.467
  VOLATILE       4     0.000          0.000        -1.012   -4.047
```

**C_SMC/INTRADAY by setup**

```
      setup  trades  win_rate  profit_factor  expectancy_r  total_r
SWEEP+CHOCH     133     0.248          0.886        -0.085  -11.311
```

**C_SMC/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
     RANGE     128     0.258          0.933        -0.049   -6.282
  TREND_UP       1     0.000          0.000        -1.002   -1.002
TREND_DOWN       4     0.000          0.000        -1.007   -4.026
```

## Recurring weaknesses (hypotheses to re-test, never auto-applied)

- A_BBMA/SCALPING: exit_reason=SL: n=165, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: setup=BBMA-MHV+SMC: n=35, expectancy -0.36R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: direction=BUY: n=43, expectancy -0.31R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: grade=A+: n=77, expectancy -0.20R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: exit_reason=SL: n=58, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/SCALPING: exit_reason=SL: n=80, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: direction=BUY: n=166, expectancy -0.25R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: grade=A: n=126, expectancy -0.21R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: hour=16.0: n=27, expectancy -0.25R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: exit_reason=SL: n=238, expectancy -1.02R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: setup=BBMA-MHV+SMC: n=62, expectancy -0.44R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: regime=RANGE: n=86, expectancy -0.27R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: direction=BUY: n=60, expectancy -0.38R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: grade=A+: n=104, expectancy -0.28R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: exit_reason=SL: n=84, expectancy -1.02R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/INTRADAY: exit_reason=SL: n=98, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)

## Caveats

- Candle-based simulation: intrabar order of SL/TP is unknown; SL is assumed first (conservative).
- BBMA rule variants are assumptions (docs/BBMA_RULES.md); a different variant is a different strategy and must be re-tested.
- News filter is not applied in backtests unless a historical calendar is supplied.
- Past performance on any dataset does not guarantee future results. The owner makes the final strategy decision.