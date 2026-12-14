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
from gbi.signal_engine.lifecycle import TradeState, advance, fill_entry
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
    spread_entry: float = float("nan")

    def to_dict(self) -> dict:
        return asdict(self)


def run_backtest(strategy: Strategy, style: ResolvedStyle, frames: dict[Timeframe, PreparedFrame], app: AppConfig,
                 start: pd.Timestamp | None = None, end: pd.Timestamp | None = None, news=None) -> list[Trade]:
    base = frames[style.base_tf]
    idx = base.df.index
    hi, lo, op, cl = (base.arr(k) for k in ("high", "low", "open", "close"))
    n = len(idx)
    has_sp = app.costs.use_bar_spread and "spread" in base.df.columns
    sp_arr = base.arr("spread") * app.costs.spread_scale if has_sp else None

    def spread_at(k: int) -> float:  # per-bar spread, constant fallback where missing/NaN
        if sp_arr is None or sp_arr[k] != sp_arr[k]:
            return app.costs.spread
        return float(sp_arr[k])

    ctx = MarketContext(frames, instrument=app.instrument, spread=app.costs.spread)
    risk = RiskManager(app.risk)
    trades: list[Trade] = []
    i = WARMUP
    while i < n - 1:
        bar_close = idx[i] + style.base_tf.delta
        if (start is not None and bar_close < start) or (end is not None and bar_close > end):
            i += 1
            continue
        if news is not None and news.check(bar_close).blocked:  # historical calendar blackout (if one covers this time)
            i += 1
            continue
        ctx.now = bar_close
        sig = strategy.evaluate(ctx, style)
        if sig is None:
            i += 1
            continue
        row = ctx.at(style.base_tf)
        dec = risk.check(sig, bar_close, spread_at(i), row["atr"], row["atr_ratio"])
        if not dec.allowed:
            i += 1
            continue
        fill = fill_entry(sig.direction, op[i + 1], app.costs, spread_at(i + 1))
        st = TradeState(sig.direction, fill, sig.stop_loss, sig.tp1, sig.tp2)
        risk_fill = st.risk
        rr_fill = abs(sig.tp2 - fill) / risk_fill if risk_fill > 0 else 0
        beyond = (fill - sig.stop_loss) * sig.direction.sign <= 0
        if beyond or rr_fill < app.risk.min_rr - 1e-9:  # entry missed: price ran away / gapped
            i += 1
            continue
        risk.on_signal(bar_close)
        j, last = i + 1, min(n - 1, i + style.max_hold_bars)
        while j <= last:
            advance(st, hi[j], lo[j], app.costs, spread_at(j))
            if st.closed:
                break
            j += 1
        if not st.closed:
            j = last
            st.closed, st.exit_reason = True, "TIME"
            st.exit_price = cl[j] if st.direction is Direction.BUY else cl[j] + spread_at(j)
        r = st.r_multiple()
        exit_close = idx[j] + style.base_tf.delta
        risk.on_outcome(exit_close, r)
        trades.append(Trade(
            model=sig.model, style=sig.style.value, timeframe=sig.timeframe.value, direction=sig.direction.value,
            setup=sig.setup, grade=sig.grade.value, confidence=sig.confidence, regime=sig.regime,
            signal_time=bar_close, entry_time=idx[i + 1], exit_time=exit_close, entry=fill, sl=sig.stop_loss,
            tp1=sig.tp1, tp2=sig.tp2, exit_price=st.exit_price, exit_reason=st.exit_reason, tp1_hit=st.tp1_hit,
            rr_planned=sig.rr, r=r, bars_held=j - i, spread_entry=spread_at(i + 1)))
        i = j  # next decision at close of the exit bar (no overlap)
    return trades
