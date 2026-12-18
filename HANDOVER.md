# Handover: Gold BBMA Intelligence Bot

## Branches (updated 2026-12-15)
| Branch | What it is |
|---|---|
| `live-parity-real-data` | the official line: live-parity fixes, MT5, Telegram, auto-start, plus everything ported from `main` (signal revisions, regime walk-forward, research job, historical news and spread) and the short Telegram card |
| `oa-sop-variant` | PR #10, merged into `live-parity-real-data` on 2026-12-15 (merge commit `0728a80`): A_BBMA_OA profile, the record-only forward recorder and the weekly forward report. The branch is kept only because the recorder and report folders were checked out from it; its code is already in the official line |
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
| `GoldSignalScanner` | `C:\AI SIGNAL\Gold-signal-` | branch `live-parity-real-data` (moved from the old `telegram-format` branch, now deleted, on 2026-12-16 at the owner's request; database backed up first, restarted with the same arguments) | C_SMC and D_ASIA scalping, paper, Telegram |
| `GoldSignalRecorder` | `C:\AI SIGNAL\Gold-signal-forward` | commit `b2022e3` (merge of PR #13, official line) | records A_BBMA, A_BBMA_OA, H_DONCHIAN, I_LDN_NY, J_MOMENTUM and K_PYRAMID, no Telegram signals |
| `GoldSignalWeeklyReport` | `C:\AI SIGNAL\Gold-signal-report` | commit `b2022e3` (merge of PR #13, official line) | Sunday 18:00 Malaysia: weekly forward report for the six recorded models to Telegram |

- `scripts/autostart.ps1` registers the scanner task. The scanner task has a 5-minute time trigger: disable the task
  before stopping it, or it restarts under you.
- A running task keeps using the code in its folder until it is restarted. Do not switch branches under it without
  stopping it first.
- PR #12 (record-only models `H_DONCHIAN` and `I_LDN_NY`, decision D32) was merged on 2026-12-15 by owner approval. The recorder was then stopped, switched to `781761e` and its task re-registered with `--record A_BBMA,A_BBMA_OA,H_DONCHIAN,I_LDN_NY` (database backed up first, no signals lost); the report folder was switched to the same commit. Later changes still need a stop, switch and restart (and `scripts/autostart_recorder.ps1` if the arguments change).
- PR #13 (record-only `J_MOMENTUM` and `K_PYRAMID`, M5, decision D33) was merged on 2026-12-18 by owner approval. The recorder was stopped (database backed up first as `data\forward_oa\gbi.backup-20261218-pre-JK.db`), switched to `b2022e3` and its task re-registered with `--record A_BBMA,A_BBMA_OA,H_DONCHIAN,I_LDN_NY,J_MOMENTUM,K_PYRAMID`; the report folder was switched to the same commit. Judge J and K on forward data only: at least 30 closed trades each, no tuning, no auto-promotion. Later changes still need a stop, switch and restart.
- The scanner folder is clean: the old untracked Model G / research files were deleted on 2026-12-15 (branch `wip-model-g` was deleted too).

## Before changing signal logic
`python -m pytest`. `tests/test_repo_v1_parity.py` compares A_BBMA and B_HYBRID signals and trades with a golden file
recorded from commit 9bf72b8; `tests/test_live_parity.py` guards the live-versus-backtest rules.

## Open items for the owner
1. BBMA variant (`docs/BBMA_RULES.md`): the owner follows the Oma Ally BBMA (said 2026-12-15), so `oa_sop` (model `A_BBMA_OA`) is the intended variant. The recorder keeps recording both `A_BBMA` (repo_v1) and `A_BBMA_OA` for comparison; nothing is promoted to Telegram signals until forward evidence (item 4).
2. Calendar feed: decided 2026-12-15 to keep the unofficial ForexFactory weekly feed and the 30 min before / 30 min after blackout. The MetaTrader5 Python API has no calendar functions; an MQL5 export script was offered and declined for now. The 30 min window is an estimate, not tuned: review it once forward data exists.
3. Done: PR #10 and PR #12 approved and merged; recorder and report folders are on `781761e`. `H_DONCHIAN` and `I_LDN_NY` are untested candidates with weak literature support (`docs/INDICATOR_RESEARCH.md`); judge them on forward data only, at least 30 closed trades per model and style, no tuning on the Dec 15 real data, no auto-promotion.
4. Choose the final strategy from forward evidence: at least 30 closed trades per style first. The weekly report shows
   the count.
5. Done: `wip-model-g` deleted 2026-12-15 (Model G was picked by searching the real data already used, so no evidence; not Oma Ally rules).
