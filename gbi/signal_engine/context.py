"""As-of market view: strategies can only see bars that have CLOSED at `now`."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gbi.core import Timeframe


class PreparedFrame:
    def __init__(self, tf: Timeframe, df: pd.DataFrame):
        self.tf, self.df = tf, df
        self.close_ns = (df.index + tf.delta).as_unit("ns").asi8  # bar close times (ns, UTC)
        self._arr: dict[str, np.ndarray] = {}

    def arr(self, name: str) -> np.ndarray:
        a = self._arr.get(name)
        if a is None:
            a = self._arr[name] = self.df[name].to_numpy()
        return a

    def last_closed_pos(self, now: pd.Timestamp) -> int:
        return int(np.searchsorted(self.close_ns, now.value, side="right")) - 1


@dataclass
class Row:
    frame: PreparedFrame
    pos: int

    def __getitem__(self, name: str):
        return self.frame.arr(name)[self.pos]

    @property
    def time(self) -> pd.Timestamp:
        return self.frame.df.index[self.pos]

    @property
    def close_time(self) -> pd.Timestamp:
        return self.time + self.frame.tf.delta

    def window(self, name: str, n: int) -> np.ndarray:
        return self.frame.arr(name)[max(0, self.pos - n + 1): self.pos + 1]


class MarketContext:
    def __init__(self, frames: dict[Timeframe, PreparedFrame], now: pd.Timestamp | None = None,
                 spread: float | None = None, instrument: str = "XAUUSD"):
        self.frames, self.now, self.spread, self.instrument = frames, now, spread, instrument

    def at(self, tf: Timeframe) -> Row | None:
        f = self.frames.get(tf)
        if f is None or self.now is None:
            return None
        pos = f.last_closed_pos(self.now)
        return Row(f, pos) if pos >= 0 else None
