from __future__ import annotations

import pandas as pd

from gbi.database.db import Database
from gbi.telegram.notifier import format_summary


def period_summary(db: Database, days: int, title: str) -> str:
    since = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=days)
    return format_summary(title, db.outcomes_df(since))


def daily_summary(db: Database) -> str:
    return period_summary(db, 1, "Daily performance summary")


def weekly_report(db: Database) -> str:
    return period_summary(db, 7, "Weekly performance report")
