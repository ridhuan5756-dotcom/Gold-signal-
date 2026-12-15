# Handover: Gold BBMA Intelligence Bot

## Branches (updated 2026-12-15)
| Branch | What it is |
|---|---|
| `live-parity-real-data` | the official line: live-parity fixes, MT5, Telegram, auto-start, plus everything ported from `main` (signal revisions, regime walk-forward, research job, historical news and spread) and the short Telegram card |
| `telegram-format` | same code as `live-parity-real-data`; the scanner folder is checked out on it |
| `oa-sop-variant` | draft PR #10: A_BBMA_OA profile, the record-only forward recorder and the weekly forward report. Not merged; needs a rebase onto the line above |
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
| `GoldSignalRecorder` | `C:\AI SIGNAL\Gold-signal-forward` | commit `bc26168` (oa-sop-variant, older) | records A_BBMA and A_BBMA_OA, no Telegram signals |
| `GoldSignalWeeklyReport` | `C:\AI SIGNAL\Gold-signal-report` | commit `fde6f2b` (oa-sop-variant, older) | Sunday 18:00 Malaysia: A_BBMA vs A_BBMA_OA report to Telegram |

- `scripts/autostart.ps1` registers the scanner task. The scanner task has a 5-minute time trigger: disable the task
  before stopping it, or it restarts under you.
- A running task keeps using the code in its folder until it is restarted. Do not switch branches under it without
  stopping it first.
- The recorder and the weekly report move to the new line only after PR #10 is rebased and approved.
- MT5 is read for market data only. Its server clock is NY+7. A large history export can stall the terminal.
- Unfinished Model G files still sit untracked in the scanner folder (saved on `wip-model-g`); do not `git add -A` there.

## Before changing signal logic
`python -m pytest`. `tests/test_repo_v1_parity.py` compares A_BBMA and B_HYBRID signals and trades with a golden file
recorded from commit 9bf72b8; `tests/test_live_parity.py` guards the live-versus-backtest rules.

## Open items for the owner
1. Confirm the BBMA variant (`docs/BBMA_RULES.md`): repo_v1 or oa_sop.
2. Accept the unofficial calendar feed and the blackout window.
3. Approve PR #10 (then move the recorder and the weekly report onto the new line).
4. Choose the final strategy from forward evidence: at least 30 closed trades per style first. The weekly report shows
   the count.
5. Decide what to do with `wip-model-g`.
