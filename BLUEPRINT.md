# BLUEPRINT - Gold BBMA Intelligence (SIGNAL-ONLY)

## 1. Requirements analysis
Goal: XAUUSD signal + research platform comparing three independent strategies (A pure BBMA, B BBMA+SMC, C pure SMC),
for scalping and intraday, with statistically honest evaluation. Humans execute every trade.

### Technical risks / missing specifications
| # | Risk | Mitigation |
|---|---|---|
| 1 | BBMA/SMC have no canonical rules | explicit rule docs, every parameter configurable, ambiguities listed (docs/BBMA_RULES.md) |
| 2 | Look-ahead / repainting | causal indicators, pivot confirmation lag, decisions at bar close, fills at next open; tests compare truncated vs full data |
| 3 | Overfitting / multiple comparisons | chronological train/val/**untouched test**, purging, Bonferroni across model x style, min-trade gate, bootstrap CI |
| 4 | Small samples (strict RR>=2 + HTF filter => few trades) | verdict `INSUFFICIENT DATA` below 30 OOS trades; need years of M5 data |
| 5 | No real data in dev sandbox | synthetic generator (clearly labelled, **not evidence**); MT5/CSV adapters ready |
| 6 | Candle backtests cannot know intrabar order | SL-first assumption; cost sensitivity x0-x3 |
| 7 | Tick volume unreliable -> MHV volume meaning | volume unused |
| 8 | News data source unspecified | pluggable CSV calendar; filter reports INACTIVE when absent |
| 9 | MT5 only on Windows | CSV adapter for any OS; MT5 adapter lazily imported |
| 10 | Accidental execution capability | no trading API referenced; test greps the source tree; no credentials handled |
| 11 | AI hallucination influencing trades | AI returns text only, runs after the rules gate; provider failure falls back to rule-based text |

## 2. Architecture
```
MT5 (read-only) / CSV ──> data.sources ──> indicators ──> bbma_engine (setup events)
                                              └────────> market_structure (SMC events)
                       prepared frames (causal) ──> MarketContext(as-of now, closed bars only)
                                  ├─ Model A  (BBMA only)
                                  ├─ Model B  (A + SMC veto/score)
                                  └─ Model C  (SMC only)
                  Signal ──> risk_management ──> news_filter ──> database (immutable) ──> ai_analyst(text) ──> telegram
 same strategies + lifecycle ──> backtesting ──> research_engine (split, bootstrap, walk-forward, compare, gate, report)
```
Package: `gbi/` (folders as in the brief; `data/`, `logs/`, `reports/` at the repo root hold runtime artefacts).
Deviation: code lives under the `gbi` package to avoid top-level name collisions (`telegram`, `data`, `config`).

## 3. Database (SQLite, `gbi/database/db.py`)
`candles`, `indicator_values`, `bbma_setups`, `signals` (immutable, trigger-protected), `signal_revisions` (append-only stop/target changes), `signal_events` (append-only:
CREATED/UPDATED/CANCELLED/TP1/TP2/SL/EXPIRED/TIME), `signal_outcomes` (write-once), `strategy_params` (versioned),
`backtest_runs`, `backtest_trades`, `ai_analysis_logs`, `news_events`, `schema_meta`. Signal status is *derived* from events, so
nothing is ever silently modified. PostgreSQL (V2) = same schema via a driver swap.

## 4. Dependencies & external services
Python >= 3.11, numpy, pandas, pytest. Optional: MetaTrader5 (Windows, read-only), Telegram Bot API (stdlib `urllib`),
an LLM provider (Anthropic optional). Economic calendar: **none bundled** - supply CSV (`time_utc,title,currency,impact`).

## 5. Testing & validation strategy
Unit (indicators, rules, levels, risk, news, DB immutability, formatting) - Property/causality (truncated==full data for
indicators, setups, structure, and all three models) - Integrity (B never signals without A, determinism, no overlapping trades,
costs) - E2E scanner replay - Safety grep (no order API). Strategy validity = out-of-sample statistics, not unit tests.

## 6. Comparison protocol (research_engine)
Identical data, costs (spread 0.30 + slippage 0.05 USD default), risk gate and split for A/B/C and for each style. Segments:
train 50% / validation 20% / test 30% (purged). Verdict per cell from TEST only: needs n>=30, mean R>0, PF>1, bootstrap 95% CI
lower bound >0 and p < 0.05/6. Recommendation = highest CI lower bound among cells that pass, else *no model recommended*.
`optimise()` scores on train, reports validation, never reads test. `promotion_gate()` reports; **never changes config**.
