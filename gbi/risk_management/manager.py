"""Configurable risk gate. Pure function of (signal, market state, running day state)."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from gbi.config.settings import RiskConfig
from gbi.core import Signal


@dataclass
class RiskDecision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)  # why blocked ("NO TRADE")


def position_size_lots(balance: float, risk_pct: float, risk_distance: float, contract_oz: float = 100.0) -> float:
    """Suggested lots for information only (XAUUSD 1 lot = 100 oz). No order is ever placed."""
    if risk_distance <= 0:
        return 0.0
    return round(balance * risk_pct / 100.0 / (risk_distance * contract_oz), 2)


class RiskManager:
    def __init__(self, cfg: RiskConfig):
        self.cfg = cfg
        self._day: pd.Timestamp | None = None
        self.signals_today = 0
        self.loss_r_today = 0.0
        self.consec_losses = 0

    def _roll(self, now: pd.Timestamp) -> None:
        day = now.normalize()
        if self._day != day:
            self._day, self.signals_today, self.loss_r_today = day, 0, 0.0
            self.consec_losses = 0  # circuit breaker cools off at the next trading day (documented)

    def on_signal(self, now: pd.Timestamp) -> None:
        self._roll(now)
        self.signals_today += 1

    def on_outcome(self, now: pd.Timestamp, r: float) -> None:
        self._roll(now)
        if r < 0:
            self.loss_r_today += -r
        self.consec_losses = self.consec_losses + 1 if r < 0 else 0

    def check(self, sig: Signal, now: pd.Timestamp, spread: float | None, atr: float | None,
              atr_ratio: float | None, min_rr: float | None = None) -> RiskDecision:
        c, why = self.cfg, []
        self._roll(now)
        floor = c.min_rr if min_rr is None else min_rr
        if sig.rr < floor - 1e-9:
            why.append(f"RR {sig.rr:.2f} < {floor}")
        if sig.confidence < c.min_confidence:
            why.append(f"confidence {sig.confidence:.0f} < {c.min_confidence:.0f}")
        if self.signals_today >= c.max_daily_signals:
            why.append(f"daily signal cap {c.max_daily_signals} reached")
        if self.consec_losses >= c.max_consecutive_losses:
            why.append(f"{self.consec_losses} consecutive losing signals (cap {c.max_consecutive_losses})")
        if self.loss_r_today >= c.max_daily_loss_r:
            why.append(f"daily loss {self.loss_r_today:.1f}R >= cap {c.max_daily_loss_r}R")
        if spread is not None:
            if spread > c.max_spread:
                why.append(f"spread {spread:.2f} > {c.max_spread}")
            if atr and spread > c.max_spread_atr_frac * atr:
                why.append(f"spread {spread:.2f} > {c.max_spread_atr_frac:.0%} of ATR")
        if atr_ratio is not None and atr_ratio == atr_ratio:
            if atr_ratio > c.max_atr_ratio:
                why.append(f"extreme volatility (ATR ratio {atr_ratio:.1f})")
            elif atr_ratio < c.min_atr_ratio:
                why.append(f"dead market (ATR ratio {atr_ratio:.1f})")
        return RiskDecision(not why, why)
