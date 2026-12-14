"""Single source of truth for how an open signal resolves on each new bar (live AND backtest)."""
from __future__ import annotations

from dataclasses import dataclass

from gbi.config.settings import CostConfig
from gbi.core import Direction


@dataclass
class TradeState:
    direction: Direction
    entry: float  # actual (cost-adjusted) fill
    sl: float
    tp1: float
    tp2: float
    tp1_hit: bool = False
    closed: bool = False
    exit_price: float = float("nan")
    exit_reason: str = ""

    @property
    def risk(self) -> float:
        return abs(self.entry - self.sl)

    def r_multiple(self) -> float:
        pnl = (self.exit_price - self.entry) * self.direction.sign
        return pnl / self.risk


def fill_entry(direction: Direction, next_open: float, costs: CostConfig, spread: float | None = None) -> float:
    """BUY fills at ask(+slippage); SELL at bid(-slippage). Raw OHLC is treated as BID."""
    sp = costs.spread if spread is None else spread
    return next_open + sp + costs.slippage if direction is Direction.BUY else next_open - costs.slippage


def advance(st: TradeState, high: float, low: float, costs: CostConfig, spread: float | None = None) -> list[str]:
    """Process one bar. Conservative: if SL and a target are both inside the bar, SL wins."""
    if st.closed:
        return []
    sp = costs.spread if spread is None else spread  # per-bar spread override (shorts exit at ask)
    if st.direction is Direction.BUY:
        hit_sl, hit1, hit2 = low <= st.sl, high >= st.tp1, high >= st.tp2
    else:  # shorts close at ASK = bid + spread
        hit_sl, hit1, hit2 = high + sp >= st.sl, low + sp <= st.tp1, low + sp <= st.tp2
    ev: list[str] = []
    if hit_sl:
        st.closed, st.exit_reason = True, "SL"
        st.exit_price = st.sl - st.direction.sign * costs.slippage
        return ["SL"]
    if hit1 and not st.tp1_hit:
        st.tp1_hit = True
        ev.append("TP1")
    if hit2:
        st.closed, st.exit_reason, st.exit_price = True, "TP2", st.tp2
        ev.append("TP2")
    return ev
