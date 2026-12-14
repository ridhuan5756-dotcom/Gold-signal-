# Handover: Gold BBMA Intelligence Bot

## State
- **Repo:** `ridhuan5756-dotcom/Gold-signal-`. All 8 PRs (#1–#8) are merged into `main` (head `a54be51` at time of writing).
- **Tests:** 88 pass on `main`. No CI is configured.
- **Project:** a signal-only XAUUSD research and signal bot in Python (package `gbi/`). It has no order execution and no MT5 `order_send`, and no broker trading permissions or passwords are handled. A test greps the code to enforce this.
- **Evidence so far:** only synthetic data has been tested. No model shows an edge, and the reports say "INSUFFICIENT DATA". That is the honest result, not a bug.
- **Live services:** the MT5 reader (Windows only), the Telegram HTTP sender and the optional Anthropic analyst are untested against live services.

## Where to read first
- `OWNER_BRIEF.md`: plain-language overview
- `PROGRESS.md`: Sessions 1–8
- `DECISIONS.md`: D1–D33
- `BLUEPRINT.md` and `ROADMAP.md`
- `docs/BBMA_RULES.md`, `docs/SMC_RULES.md`, `docs/NEWS_FILTER.md`, `docs/OPERATIONS.md`

## What's built
- **Models.** Model A is pure BBMA. Model B is BBMA with SMC as a confirmation layer only (SMC never overrides invalid BBMA). Model C is pure SMC. Each runs in scalping and intraday styles across multiple timeframes.
- **Look-ahead protection.** Indicators are causal and decisions are made at bar close. Entry fills at the next bar's open, and SMC pivots are used only after they are confirmed.
- **Levels and risk.**
  - Stop loss is the 5-bar extreme ± 0.25 ATR, bounded between 0.5 and 4 ATR.
  - TP2 is the opposite Bollinger band; Model C targets the higher-timeframe swing, floored at 2R and capped at 4R.
  - A signal is rejected if RR is below 2.0.
  - The risk manager's consecutive-loss breaker resets each UTC day.
- **Signal history.**
  - Signals are append-only in SQLite, and database triggers block UPDATE and DELETE.
  - Events, revisions and outcomes are separate tables, and status is derived from events. Signals are never changed silently.
- **News filter.**
  - Unless the calendar is loaded, fresh and covers the time, it reports INACTIVE (NOT checked).
  - The live provider is the FairEconomy weekly JSON feed (free, no key, unofficial, current week only), refreshed every 120 minutes with a cache fallback.
  - It blocks USD events at high impact or above within ±30 minutes, plus medium events matching keywords. Weekly Unemployment Claims deliberately do not block.
- **Backtesting.**
  - Costs: spread, slippage, and per-bar historical spread if the CSV has a `spread` column in MT5 points.
  - Fill rules: SL wins if SL and TP hit in the same bar, and there is one open trade per model and style.
  - Split: chronological 50/20/30 train/validation/test, with purging at segment borders.
  - Statistics: bootstrap CI, Bonferroni correction across the 6 model x style cells, and cost sensitivity from 0x to 3x.
  - Verdicts: INSUFFICIENT DATA (under 30 OOS trades), EDGE SUPPORTED, POSITIVE BUT NOT SIGNIFICANT and NO EDGE.
- **Walk-forward re-optimisation.**
  - Parameters are chosen on TRAIN data only and scored as mean R minus one standard error.
  - Results are evaluated on unseen spans and compared with fixed defaults.
  - A regime-conditional variant must beat both the defaults and global optimisation.
  - Nothing is ever auto-promoted to production.
- **Operations.** Telegram is dry-run by default and a delivery failure cannot break the scan. The AI analyst only explains and cannot override rules; a rule-based analyst is the default.

## CLI commands (`main.py`)
| Command | Purpose |
|---|---|
| `compare` / `backtest` | Model comparison (`--csv --csv-tf --bars --seed --out --news-csv`) |
| `walkforward` | Walk-forward re-optimisation (`--model --style --grid --train-days --test-days --by-regime --news-csv --out`) |
| `research` | Full research report (`--out-dir`) |
| `drift` | Live vs backtest drift check (`--min-live`) |
| `scan` | Live signal loop (`--loop --interval --csv`) |
| `signals` | List signals |
| `update <id>` | Manual update (`--reason [--sl --tp1 --tp2 --allow-widen --no-notify]`) |
| `cancel <id>` | Cancel a signal (`--reason [--no-notify]`) |
| `dashboard`, `summary`, `init-db` | Dashboard, summary (`--period --send`) and DB setup |

Signal ids can be given as any unique prefix of 4+ hex characters.

## Open items that need the owner
1. **Real data.** Provide an XAUUSD M5 CSV with columns `time,open,high,low,close,volume[,spread]`. Times in UTC, ideally 2+ years, spread (if included) in MT5 points. Then run `compare`, `walkforward` and `research`. No strategy conclusion is possible until then.
2. **BBMA variant.** Confirm or correct the four ambiguities in `docs/BBMA_RULES.md`: MA types, the meaning of Reentry, the meaning of MHV/CSAK, and Zero Loss handling. The BBMA rules are documented assumptions, all configurable. "MHV" was read as "Market Hilang Volume", although the spec said "Momentum High Volume".
3. **News feed.** Accept or reject the unofficial FairEconomy feed and the ±30-minute blackout.
4. **Broker point size.** 0.01 or 0.001 (`costs.spread_point`).
5. **Telegram.** Put the bot token and chat id in `.env` (see `.env.example`).
6. **Live MT5 test.** Run `python main.py scan` on the Windows machine.
7. **Strategy choice.** This is the owner's to make, based on real evidence.

## Roadmap (not started)
PostgreSQL, a web dashboard, TP-management variants (breakeven after TP1 or Zero Loss), and teacher-specific BBMA variants.

## Known minor issues
- `OWNER_BRIEF.md` has a slightly redundant sentence about `cancel`.
- Default timeframes and style parameters are initial defaults, not tuned.

## Working notes
- **Git:** start from `main`. Use `gh api` REST only, since `gh pr` and GraphQL are refused.
- **PRs:** open them as drafts. Stacked PRs were merged by retargeting to `main`, running a trial merge plus the tests, then marking ready and merging.
- **Environment:** Python 3.13, pandas 3 and numpy 2.5. Closed-bar timestamps use `.as_unit("ns").asi8` because pandas 3 changed datetime resolution.

## Hard rules (do not break)
- Never add order execution of any kind.
- Never claim profitability without statistically valid out-of-sample evidence.
- Never auto-change production parameters without validation.
- Never modify a signal silently; keep the complete signal history.
- Stop and explain if a change could compromise data security, add trading capability or fundamentally change the strategy.

## Suggested first message for a new session
> Read OWNER_BRIEF.md, PROGRESS.md and DECISIONS.md in Gold-signal- on `main`. Here is my XAUUSD M5 CSV: <path>. Run compare, walkforward and research, and report honestly.
