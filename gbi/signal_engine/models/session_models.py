"""Candidate strategies D, E, F. Rules were fixed before they were first run on real data.

All three share the stop rules of the other models and a 2R target measured after entry costs.
"""
from __future__ import annotations

from gbi.core import Direction, Signal, grade_for
from gbi.indicators.regime import classify_regime
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.context import MarketContext, Row
from gbi.signal_engine.levels import compute_levels, entry_cost

CONFIDENCE = 60.0  # these rules carry no scoring; fixed so the shared risk gate treats them alike


class _Candidate(Strategy):
    setup = ""

    def trigger(self, ctx: MarketContext, style: ResolvedStyle, r: Row, direction: Direction) -> str | None:
        """Reason text when the setup fires on the closed bar `r`, else None."""
        raise NotImplementedError

    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None:
        self.last_reject = ""
        r = ctx.at(style.base_tf)
        if r is None or r["atr"] != r["atr"]:
            self.last_reject = "insufficient data"
            return None
        lv = self.app.levels
        for direction in (Direction.BUY, Direction.SELL):
            reason = self.trigger(ctx, style, r, direction)
            if reason is None:
                continue
            n = max(lv.sl_lookback, 2)
            extreme = r.window("low", n).min() if direction is Direction.BUY else r.window("high", n).max()
            levels, why = compute_levels(direction, r["close"], extreme, r["atr"], None, None, lv, rr_floor=True,
                                         cost=entry_cost(direction, self.app.costs))
            if levels is None:
                self.last_reject = f"{direction.value}: {why}"
                continue
            t = r.close_time
            return Signal(
                model=self.name, instrument=ctx.instrument, style=style.style, direction=direction, setup=self.setup,
                timeframe=style.base_tf, htf_bias="n/a", bbma_confirmation="n/a", structure_confirmation=reason,
                entry=levels.entry, stop_loss=levels.sl, tp1=levels.tp1, tp2=levels.tp2, rr=levels.rr,
                confidence=CONFIDENCE, grade=grade_for(CONFIDENCE), created_at=t, expires_at=self._expiry(t, style),
                reasons=(reason,), invalidations=(f"Close beyond stop {levels.sl:.2f}",),
                regime=classify_regime(r["atr_ratio"], r["er"], r["bb_mid_slope"]),
            )
        return None


class AsiaBreakout(_Candidate):
    """First close of the day beyond the Asian-session range, during London / New York."""
    name, setup = "D_ASIA", "ASIA-BREAKOUT"

    def trigger(self, ctx, style, r, direction):
        up = direction is Direction.BUY
        if not r["asia_break_up" if up else "asia_break_down"]:
            return None
        level = r["asia_hi" if up else "asia_lo"]
        return f"Closed {'above' if up else 'below'} Asian range {level:.2f}"


class TrendPullback(_Candidate):
    """Higher-timeframe EMA50 trend; base-timeframe pullback to EMA20 that resumes."""
    name, setup = "E_PULLBACK", "EMA-PULLBACK"

    def trigger(self, ctx, style, r, direction):
        htf = ctx.at(style.bias_tfs[-1])
        if not r["in_session"] or htf is None or r.pos < 3:
            return None
        s = direction.sign
        ma = htf.window("ma50", 4)
        if len(ma) < 4 or not ((htf["close"] - ma[-1]) * s > 0 and (ma[-1] - ma[0]) * s > 0):
            return None
        near = r.window("low" if s > 0 else "high", 3)
        if not ((r.window("ema20", 3) - near) * s >= 0).any():  # no touch of EMA20 in the last 3 bars
            return None
        prev = r.window("high" if s > 0 else "low", 2)[0]
        if not ((r["close"] - r["ema20"]) * s > 0 and (r["close"] - r["open"]) * s > 0 and (r["close"] - prev) * s > 0):
            return None
        return f"{style.bias_tfs[-1].value} EMA50 trend, pullback to EMA20 resumed"


class DaySweepReversal(_Candidate):
    """Previous day's high / low is pierced and the same bar closes back inside."""
    name, setup = "F_SWEEP", "PDH-PDL-SWEEP"

    def trigger(self, ctx, style, r, direction):
        up = direction is Direction.BUY
        if not r["sweep_pdl" if up else "sweep_pdh"]:
            return None
        level = r["pdl" if up else "pdh"]
        return f"Swept previous day {'low' if up else 'high'} {level:.2f} and closed back inside"
