# Handover: Gold BBMA Intelligence Bot

## Branches (updated 2026-12-15)
| Branch | What it is |
|---|---|
| `live-parity-real-data` | the official line: live-parity fixes, MT5, Telegram, auto-start, plus everything ported from `main` (signal revisions, regime walk-forward, research job, historical news and spread) and the short Telegram card |
| `telegram-format` | same code as `live-parity-real-data`; the scanner folder is checked out on it |
| `oa-sop-variant` | PR #10, merged into `live-parity-real-data` on 2026-12-15 (merge commit `0728a80`): A_BBMA_OA profile, the record-only forward recorder and the weekly forward report. The branch is kept only because the recorder and report folders were checked out from it; its code is already in the official line |
| `wip-model-g` | unreviewed work in progress: Model G (BBMA re-entry) and the BBMA strategy discovery research. Not tested as a whole, not running |
| `main` | older line (PRs #1-#9); everything useful was ported. Do not start work from it |

## Hard rules
- Signal-only and paper-only. No order execution of any kind; a test greps the source for it.
- Signal history is append-only. Never edit a signal; append events or revisions.
- No profit claim without valid out-of-sample evidence. Nothing is promoted to production automatically.
- The real Vantage data used so far has been looked at: judge changes on new (forward) data only.

## State of the evidence
No model is recommended (`reports/real_xauusd_6models.md`). Re-optimising did not produce an edge.

## Where to read
`OWNER_BRIEF.md`, `PROGRESS.md`, `DECISIONS.md`, `docs/BBMA_RULES.md`, `docs/SMC_RULES.md`, `docs/NEWS_FILTER.md`,
`docs/OPERATIONS.md`.

## Running it (Windows VPS)
| Task | Folder | Code | Does |
|---|---|---|---|
| `GoldSignalScanner` | `C:\AI SIGNAL\Gold-signal-` | branch `telegram-format` | C_SMC and D_ASIA scalping, paper, Telegram |
| `GoldSignalRecorder` | `C:\AI SIGNAL\Gold-signal-forward` | commit `f1891fb` (last commit of PR #10; same code as the official line) | records A_BBMA and A_BBMA_OA, no Telegram signals |
| `GoldSignalWeeklyReport` | `C:\AI SIGNAL\Gold-signal-report` | commit `f1891fb` (last commit of PR #10; same code as the official line) | Sunday 18:00 Malaysia: A_BBMA vs A_BBMA_OA report to Telegram |

- `scripts/autostart.ps1` registers the scanner task. The scanner task has a 5-minute time trigger: disable the task
  before stopping it, or it restarts under you.
- A running task keeps using the code in its folder until it is restarted. Do not switch branches under it without
  stopping it first.
- The recorder and the weekly report were moved to `f1891fb` on 2026-12-15 after the owner approved PR #10. PR #10 is now merged, so they need no move; later changes still need a stop, switch and restart.
- MT5 is read for market data only. Its server clock is NY+7. A large history export can stall the terminal.
- Old Model G / research files still sit untracked in the scanner folder (their branch `wip-model-g` was deleted on 2026-12-15; the files are not used by anything). Do not `git add -A` there.

## Before changing signal logic
`python -m pytest`. `tests/test_repo_v1_parity.py` compares A_BBMA and B_HYBRID signals and trades with a golden file
recorded from commit 9bf72b8; `tests/test_live_parity.py` guards the live-versus-backtest rules.

## Open items for the owner
1. BBMA variant (`docs/BBMA_RULES.md`): the owner follows the Oma Ally BBMA (said 2026-12-15), so `oa_sop` (model `A_BBMA_OA`) is the intended variant. The recorder keeps recording both `A_BBMA` (repo_v1) and `A_BBMA_OA` for comparison; nothing is promoted to Telegram signals until forward evidence (item 4).
2. Calendar feed: decided 2026-12-15 to keep the unofficial ForexFactory weekly feed and the 30 min before / 30 min after blackout. The MetaTrader5 Python API has no calendar functions; an MQL5 export script was offered and declined for now. The 30 min window is an estimate, not tuned: review it once forward data exists.
3. Done: PR #10 approved and merged. Nothing needs moving.
4. Choose the final strategy from forward evidence: at least 30 closed trades per style first. The weekly report shows
   the count.
5. Decide what to do with `wip-model-g`.
