"""Owner actions on open signals. History is append-only: nothing is edited or deleted."""
from __future__ import annotations

import math

import pandas as pd

from gbi.database.db import Database

_LABEL = {"stop_loss": "SL", "tp1": "TP1", "tp2": "TP2"}


def list_open(db: Database, tz: str) -> str:
    rows = db.open_signals()
    if not rows:
        return "no open signals"
    lines = []
    for s in rows:
        lv = db.effective_levels(s["signal_id"])
        revised = "  (revised)" if db.revisions(s["signal_id"]) else ""
        lines.append(f"{s['signal_id']}  {pd.Timestamp(s['created_at']).tz_convert(tz):%d/%m %H:%M}  {s['direction']:<4} "
                     f"{s['model']:<10} entry {s['entry']:.2f}  SL {lv['stop_loss']:.2f}  TP {lv['tp2']:.2f}{revised}")
    return "\n".join(lines)


def _find_open(db: Database, id_prefix: str) -> tuple[str | None, str]:
    matches = [s["signal_id"] for s in db.open_signals() if id_prefix and s["signal_id"].startswith(id_prefix)]
    if len(matches) != 1:
        return None, f"{len(matches)} open signals match {id_prefix!r} - run `signals` to see the ids"
    return matches[0], ""


def add_owner_event(db: Database, notifier, id_prefix: str, event: str, note: str, now: pd.Timestamp,
                    notify: bool = True) -> tuple[bool, str]:
    """CANCELLED or UPDATED on the one open signal whose id starts with `id_prefix`."""
    sid, why = _find_open(db, id_prefix)
    if sid is None:
        return False, why
    if event == "CANCELLED" and db.has_event(sid, "TP1"):
        note += " (TP1 had already been reached; the rest of the position is not recorded)"
    db.add_event(sid, event, None, note, now)
    if notify:
        notifier.event(sid, event, None, note, now)
    return True, f"{event} recorded for {sid}"


def update_levels(db: Database, notifier, id_prefix: str, reason: str, now: pd.Timestamp, sl: float | None = None,
                  tp1: float | None = None, tp2: float | None = None, allow_widen: bool = False,
                  notify: bool = True) -> tuple[bool, str]:
    """Revise the stop / targets of an open signal: append-only revisions plus an UPDATED event.

    Takes effect on bars that open from `now` onward. R is still measured against the original stop.
    """
    reason = (reason or "").strip()
    if not reason:
        return False, "a reason is required"
    sid, why = _find_open(db, id_prefix)
    if sid is None:
        return False, why
    direction = db.con.execute("SELECT direction FROM signals WHERE signal_id=?", (sid,)).fetchone()[0]
    sign = 1 if direction == "BUY" else -1
    cur, tp1_hit = db.effective_levels(sid), db.has_event(sid, "TP1")
    entry = cur["entry"]
    given = {k: v for k, v in (("stop_loss", sl), ("tp1", tp1), ("tp2", tp2)) if v is not None}
    for k, v in given.items():
        if not math.isfinite(v) or v <= 0:
            return False, f"{_LABEL[k]} must be a positive price"
    changed = {k: v for k, v in given.items() if abs(v - cur[k]) > 1e-9}
    if given and not changed:
        return False, "no change: these are already the levels"
    new = {**cur, **changed}
    widened = (entry - new["stop_loss"]) * sign > (entry - cur["stop_loss"]) * sign + 1e-9
    if widened and not allow_widen:
        return False, "refused: this widens the stop (more risk); add --allow-widen if you mean it"
    if "stop_loss" in changed and (entry - new["stop_loss"]) * sign < -1e-9 and not tp1_hit:
        return False, "refused: a stop beyond entry is only allowed after TP1 was reached"
    if any(k in changed and (new[k] - entry) * sign <= 0 for k in ("tp1", "tp2")):
        return False, f"refused: targets must be on the profit side of entry {entry:.2f}"
    if "tp1" in changed and tp1_hit:
        return False, "refused: TP1 was already reached"
    if changed.keys() & {"tp1", "tp2"} and (new["tp2"] - new["tp1"]) * sign < 0:
        return False, "refused: TP2 must not be nearer than TP1"
    parts = [f"{_LABEL[k]} {cur[k]:.2f} -> {v:.2f}" for k, v in changed.items()]
    note = f"Manual update: {reason}" + (" | " + "; ".join(parts) if parts else "") + (" | STOP WIDENED" if widened else "")
    for k, v in changed.items():
        db.add_revision(sid, k, cur[k], v, reason, now)
    db.add_event(sid, "UPDATED", None, note, now)
    if notify:
        notifier.event(sid, "UPDATED", None, note, now)
    return True, f"UPDATED recorded for {sid}" + (": " + "; ".join(parts) if parts else "")
