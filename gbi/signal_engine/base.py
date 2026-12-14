from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from gbi.config.settings import AppConfig, StyleConfig
from gbi.core import Signal, Style, Timeframe
from gbi.signal_engine.context import MarketContext


class ResolvedStyle:
    """StyleConfig with parsed timeframes."""

    def __init__(self, style: Style, cfg: StyleConfig):
        self.style = style
        self.base_tf = Timeframe.parse(cfg.base_tf)
        self.bias_tfs = [Timeframe.parse(t) for t in cfg.bias_tfs]
        self.max_hold_bars = cfg.max_hold_bars
        self.expiry_bars = cfg.expiry_bars

    @property
    def required_tfs(self) -> list[Timeframe]:
        return [self.base_tf, *[t for t in self.bias_tfs if t != self.base_tf]]


def resolve_style(app: AppConfig, style: Style) -> ResolvedStyle:
    return ResolvedStyle(style, app.scalping if style is Style.SCALPING else app.intraday)


class Strategy(ABC):
    """A strategy turns an as-of MarketContext into at most one Signal. It never sees the future."""

    name: str

    def __init__(self, app: AppConfig):
        self.app = app
        self.last_reject: str = ""

    @abstractmethod
    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None: ...

    def _expiry(self, row_close_time: pd.Timestamp, style: ResolvedStyle) -> pd.Timestamp:
        return row_close_time + style.base_tf.delta * style.expiry_bars
