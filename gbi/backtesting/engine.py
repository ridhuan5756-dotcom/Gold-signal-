"""Event-driven, look-ahead-free backtester.

Decision at close of bar i (only data with close_time <= that moment) -> entry at OPEN of bar i+1
with spread+slippage. One open trade per (model, style). Same RiskManager/levels as live.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from gbi.config.settings import AppConfig
from gbi.core import Direction, Signal
from gbi.risk_management.manager import RiskManager
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.context import MarketContext, PreparedFrame
from gbi.signal_engine.lifecycle import open_trade, step, time_exit, trade_rules, with_bar_spread
from gbi.core import Timeframe

WARMUP = 250


@dataclass
class Trade:
    model: str
    style: str
    timeframe: str
    direction: str
    setup: str
    grade: str
    confidence: float
    regime: str
    signal_time: pd.Timestamp
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry: float
    sl: float
    tp1: float
    tp2: float
    exit_price: float
    exit_reason: str
    tp1_hit: bool
    rr_planned: float
    r: float
    bars_held: int

    def to_dict(self) -> dict:
        return asdict(self)


def run_backtest(strategy: Strategy, style: ResolvedStyle, frames: dict[Timeframe, PreparedFrame], app: AppConfig,
                 start: pd.Timestamp | None = None, end: pd.Timestamp | None = None, news=None) -> list[Trade]:
    base = frames[style.base_tf]
    idx = base.df.index
    hi, lo, op, cl = (base.arr(k) for k in ("high", "low", "open", "close"))
    n = len(idx)
    spreads = base.arr("spread") if "spread" in base.df.columns else None
    cols = {k: base.arr(k) for k in ("open", "high", "low", "close", "ma5h", "ma5l", "ma10h", "ma10l",
                                     "bb_up", "bb_lo", "bb_mid")}

    def candle(k: int) -> dict:
        return {name: values[k] for name, values in cols.items()}

    def costs_at(k: int):
        return app.costs if spreads is None else with_bar_spread(app.costs, spreads[k])

    ctx = MarketContext(frames, instrument=app.instrument, spread=app.costs.spread)
    risk = RiskManager(app.risk)
    trades: list[Trade] = []
    i = WARMUP
    while i < n - 1:
        bar_close = idx[i] + style.base_tf.delta
        if (start is not None and bar_close < start) or (end is not None and bar_close > end):
            i += 1
            continue
        if news is not None and news.check(bar_close).blocked:  # same blackout the live scanner applies
            i += 1
            continue
        ctx.now = bar_close
        sig = strategy.evaluate(ctx, style)
        if sig is None:
            i += 1
            continue
        row = ctx.at(style.base_tf)
        rule, min_rr = trade_rules(sig.setup, app)
        dec = risk.check(sig, bar_close, costs_at(i).spread, row["atr"], row["atr_ratio"], min_rr)
        if not dec.allowed:
            i += 1
            continue
        st = open_trade(sig.direction, op[i + 1], sig.stop_loss, sig.tp1, sig.tp2, costs_at(i + 1), min_rr)
        if st is None:  # entry missed: price ran away / gapped
            i += 1
            continue
        risk.on_signal(bar_close)
        j, last = i + 1, min(n - 1, i + style.max_hold_bars)
        while j <= last:
            step(st, rule, candle(j), candle(j - 1), costs_at(j))
            if st.closed:
                break
            j += 1
        if not st.closed:
            j = last
            time_exit(st, cl[j], costs_at(j))
        r = st.r_multiple()
        exit_close = idx[j] + style.base_tf.delta
        risk.on_outcome(exit_close, r)
        trades.append(Trade(
            model=sig.model, style=sig.style.value, timeframe=sig.timeframe.value, direction=sig.direction.value,
            setup=sig.setup, grade=sig.grade.value, confidence=sig.confidence, regime=sig.regime,
            signal_time=bar_close, entry_time=idx[i + 1], exit_time=exit_close, entry=st.entry, sl=sig.stop_loss,
            tp1=sig.tp1, tp2=sig.tp2, exit_price=st.exit_price, exit_reason=st.exit_reason, tp1_hit=st.tp1_hit,
            rr_planned=sig.rr, r=r, bars_held=j - i))
        i = j  # next decision at close of the exit bar (no overlap)
    return trades
