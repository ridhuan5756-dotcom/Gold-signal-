"""Manual signal administration (human-initiated). Never edits a signal: it only appends events."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from gbi.database.db import TERMINAL, Database
from gbi.telegram.notifier import TelegramNotifier


class SignalAdminError(Exception):
    """User-facing, safe-to-print error."""


@dataclass(frozen=True)
class CancelResult:
    signal_id: str
    summary: str
    notified: bool
    tp1_was_hit: bool


def resolve_signal(db: Database, ref: str):
    """Find one signal by full id or unique prefix (>= 4 chars)."""
    ref = ref.strip().lower()
    if len(ref) < 4 or not all(c in "0123456789abcdef" for c in ref):
        raise SignalAdminError("signal id must be at least 4 hex characters (see `main.py signals`)")
    rows = db.con.execute("SELECT * FROM signals WHERE signal_id LIKE ? ESCAPE '\\'", (ref + "%",)).fetchall()
    if not rows:
        raise SignalAdminError(f"no signal matches {ref!r}")
    if len(rows) > 1:
        raise SignalAdminError(f"{ref!r} is ambiguous ({len(rows)} matches); use more characters")
    return rows[0]


def cancel_signal(db: Database, notifier: TelegramNotifier | None, ref: str, reason: str,
                  now: pd.Timestamp | None = None, notify: bool = True) -> CancelResult:
    reason = (reason or "").strip()
    if not reason:
        raise SignalAdminError("a cancellation reason is required (--reason)")
    s = resolve_signal(db, ref)
    sid = s["signal_id"]
    done = [e["event"] for e in db.events(sid) if e["event"] in TERMINAL]
    if done:
        raise SignalAdminError(f"signal {sid} is already closed ({done[0]}); history cannot be changed")
    now = now or pd.Timestamp.now(tz="UTC")
    tp1 = db.has_event(sid, "TP1")
    note = f"Cancelled manually: {reason}" + (" (TP1 had already been reached; remaining position outcome not recorded)" if tp1 else "")
    db.add_event(sid, "CANCELLED", None, note, now)  # append-only; signal row and prior events untouched
    sent = False
    if notify and notifier is not None:
        sent = notifier.event(sid, "CANCELLED", None, note, now)
    return CancelResult(sid, f"{s['direction']} {s['instrument']} {s['setup']} ({s['model']}, {s['timeframe']}) @ {s['entry']:.2f}", sent, tp1)


def list_open(db: Database) -> list[str]:
    rows = db.open_signals()
    return [f"{r['signal_id']}  {r['created_at'][:16]}  {r['model']:<9} {r['style']:<8} {r['direction']:<4} {r['setup']:<14} "
            f"entry {r['entry']:.2f}  SL {r['stop_loss']:.2f}  TP2 {r['tp2']:.2f}" for r in rows]
