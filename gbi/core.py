"""Core domain types shared by every module."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import pandas as pd

_MINUTES = {"M1": 1, "M5": 5, "M15": 15, "M30": 30, "H1": 60, "H4": 240}


class Timeframe(str, Enum):
    M1 = "M1"
    M5 = "M5"
    M15 = "M15"
    M30 = "M30"
    H1 = "H1"
    H4 = "H4"

    @property
    def minutes(self) -> int:
        return _MINUTES[self.value]

    @property
    def delta(self) -> pd.Timedelta:
        return pd.Timedelta(minutes=self.minutes)

    @classmethod
    def parse(cls, value: "str | Timeframe") -> "Timeframe":
        return value if isinstance(value, Timeframe) else cls(str(value).upper())


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

    @property
    def sign(self) -> int:
        return 1 if self is Direction.BUY else -1


class Style(str, Enum):
    SCALPING = "SCALPING"
    INTRADAY = "INTRADAY"


class Grade(str, Enum):
    A_PLUS = "A+"
    A = "A"
    B = "B"
    NO_TRADE = "NO TRADE"


def grade_for(confidence: float, a_plus: float = 80, a: float = 65, b: float = 50) -> Grade:
    if confidence >= a_plus:
        return Grade.A_PLUS
    if confidence >= a:
        return Grade.A
    if confidence >= b:
        return Grade.B
    return Grade.NO_TRADE


@dataclass(frozen=True)
class Signal:
    """Immutable trade signal. Any later change is recorded as a separate event."""

    model: str  # A_BBMA | B_HYBRID | C_SMC
    instrument: str
    style: Style
    direction: Direction
    setup: str
    timeframe: Timeframe
    htf_bias: str
    bbma_confirmation: str
    structure_confirmation: str
    entry: float
    stop_loss: float
    tp1: float
    tp2: float
    rr: float
    confidence: float
    grade: Grade
    created_at: pd.Timestamp  # close time of the bar that produced the signal
    expires_at: pd.Timestamp
    reasons: tuple[str, ...] = ()
    invalidations: tuple[str, ...] = ()
    news_status: str = "NEWS FILTER NOT EVALUATED"
    regime: str = "UNKNOWN"
    meta: dict[str, Any] = field(default_factory=dict, compare=False, hash=False)

    @property
    def risk(self) -> float:
        return abs(self.entry - self.stop_loss)

    @property
    def signal_id(self) -> str:
        key = "|".join(
            [self.model, self.instrument, self.style.value, self.timeframe.value,
             self.direction.value, self.setup, self.created_at.isoformat()]
        )
        return hashlib.sha1(key.encode()).hexdigest()[:16]
