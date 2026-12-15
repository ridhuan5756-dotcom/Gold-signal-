"""Owner actions on open signals. History is append-only: nothing is edited or deleted."""
from __future__ import annotations

import pandas as pd

from gbi.database.db import Database


def list_open(db: Database, tz: str) -> str:
    rows = db.open_signals()
    if not rows:
        return "no open signals"
    return "\n".join(
        f"{s['signal_id']}  {pd.Timestamp(s['created_at']).tz_convert(tz):%d/%m %H:%M}  {s['direction']:<4} {s['model']:<10} "
        f"entry {s['entry']:.2f}  SL {s['stop_loss']:.2f}  TP {s['tp2']:.2f}" for s in rows)


def add_owner_event(db: Database, notifier, id_prefix: str, event: str, note: str,
                    now: pd.Timestamp) -> tuple[bool, str]:
    """CANCELLED or UPDATED on the one open signal whose id starts with `id_prefix`."""
    matches = [s["signal_id"] for s in db.open_signals() if id_prefix and s["signal_id"].startswith(id_prefix)]
    if len(matches) != 1:
        return False, f"{len(matches)} open signals match {id_prefix!r} - run `signals` to see the ids"
    db.add_event(matches[0], event, None, note, now)
    notifier.event(matches[0], event, None, note, now)
    return True, f"{event} recorded for {matches[0]}"
