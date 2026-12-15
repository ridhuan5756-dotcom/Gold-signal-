# Indicator research: candidates beyond BBMA (literature only)

Status: research notes, 2026-12-15. **Nothing here was backtested, tuned or run.** No Dec-15 real data was used. This file
does not change any model, setting or task.

## What the search found (honest summary)
No indicator has strong, independent, out-of-sample evidence on XAUUSD. What exists:

| Source | What it says | Weight |
|---|---|---|
| [Quantpedia: market timing in gold](https://quantpedia.com/an-extensive-test-of-market-timing-strategies-in-the-gold-market/) (4,000+ rules, 1990-2015) | only selected technical rules (time-series momentum) survive data-snooping control | academic summary, daily data |
| [Sullivan, Timmermann, White](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf) and later work | simple rules look good in-sample; the edge shrinks after data-snooping correction, costs and out-of-sample tests | academic |
| [Forecast-to-Fill (arXiv, 2025)](https://arxiv.org/html/2511.08571v1) | very strong gold-futures numbers (Sharpe 2.88) | preprint, not replicated: treat with caution |
| [MQL5: 1,321 gold strategies](https://www.mql5.com/en/blogs/post/782288) | Donchian breakout M15 was best in-sample but weaker out-of-sample; RSI bounce fell sharply | single author, not peer reviewed |
| [MQL5: London vs New York, 1,457 days](https://www.mql5.com/en/blogs/post/784160) | New York tends to extend London after a quiet London morning | single author, descriptive |
| [Forextester: gold ORB](https://forextester.com/blog/gold-opening-range-breakout-backtest/) | one gold opening range, 208 trades, profitable | vendor backtest |

## Candidates (ranked by evidence, then fit with this bot)
| # | Idea | Evidence | Fit | Verdict |
|---|---|---|---|---|
| 1 | Time-series momentum as a **bias filter** (sign of the trailing daily/weekly return) | best academic support, but on daily data | cheap: can sit beside the existing H1/H4 bias | worth recording as a filter label, not as an entry |
| 2 | Donchian channel breakout (M15) | practitioner only; in-sample to out-of-sample drop | simple, new rule family (breakout) | candidate for record-only forward test |
| 3 | London-to-New-York session range continuation / ORB | descriptive and vendor only | `D_ASIA` already breaks out of the Asia range: same family | candidate; extend the existing session code |
| 4 | Keltner/Bollinger squeeze | definitions only, no results found | BBMA already uses Bollinger bands | low priority |
| 5 | RSI divergence / RSI bounce | out-of-sample result weak | needs divergence rules: many free choices | skip |
| 6 | Supertrend, Ichimoku, Heikin-Ashi | only scripts with self-reported backtests | no evidence | skip |

## How to test anything here (no tuning on used data)
1. **Write the rule down first** (entry, stop, target, session, timeframe) with fixed numbers taken from the source, before any run. Record it in `DECISIONS.md`.
2. **Record-only forward test**, like `A_BBMA_OA`: stored and tracked, no Telegram signal, no promotion by itself.
3. Same bar as every model: at least **30 closed trades per model x style**, costs included (spread + slippage), R-multiples, weekly report.
4. **Do not search many variants.** Every extra variant raises the chance of a lucky result (the 2,688-variant Model G search is the example). Keep to at most two candidates at once and count how many rules were tried.
5. Signal-only and paper-only. No order execution of any kind.

## Suggested next step (needs the owner's yes)
Add two record-only models with fixed, source-based rules: a Donchian(20) M15 breakout (ATR stop) and a London-to-New-York range
continuation. Both use existing code paths (levels, news filter, tracker) and need the recorder to restart on the new code.