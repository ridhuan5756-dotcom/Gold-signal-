# Handover: Gold BBMA Intelligence Bot

## Branches (at the time of writing)
| Branch | What it is |
|---|---|
| `live-parity-real-data` | what the running scanner uses: live-parity fixes, MT5, Telegram, auto-start |
| `reconcile-main` | the above plus the features that only existed on `main` (this document) |
| `oa-sop-variant` | draft PR: A_BBMA_OA profile and the record-only forward recorder |
| `main` | older line (PRs #1-#9); do not start work from it |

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
- `scripts/autostart.ps1` registers the scanner task (`GoldSignalScanner`, C_SMC and D_ASIA scalping, Telegram).
- The forward recorder (`GoldSignalRecorder`) lives on `oa-sop-variant`, in its own folder, record only.
- A running task keeps using the code in its folder until it is restarted. Do not switch branches under it.
- MT5 is read for market data only. Its server clock is NY+7. A large history export can stall the terminal.

## Before changing signal logic
`python -m pytest`. `tests/test_repo_v1_parity.py` compares A_BBMA and B_HYBRID signals and trades with a golden file
recorded from commit 9bf72b8; `tests/test_live_parity.py` guards the live-versus-backtest rules.

## Open items for the owner
1. Confirm the BBMA variant (`docs/BBMA_RULES.md`).
2. Accept the unofficial calendar feed and the blackout window.
3. Choose the final strategy, from forward evidence.
