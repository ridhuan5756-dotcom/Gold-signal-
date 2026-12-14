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


@dataclass(frozen=True)
class UpdateResult:
    signal_id: str
    changes: tuple[str, ...]
    notified: bool
    rr_now: float


_FIELD = {"sl": "stop_loss", "tp1": "tp1", "tp2": "tp2"}
_LABEL = {"stop_loss": "SL", "tp1": "TP1", "tp2": "TP2"}


def update_signal(db: Database, notifier: TelegramNotifier | None, ref: str, reason: str, sl: float | None = None,
                  tp1: float | None = None, tp2: float | None = None, allow_widen: bool = False,
                  now: pd.Timestamp | None = None, notify: bool = True) -> UpdateResult:
    """Revise the stop/targets of an OPEN signal. Appends revisions + an UPDATED event; the signal row is never edited.
    Applies to price action from `now` onward only (never retroactively)."""
    reason = (reason or "").strip()
    if not reason:
        raise SignalAdminError("an update reason is required (--reason)")
    s = resolve_signal(db, ref)
    sid = s["signal_id"]
    done = [e["event"] for e in db.events(sid) if e["event"] in TERMINAL]
    if done:
        raise SignalAdminError(f"signal {sid} is already closed ({done[0]}); history cannot be changed")
    sign = 1 if s["direction"] == "BUY" else -1
    cur = db.effective_levels(sid)
    entry, tp1_hit = cur["entry"], db.has_event(sid, "TP1")
    new = {"stop_loss": sl, "tp1": tp1, "tp2": tp2}
    for k, v in new.items():
        if v is not None and (v != v or v in (float("inf"), float("-inf")) or v <= 0):
            raise SignalAdminError(f"{_LABEL[k]} must be a positive finite price")
    tgt = {k: (v if v is not None else cur[k]) for k, v in new.items()}
    changed = {k: v for k, v in new.items() if v is not None and abs(v - cur[k]) > 1e-9}
    if any(v is not None for v in new.values()) and not changed:
        raise SignalAdminError("no change: the given levels equal the current ones")
    if "stop_loss" in changed:
        d_new, d_cur = (entry - tgt["stop_loss"]) * sign, (entry - cur["stop_loss"]) * sign
        if d_new > d_cur + 1e-9 and not allow_widen:
            raise SignalAdminError("refused: this widens the stop (more risk). Re-run with --allow-widen if you really mean it")
        if d_new < -1e-9 and not tp1_hit:
            raise SignalAdminError("refused: a stop beyond entry (locking profit) is only allowed after TP1 was reached")
    for k in ("tp1", "tp2"):
        if k in changed and (tgt[k] - entry) * sign <= 0:
            raise SignalAdminError(f"refused: {_LABEL[k]} must be on the profit side of entry {entry:.2f}")
    if "tp1" in changed and tp1_hit:
        raise SignalAdminError("refused: TP1 was already reached and cannot be moved")
    if (tgt["tp2"] - tgt["tp1"]) * sign <= 0:
        raise SignalAdminError("refused: TP2 must be beyond TP1 in the trade direction")
    now = now or pd.Timestamp.now(tz="UTC")
    parts = [f"{_LABEL[k]} {cur[k]:.2f} -> {v:.2f}" for k, v in changed.items()]
    widened = "stop_loss" in changed and (entry - tgt["stop_loss"]) * sign > (entry - cur["stop_loss"]) * sign + 1e-9
    note = f"Manual update: {reason}" + (" | " + "; ".join(parts) if parts else "") + (" | STOP WIDENED (override)" if widened else "")
    for k, v in changed.items():
        db.add_revision(sid, k, cur[k], v, reason, now)
    db.add_event(sid, "UPDATED", None, note, now, commit=False)
    db.con.commit()
    rr = abs(tgt["tp2"] - entry) / cur["risk0"]
    sent = bool(notify and notifier is not None and notifier.event(sid, "UPDATED", None, note, now))
    return UpdateResult(sid, tuple(parts), sent, rr)
