"""Single source of truth for how an open signal resolves on each new bar (live AND backtest)."""
from __future__ import annotations

from dataclasses import dataclass, replace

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


def fill_entry(direction: Direction, next_open: float, costs: CostConfig) -> float:
    """BUY fills at ask(+slippage); SELL at bid(-slippage). Raw OHLC is treated as BID."""
    return next_open + costs.spread + costs.slippage if direction is Direction.BUY else next_open - costs.slippage


def with_bar_spread(costs: CostConfig, bar_spread: float | None) -> CostConfig:
    """Costs for one bar: the recorded spread when it is wider than the configured floor.

    MT5 history tends to record a bar's tightest spread, so it may only ever make costs worse.
    """
    if bar_spread is None or bar_spread != bar_spread:
        return costs
    spread = max(costs.spread, float(bar_spread) * costs.bar_spread_mult)
    return costs if spread == costs.spread else replace(costs, spread=spread)


def open_trade(direction: Direction, next_open: float, sl: float, tp1: float, tp2: float, costs: CostConfig,
               min_rr: float) -> TradeState | None:
    """Fill at the bar after the signal. None = entry missed (price ran past the stop, or RR fell below minimum)."""
    fill = fill_entry(direction, next_open, costs)
    st = TradeState(direction, fill, sl, tp1, tp2)
    if (fill - sl) * direction.sign <= 0 or abs(tp2 - fill) / st.risk < min_rr - 1e-9:
        return None
    return st


def time_exit(st: TradeState, close: float, costs: CostConfig) -> None:
    """Maximum holding period reached: close at market (shorts at ASK)."""
    st.closed, st.exit_reason = True, "TIME"
    st.exit_price = close if st.direction is Direction.BUY else close + costs.spread


def advance(st: TradeState, high: float, low: float, costs: CostConfig) -> list[str]:
    """Process one bar. Conservative: if SL and a target are both inside the bar, SL wins."""
    if st.closed:
        return []
    sp = costs.spread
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
