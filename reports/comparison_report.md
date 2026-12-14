# Comparative Research Report: Model A (BBMA) vs Model B (BBMA+SMC) vs Model C (SMC)

> **SYNTHETIC DATA.** This run exercises the pipeline only. Nothing here is evidence about real XAUUSD.

- Data: SYNTHETIC seed=7 bars=40000
- Range: 2024-01-01 -> 2024-05-18
- Train: 2024-01-01..2024-03-10; Validation: ..2024-04-07; **Out-of-sample test**: ..2024-05-18
- Identical data, spread/slippage, risk rules and split for every model. Trades straddling segment borders are purged.
- Statistics in R (1R = initial risk). Verdicts use the OOS segment only, Bonferroni-adjusted across all model x style cells.

## SCALPING

| Model | Segment | Trades | Win% | PF | Expectancy R | Max DD R |
|---|---|---|---|---|---|---|
| A_BBMA | train | 22 | 27% | 1.00 | -0.004 | 9.5 |
| A_BBMA | val | 11 | 18% | 0.49 | -0.426 | 5.9 |
| A_BBMA | test | 13 | 23% | 0.66 | -0.266 | 4.8 |
| B_HYBRID | train | 5 | 20% | 0.88 | -0.097 | 4.1 |
| B_HYBRID | val | 2 | 0% | 0.00 | -1.033 | 2.1 |
| B_HYBRID | test | 3 | 33% | 1.10 | +0.067 | 2.0 |
| C_SMC | train | 20 | 15% | 0.07 | -0.742 | 14.8 |
| C_SMC | val | 3 | 33% | 1.12 | +0.056 | 1.4 |
| C_SMC | test | 2 | 0% | 0.00 | -0.594 | 1.2 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | -0.266 | [-1.021, +0.498] | 1.000 | INSUFFICIENT DATA (n=13 < 30) |
| B_HYBRID | +0.067 | [-1.029, +2.247] | 0.266 | INSUFFICIENT DATA (n=3 < 30) |
| C_SMC | -0.594 | [-1.006, -0.181] | 1.000 | INSUFFICIENT DATA (n=2 < 30) |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | -0.164 | -0.266 | -0.723 | n/a |
| B_HYBRID | +0.782 | +0.067 | -1.046 | n/a |
| C_SMC | -0.161 | -0.594 | -0.627 | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2024-02-16..2024-03-10: n=9 +0.31, 2024-03-10..2024-04-02: n=8 -0.61, 2024-04-02..2024-04-25: n=7 -0.07, 2024-04-25..2024-05-18: n=9 -0.31
- B_HYBRID: 2024-02-16..2024-03-10: n=3 +0.52, 2024-03-10..2024-04-02: n=2 -1.03, 2024-04-02..2024-04-25: n=0 n/a, 2024-04-25..2024-05-18: n=3 +0.07
- C_SMC: 2024-02-16..2024-03-10: n=6 -0.29, 2024-03-10..2024-04-02: n=3 +0.06, 2024-04-02..2024-04-25: n=1 -0.18, 2024-04-25..2024-05-18: n=1 -1.01

**Recommendation (SCALPING):** NO MODEL RECOMMENDED: none shows a statistically supported out-of-sample edge after costs. Do not trade this style on these results.

## INTRADAY

| Model | Segment | Trades | Win% | PF | Expectancy R | Max DD R |
|---|---|---|---|---|---|---|
| A_BBMA | train | 17 | 12% | 0.35 | -0.586 | 10.0 |
| A_BBMA | val | 2 | 50% | 4.50 | +1.804 | 1.0 |
| A_BBMA | test | 12 | 25% | 1.61 | +0.469 | 5.5 |
| B_HYBRID | train | 2 | 0% | 0.00 | -1.024 | 2.0 |
| B_HYBRID | val | 0 | - | - | - | - |
| B_HYBRID | test | 3 | 67% | 4.72 | +1.266 | 1.0 |
| C_SMC | train | 10 | 20% | 0.23 | -0.631 | 8.1 |
| C_SMC | val | 1 | 0% | 0.00 | -1.023 | 1.0 |
| C_SMC | test | 1 | 0% | 0.00 | -0.108 | 0.1 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | +0.469 | [-1.028, +2.526] | 0.286 | INSUFFICIENT DATA (n=12 < 30) |
| B_HYBRID | +1.266 | [-1.022, +2.770] | 0.036 | INSUFFICIENT DATA (n=3 < 30) |
| C_SMC | -0.108 | [n/a, n/a] | 1.000 | INSUFFICIENT DATA (n=1 < 30) |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | +0.854 | +0.469 | +0.786 | n/a |
| B_HYBRID | +0.880 | +1.266 | -1.043 | n/a |
| C_SMC | +0.418 | -0.108 | n/a | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2024-02-16..2024-03-10: n=8 -0.22, 2024-03-10..2024-04-02: n=1 -1.03, 2024-04-02..2024-04-25: n=4 +3.94, 2024-04-25..2024-05-18: n=9 -0.61
- B_HYBRID: 2024-02-16..2024-03-10: n=2 -1.02, 2024-03-10..2024-04-02: n=0 n/a, 2024-04-02..2024-04-25: n=1 +2.05, 2024-04-25..2024-05-18: n=2 +0.87
- C_SMC: 2024-02-16..2024-03-10: n=3 +0.28, 2024-03-10..2024-04-02: n=1 -1.02, 2024-04-02..2024-04-25: n=0 n/a, 2024-04-25..2024-05-18: n=1 -0.11

**Recommendation (INTRADAY):** NO MODEL RECOMMENDED: none shows a statistically supported out-of-sample edge after costs. Do not trade this style on these results.

## Breakdown by setup / regime (all segments pooled; diagnostic, not evidence)

**A_BBMA/SCALPING by setup**

```
  setup  trades  win_rate  profit_factor  expectancy_r  total_r
REENTRY      16     0.312          1.113         0.080    1.280
    MHV      30     0.200          0.614        -0.317   -9.507
```

**A_BBMA/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  TREND_UP       1      1.00            inf         2.454    2.454
TREND_DOWN       4      0.25          0.711        -0.223   -0.891
     RANGE      41      0.22          0.703        -0.239   -9.790
```

**B_HYBRID/SCALPING by setup**

```
           setup  trades  win_rate  profit_factor  expectancy_r  total_r
BBMA-REENTRY+SMC       6     0.333          1.429         0.296    1.775
    BBMA-MHV+SMC       4     0.000          0.000        -1.031   -4.124
```

**B_HYBRID/SCALPING by regime**

```
regime  trades  win_rate  profit_factor  expectancy_r  total_r
 RANGE      10       0.2          0.716        -0.235    -2.35
```

**C_SMC/SCALPING by setup**

```
      setup  trades  win_rate  profit_factor  expectancy_r  total_r
SWEEP+CHOCH      25      0.16          0.146        -0.634  -15.853
```

**C_SMC/SCALPING by regime**

```
regime  trades  win_rate  profit_factor  expectancy_r  total_r
 RANGE      25      0.16          0.146        -0.634  -15.853
```

**A_BBMA/INTRADAY by setup**

```
  setup  trades  win_rate  profit_factor  expectancy_r  total_r
    MHV      20       0.3          1.742         0.530   10.608
REENTRY      11       0.0          0.000        -1.031  -11.340
```

**A_BBMA/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  TREND_UP       3     0.333          4.829         2.667    8.000
TREND_DOWN       4     0.500          2.597         0.825    3.300
     RANGE      24     0.125          0.440        -0.501  -12.032
```

**B_HYBRID/INTRADAY by setup**

```
           setup  trades  win_rate  profit_factor  expectancy_r  total_r
    BBMA-MHV+SMC       3     0.667          4.646         1.261    3.782
BBMA-REENTRY+SMC       2     0.000          0.000        -1.016   -2.031
```

**B_HYBRID/INTRADAY by regime**

```
  regime  trades  win_rate  profit_factor  expectancy_r  total_r
   RANGE       4       0.5          2.373         0.697    2.788
TREND_UP       1       0.0          0.000        -1.037   -1.037
```

**C_SMC/INTRADAY by setup**

```
      setup  trades  win_rate  profit_factor  expectancy_r  total_r
SWEEP+CHOCH      12     0.167          0.198         -0.62    -7.44
```

**C_SMC/INTRADAY by regime**

```
  regime  trades  win_rate  profit_factor  expectancy_r  total_r
   RANGE      11     0.182          0.222        -0.583   -6.416
TREND_UP       1     0.000          0.000        -1.023   -1.023
```

## Recurring weaknesses (hypotheses to re-test, never auto-applied)

- A_BBMA/SCALPING: setup=MHV: n=30, expectancy -0.32R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/SCALPING: regime=RANGE: n=41, expectancy -0.24R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/SCALPING: direction=SELL: n=32, expectancy -0.23R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/SCALPING: grade=A+: n=24, expectancy -0.41R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/SCALPING: exit_reason=SL: n=35, expectancy -1.03R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: No recurring weakness above the evidence threshold.
- C_SMC/SCALPING: setup=SWEEP+CHOCH: n=25, expectancy -0.63R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/SCALPING: regime=RANGE: n=25, expectancy -0.63R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/SCALPING: grade=A: n=23, expectancy -0.62R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: regime=RANGE: n=24, expectancy -0.50R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: direction=SELL: n=21, expectancy -0.32R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: grade=A+: n=20, expectancy -0.22R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: exit_reason=SL: n=25, expectancy -1.03R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: No recurring weakness above the evidence threshold.
- C_SMC/INTRADAY: No recurring weakness above the evidence threshold.

## Caveats

- Candle-based simulation: intrabar order of SL/TP is unknown; SL is assumed first (conservative).
- BBMA rule variants are assumptions (docs/BBMA_RULES.md); a different variant is a different strategy and must be re-tested.
- News filter is not applied in backtests unless a historical calendar is supplied.
- Past performance on any dataset does not guarantee future results. The owner makes the final strategy decision.