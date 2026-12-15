# Comparative Research Report: A_BBMA vs B_HYBRID vs C_SMC vs D_ASIA vs E_PULLBACK vs F_SWEEP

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
| C_SMC | train | 133 | 42% | 1.18 | +0.095 | 11.5 |
| C_SMC | val | 58 | 33% | 0.82 | -0.115 | 13.1 |
| C_SMC | test | 88 | 39% | 1.04 | +0.025 | 12.9 |
| D_ASIA | train | 95 | 37% | 0.84 | -0.092 | 18.4 |
| D_ASIA | val | 33 | 36% | 0.76 | -0.146 | 8.4 |
| D_ASIA | test | 48 | 48% | 1.30 | +0.145 | 5.7 |
| E_PULLBACK | train | 633 | 37% | 0.93 | -0.040 | 45.7 |
| E_PULLBACK | val | 256 | 36% | 0.98 | -0.015 | 15.9 |
| E_PULLBACK | test | 381 | 37% | 1.10 | +0.063 | 27.9 |
| F_SWEEP | train | 58 | 29% | 0.81 | -0.138 | 13.9 |
| F_SWEEP | val | 18 | 22% | 0.32 | -0.510 | 9.2 |
| F_SWEEP | test | 34 | 21% | 0.39 | -0.489 | 16.9 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | +0.125 | [-0.324, +0.621] | 0.293 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| B_HYBRID | -0.423 | [-1.013, +0.520] | 1.000 | INSUFFICIENT DATA (n=15 < 30) |
| C_SMC | +0.025 | [-0.260, +0.313] | 0.429 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| D_ASIA | +0.145 | [-0.199, +0.489] | 0.203 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| E_PULLBACK | +0.063 | [-0.076, +0.202] | 0.180 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| F_SWEEP | -0.489 | [-0.826, -0.098] | 1.000 | NO EDGE (OOS expectancy <= 0) |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | +0.264 | +0.125 | +0.046 | n/a |
| B_HYBRID | -0.139 | -0.423 | -0.412 | n/a |
| C_SMC | +0.077 | +0.025 | -0.014 | n/a |
| D_ASIA | +0.222 | +0.145 | +0.117 | n/a |
| E_PULLBACK | +0.135 | +0.063 | +0.035 | n/a |
| F_SWEEP | -0.477 | -0.489 | -0.500 | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2026-01-05..2026-04-01: n=46 -0.37, 2026-04-01..2026-06-26: n=39 -0.15, 2026-06-26..2026-09-19: n=45 -0.37, 2026-09-19..2026-12-14: n=33 +0.39
- B_HYBRID: 2026-01-05..2026-04-01: n=18 -0.56, 2026-04-01..2026-06-26: n=15 -0.24, 2026-06-26..2026-09-19: n=10 -0.48, 2026-09-19..2026-12-14: n=8 -0.58
- C_SMC: 2026-01-05..2026-04-01: n=41 -0.18, 2026-04-01..2026-06-26: n=50 -0.16, 2026-06-26..2026-09-19: n=39 -0.07, 2026-09-19..2026-12-14: n=57 +0.11
- D_ASIA: 2026-01-05..2026-04-01: n=29 -0.13, 2026-04-01..2026-06-26: n=29 -0.06, 2026-06-26..2026-09-19: n=27 -0.03, 2026-09-19..2026-12-14: n=25 +0.18
- E_PULLBACK: 2026-01-05..2026-04-01: n=223 -0.15, 2026-04-01..2026-06-26: n=219 +0.03, 2026-06-26..2026-09-19: n=213 -0.00, 2026-09-19..2026-12-14: n=205 +0.07
- F_SWEEP: 2026-01-05..2026-04-01: n=20 -0.00, 2026-04-01..2026-06-26: n=17 -0.48, 2026-06-26..2026-09-19: n=23 -0.47, 2026-09-19..2026-12-14: n=12 -0.57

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
| C_SMC | train | 145 | 32% | 0.92 | -0.053 | 21.7 |
| C_SMC | val | 56 | 29% | 0.86 | -0.097 | 16.6 |
| C_SMC | test | 87 | 34% | 1.21 | +0.138 | 6.0 |
| D_ASIA | train | 326 | 29% | 0.78 | -0.152 | 56.0 |
| D_ASIA | val | 108 | 37% | 1.15 | +0.092 | 8.4 |
| D_ASIA | test | 162 | 36% | 1.10 | +0.063 | 20.6 |
| E_PULLBACK | train | 744 | 33% | 0.91 | -0.060 | 67.1 |
| E_PULLBACK | val | 284 | 37% | 1.14 | +0.088 | 16.9 |
| E_PULLBACK | test | 476 | 34% | 1.00 | +0.001 | 35.6 |
| F_SWEEP | train | 186 | 24% | 0.60 | -0.304 | 60.7 |
| F_SWEEP | val | 69 | 48% | 1.78 | +0.410 | 4.1 |
| F_SWEEP | test | 100 | 36% | 1.10 | +0.066 | 10.1 |

| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |
|---|---|---|---|---|
| A_BBMA | -0.155 | [-0.540, +0.302] | 1.000 | NO EDGE (OOS expectancy <= 0) |
| B_HYBRID | -0.372 | [-0.863, +0.281] | 1.000 | INSUFFICIENT DATA (n=27 < 30) |
| C_SMC | +0.138 | [-0.191, +0.490] | 0.219 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| D_ASIA | +0.063 | [-0.151, +0.280] | 0.278 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| E_PULLBACK | +0.001 | [-0.126, +0.131] | 0.484 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |
| F_SWEEP | +0.066 | [-0.212, +0.341] | 0.312 | POSITIVE BUT NOT STATISTICALLY SIGNIFICANT |

**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**

| Model | x0 | x1 | x2 | x3 |
|---|---|---|---|---|
| A_BBMA | -0.157 | -0.155 | -0.097 | n/a |
| B_HYBRID | -0.335 | -0.372 | -0.313 | n/a |
| C_SMC | +0.157 | +0.138 | +0.109 | n/a |
| D_ASIA | +0.081 | +0.063 | +0.061 | n/a |
| E_PULLBACK | +0.029 | +0.001 | -0.013 | n/a |
| F_SWEEP | +0.070 | +0.066 | -0.027 | n/a |

**Walk-forward windows (fixed rules, expectancy R per consecutive window):**

- A_BBMA: 2024-02-18..2024-11-01: n=63 -0.36, 2024-11-01..2025-07-17: n=54 -0.17, 2025-07-17..2026-04-01: n=53 -0.12, 2026-04-01..2026-12-14: n=45 -0.22
- B_HYBRID: 2024-02-18..2024-11-01: n=23 -0.41, 2024-11-01..2025-07-17: n=17 +0.16, 2025-07-17..2026-04-01: n=13 -0.43, 2026-04-01..2026-12-14: n=17 -0.44
- C_SMC: 2024-02-18..2024-11-01: n=42 -0.09, 2024-11-01..2025-07-17: n=50 -0.08, 2025-07-17..2026-04-01: n=38 +0.26, 2026-04-01..2026-12-14: n=55 +0.01
- D_ASIA: 2024-02-18..2024-11-01: n=99 -0.01, 2024-11-01..2025-07-17: n=88 +0.15, 2025-07-17..2026-04-01: n=96 -0.11, 2026-04-01..2026-12-14: n=85 +0.22
- E_PULLBACK: 2024-02-18..2024-11-01: n=262 -0.01, 2024-11-01..2025-07-17: n=239 -0.01, 2025-07-17..2026-04-01: n=254 +0.12, 2026-04-01..2026-12-14: n=267 -0.01
- F_SWEEP: 2024-02-18..2024-11-01: n=57 -0.32, 2024-11-01..2025-07-17: n=58 +0.36, 2025-07-17..2026-04-01: n=52 +0.23, 2026-04-01..2026-12-14: n=59 +0.03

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
SWEEP+CHOCH     279     0.391          1.051         0.029    8.228
```

**C_SMC/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
TREND_DOWN       5     0.400          1.329         0.198    0.991
     RANGE     272     0.393          1.059         0.034    9.245
  TREND_UP       1     0.000          0.000        -1.004   -1.004
  VOLATILE       1     0.000          0.000        -1.005   -1.005
```

**D_ASIA/SCALPING by setup**

```
        setup  trades  win_rate  profit_factor  expectancy_r  total_r
ASIA-BREAKOUT     176     0.398          0.933        -0.037   -6.567
```

**D_ASIA/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  VOLATILE       9     0.444          1.813         0.211    1.895
TREND_DOWN      32     0.438          1.142         0.073    2.330
     RANGE      83     0.373          0.888        -0.067   -5.580
  TREND_UP      52     0.404          0.819        -0.100   -5.213
```

**E_PULLBACK/SCALPING by setup**

```
       setup  trades  win_rate  profit_factor  expectancy_r  total_r
EMA-PULLBACK    1270     0.369          0.993        -0.004   -5.565
```

**E_PULLBACK/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
TREND_DOWN      18     0.444          1.496         0.278    4.997
  TREND_UP      23     0.435          1.207         0.112    2.584
  VOLATILE      40     0.450          1.139         0.060    2.409
     RANGE    1189     0.363          0.979        -0.013  -15.555
```

**F_SWEEP/SCALPING by setup**

```
        setup  trades  win_rate  profit_factor  expectancy_r  total_r
PDH-PDL-SWEEP     110     0.255          0.587        -0.307  -33.796
```

**F_SWEEP/SCALPING by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
TREND_DOWN      17     0.471          1.631         0.323    5.498
  VOLATILE       7     0.286          0.599        -0.288   -2.013
     RANGE      70     0.229          0.510        -0.377  -26.402
  TREND_UP      16     0.125          0.233        -0.680  -10.878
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
SWEEP+CHOCH     288     0.319          0.994        -0.004   -1.084
```

**C_SMC/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  TREND_UP       2     0.500          1.998         0.500    1.001
     RANGE     278     0.327          1.029         0.019    5.238
TREND_DOWN       6     0.000          0.000        -0.886   -5.315
  VOLATILE       2     0.000          0.000        -1.004   -2.009
```

**D_ASIA/INTRADAY by setup**

```
        setup  trades  win_rate  profit_factor  expectancy_r  total_r
ASIA-BREAKOUT     596     0.324          0.924        -0.049  -29.293
```

**D_ASIA/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
  TREND_UP     144     0.368          1.126         0.077   11.060
     RANGE     348     0.319          0.908        -0.060  -20.937
TREND_DOWN      99     0.283          0.750        -0.170  -16.858
  VOLATILE       5     0.200          0.117        -0.512   -2.558
```

**E_PULLBACK/INTRADAY by setup**

```
       setup  trades  win_rate  profit_factor  expectancy_r  total_r
EMA-PULLBACK    1504      0.34           0.98        -0.013  -19.607
```

**E_PULLBACK/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
TREND_DOWN      31     0.387          1.208         0.124    3.830
     RANGE    1383     0.343          0.996        -0.002   -3.412
  VOLATILE      38     0.368          0.926        -0.042   -1.588
  TREND_UP      52     0.212          0.545        -0.355  -18.436
```

**F_SWEEP/INTRADAY by setup**

```
        setup  trades  win_rate  profit_factor  expectancy_r  total_r
PDH-PDL-SWEEP     355     0.321           0.91        -0.061  -21.515
```

**F_SWEEP/INTRADAY by regime**

```
    regime  trades  win_rate  profit_factor  expectancy_r  total_r
     RANGE     255     0.329          0.946        -0.036   -9.233
  TREND_UP      36     0.333          0.916        -0.057   -2.045
TREND_DOWN      49     0.286          0.806        -0.138   -6.767
  VOLATILE      15     0.267          0.672        -0.231   -3.470
```

## Recurring weaknesses (hypotheses to re-test, never auto-applied)

- A_BBMA/SCALPING: exit_reason=SL: n=165, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: setup=BBMA-MHV+SMC: n=35, expectancy -0.36R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: direction=BUY: n=43, expectancy -0.31R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: grade=A+: n=77, expectancy -0.20R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/SCALPING: exit_reason=SL: n=58, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/SCALPING: grade=A+: n=28, expectancy -0.34R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/SCALPING: exit_reason=SL: n=155, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/SCALPING: hour=7.0: n=43, expectancy -0.20R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/SCALPING: exit_reason=SL: n=93, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/SCALPING: hour=20.0: n=27, expectancy -0.24R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/SCALPING: exit_reason=SL: n=739, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: setup=PDH-PDL-SWEEP: n=110, expectancy -0.31R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: regime=RANGE: n=70, expectancy -0.38R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: direction=SELL: n=45, expectancy -0.20R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: direction=BUY: n=65, expectancy -0.38R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: grade=B: n=110, expectancy -0.31R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/SCALPING: exit_reason=SL: n=80, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: direction=BUY: n=166, expectancy -0.25R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: grade=A: n=126, expectancy -0.21R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: hour=16.0: n=27, expectancy -0.25R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- A_BBMA/INTRADAY: exit_reason=SL: n=238, expectancy -1.02R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: setup=BBMA-MHV+SMC: n=62, expectancy -0.44R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: regime=RANGE: n=86, expectancy -0.27R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: direction=BUY: n=60, expectancy -0.38R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: grade=A+: n=104, expectancy -0.28R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- B_HYBRID/INTRADAY: exit_reason=SL: n=84, expectancy -1.02R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- C_SMC/INTRADAY: exit_reason=SL: n=188, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/INTRADAY: hour=9.0: n=82, expectancy -0.22R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/INTRADAY: hour=11.0: n=55, expectancy -0.25R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/INTRADAY: hour=16.0: n=20, expectancy -0.27R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/INTRADAY: hour=15.0: n=28, expectancy -0.43R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- D_ASIA/INTRADAY: exit_reason=SL: n=377, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/INTRADAY: regime=TREND_UP: n=52, expectancy -0.35R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/INTRADAY: hour=10.0: n=112, expectancy -0.20R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/INTRADAY: hour=9.0: n=123, expectancy -0.30R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/INTRADAY: hour=7.0: n=89, expectancy -0.35R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- E_PULLBACK/INTRADAY: exit_reason=SL: n=964, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/INTRADAY: hour=11.0: n=20, expectancy -0.26R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/INTRADAY: hour=7.0: n=25, expectancy -0.32R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/INTRADAY: hour=12.0: n=43, expectancy -0.33R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/INTRADAY: hour=15.0: n=29, expectancy -0.35R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)
- F_SWEEP/INTRADAY: exit_reason=SL: n=236, expectancy -1.01R - candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)

## Caveats

- Candle-based simulation: intrabar order of SL/TP is unknown; SL is assumed first (conservative).
- BBMA rule variants are assumptions (docs/BBMA_RULES.md); a different variant is a different strategy and must be re-tested.
- News filter is not applied in backtests unless a historical calendar is supplied.
- Spread per bar is the recorded one where it exceeds the configured floor; real fills can still be worse.
- Past performance on any dataset does not guarantee future results. The owner makes the final strategy decision.