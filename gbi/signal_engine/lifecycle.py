"""Single source of truth for how an open signal resolves on each new bar (live AND backtest)."""
from __future__ import annotations

from dataclasses import dataclass, replace

from gbi.config.settings import AppConfig, CostConfig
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
    riding: bool = False  # hold_while_outside: price is running outside the band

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


def trade_rules(setup: str, app: AppConfig) -> tuple[str, float]:
    """(exit rule, minimum RR) of a signal, from its setup name. "" = fixed stop and targets."""
    o = app.bbma.oa
    if "OA-EXTREME" in setup or "OA-MAGIC-EXTREME" in setup:
        return o.extreme_tp, app.risk.min_rr if o.extreme_rr_filter else o.unfiltered_min_rr
    if "OA-MHV" in setup:
        return o.mhv_exit, app.risk.min_rr if o.mhv_rr_filter else o.unfiltered_min_rr
    return "", app.risk.min_rr


def step(st: TradeState, rule: str, bar, prev, costs: CostConfig) -> list[str]:
    """One bar of an open trade. `bar` / `prev` map column names to values (prev = the candle before).

    Moving targets are read from the previous closed candle, so they are known when the bar opens.
    """
    if not rule:
        return advance(st, bar["high"], bar["low"], costs)
    if st.closed:
        return []
    s, sp = st.direction.sign, costs.spread
    buy = s > 0
    ask = 0.0 if buy else sp  # longs close at bid, shorts at ask
    if (bar["low"] <= st.sl) if buy else (bar["high"] + sp >= st.sl):
        st.closed, st.exit_reason, st.exit_price = True, "SL", st.sl - s * costs.slippage
        return ["SL"]
    ma5, ma10 = prev["ma5h" if buy else "ma5l"], prev["ma10h" if buy else "ma10l"]
    mid, far = prev["bb_mid"], prev["bb_up" if buy else "bb_lo"]
    nearer = min if buy else max  # whichever of two targets price reaches first
    if rule == "opp_ma5_touch":
        st.tp1 = st.tp2 = ma5
    elif rule in ("opp_ma5_ma10", "mid_bb_cap"):
        farther = max(ma5, ma10) if buy else min(ma5, ma10)
        st.tp1, st.tp2 = ma5, farther if rule == "opp_ma5_ma10" else nearer(farther, mid)
    elif rule == "mid_bb":
        st.tp1 = st.tp2 = mid
    else:  # hold_while_outside
        st.tp1, st.tp2 = mid, far

    def reached(level: float) -> bool:
        return bar["high"] >= level if buy else bar["low"] + sp <= level

    events: list[str] = []
    if rule == "hold_while_outside":
        if (bar["close"] > bar["bb_up"]) if buy else (bar["close"] < bar["bb_lo"]):
            st.riding = True  # running outside the band: no target until a candle closes back inside
        elif st.riding:
            st.closed, st.exit_reason, st.exit_price = True, "TP2", bar["close"] + ask
            return ["TP2"]
    if not st.tp1_hit and reached(st.tp1):
        st.tp1_hit = True
        events.append("TP1")
    if reached(st.tp2) and not st.riding:
        opened = bar["open"] + ask  # a gap through the line fills at the open
        st.closed, st.exit_reason = True, "TP2"
        st.exit_price = max(st.tp2, opened) if buy else min(st.tp2, opened)
        events.append("TP2")
    return events
