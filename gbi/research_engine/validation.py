"""Chronological splits (with purging) and walk-forward windows."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Segments:
    train: tuple[pd.Timestamp, pd.Timestamp]
    val: tuple[pd.Timestamp, pd.Timestamp]
    test: tuple[pd.Timestamp, pd.Timestamp]


def chronological_split(start: pd.Timestamp, end: pd.Timestamp, train: float, val: float) -> Segments:
    span = end - start
    t1, t2 = start + span * train, start + span * (train + val)
    return Segments((start, t1), (t1, t2), (t2, end))


def select_trades(trades: pd.DataFrame, seg: tuple[pd.Timestamp, pd.Timestamp]) -> pd.DataFrame:
    """Trades ENTERED and fully EXITED inside the segment (purging: trades straddling a boundary are dropped,
    so no outcome information leaks across the train/val/test frontier)."""
    if trades.empty:
        return trades
    m = (trades["entry_time"] >= seg[0]) & (trades["exit_time"] <= seg[1])
    return trades[m]


def walk_forward_windows(start: pd.Timestamp, end: pd.Timestamp, train: pd.Timedelta, test: pd.Timedelta,
                         step: pd.Timedelta | None = None) -> list[tuple[tuple[pd.Timestamp, pd.Timestamp], tuple[pd.Timestamp, pd.Timestamp]]]:
    step = step or test
    out, t = [], start
    while t + train + test <= end:
        out.append(((t, t + train), (t + train, t + train + test)))
        t += step
    return out
