"""Entry / SL / TP computation shared by all models (rules in docs/BBMA_RULES.md §Levels)."""
from __future__ import annotations

from dataclasses import dataclass

from gbi.config.settings import CostConfig, LevelsConfig
from gbi.core import Direction
from gbi.signal_engine.lifecycle import fill_entry


@dataclass(frozen=True)
class Levels:
    entry: float
    sl: float
    tp1: float
    tp2: float
    rr: float


def entry_cost(direction: Direction, costs: CostConfig) -> float:
    """How much worse than the signal price the expected fill is."""
    return abs(fill_entry(direction, 0.0, costs))


def compute_levels(direction: Direction, entry: float, extreme: float, atr: float, tp1_struct: float | None,
                   tp2_struct: float | None, cfg: LevelsConfig, rr_floor: bool = False,
                   max_rr: float = 4.0, cost: float = 0.0) -> tuple[Levels | None, str]:
    """`extreme` = protective reference (highest high for SELL / lowest low for BUY).

    Returns (Levels, "") or (None, reason). TP2 is structural; when `rr_floor` is True it is
    pushed out to at least `min_rr` and capped at `max_rr`; otherwise RR<min_rr is rejected.
    The floor still holds after paying `cost` on entry, or the fill check would discard the signal.
    """
    s = direction.sign
    if not atr or atr != atr or atr <= 0:
        return None, "ATR unavailable"
    sl = extreme - s * cfg.sl_atr_buffer * atr
    risk = (entry - sl) * s
    if risk < cfg.min_sl_atr * atr:
        sl = entry - s * cfg.min_sl_atr * atr
        risk = cfg.min_sl_atr * atr
    if risk > cfg.max_sl_atr * atr:
        return None, f"stop too wide ({risk / atr:.1f} ATR)"
    t2 = None
    if tp2_struct is not None and (tp2_struct - entry) * s > 0:
        t2 = tp2_struct
    if rr_floor:
        dist = abs(t2 - entry) if t2 is not None else 0.0
        dist = min(max(dist, cfg.min_rr * risk + (cfg.min_rr + 1) * cost), max_rr * risk)
        t2 = entry + s * dist
    if t2 is None:
        return None, "no structural target on profit side"
    rr = (t2 - entry) * s / risk
    if rr < cfg.min_rr - 1e-9:
        return None, f"RR {rr:.2f} below minimum {cfg.min_rr:.2f}"
    t1 = entry + s * cfg.tp1_r * risk
    if tp1_struct is not None:
        d1 = (tp1_struct - entry) * s
        if d1 >= cfg.tp1_r * risk and d1 < (t2 - entry) * s:
            t1 = tp1_struct
    return Levels(entry, sl, t1, t2, rr), ""
