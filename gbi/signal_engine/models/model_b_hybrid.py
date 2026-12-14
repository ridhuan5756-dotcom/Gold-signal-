"""MODEL B - BBMA primary + SMC confirmation layer.

SMC can only VETO or add context to a signal that Model A's BBMA rules already validated;
it can never create a signal or rescue an invalid BBMA condition.
"""
from __future__ import annotations

import dataclasses

from gbi.core import Direction, Signal, grade_for
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.models.model_a_bbma import ModelA


class ModelB(Strategy):
    name = "B_HYBRID"

    def __init__(self, app):
        super().__init__(app)
        self._bbma = ModelA(app)

    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None:
        base = self._bbma.evaluate(ctx, style)
        self.last_reject = self._bbma.last_reject
        if base is None:
            return None
        cfg = self.app.smc
        r = ctx.at(style.base_tf)
        s = base.direction.sign
        notes: list[str] = []
        bonus = 0

        # 1. structure: trend (BOS/CHOCH state) of base TF must not oppose; recent CHOCH in direction counts
        trend = r["ms_trend"]
        choch_age = r["ms_choch_up_age"] if s > 0 else r["ms_choch_down_age"]
        htf = ctx.at(style.bias_tfs[0]) if style.bias_tfs else None
        htf_trend = htf["ms_trend"] if htf else 0
        struct_ok = (trend == s) or (choch_age <= cfg.sweep_window * 3)
        if cfg.b_require_structure and not struct_ok:
            self.last_reject = f"{base.setup} {base.direction.value}: SMC structure not supportive (trend={trend:+.0f})"
            return None
        if struct_ok:
            bonus += 8
            notes.append(f"structure {'bullish' if s > 0 else 'bearish'} (BOS/CHOCH state)")
        if htf_trend == s:
            bonus += 4
            notes.append(f"{style.bias_tfs[0].value} structure aligned")

        # 2. location: sells from premium / supply, buys from discount / demand
        pos = r["ms_range_pos"]
        in_zone = False
        if s < 0:
            zl, zh = r["ms_supply_lo"], r["ms_supply_hi"]
            in_zone = zl == zl and r["high"] >= zl and r["low"] <= zh
            loc_ok = (pos == pos and pos >= cfg.b_location_threshold) or in_zone
        else:
            zl, zh = r["ms_demand_lo"], r["ms_demand_hi"]
            in_zone = zl == zl and r["low"] <= zh and r["high"] >= zl
            loc_ok = (pos == pos and pos <= 1 - cfg.b_location_threshold) or in_zone
        if cfg.b_require_location and not loc_ok:
            self.last_reject = f"{base.setup} {base.direction.value}: location not premium/discount (range_pos={pos:.2f})"
            return None
        if loc_ok:
            bonus += 8
            notes.append("location in premium" if s < 0 else "location in discount")
        if in_zone:
            bonus += 4
            notes.append("price inside supply zone" if s < 0 else "price inside demand zone")

        # 3. liquidity sweep of the opposite-side liquidity just before the signal
        sweep_age = r["ms_sweep_high_age"] if s < 0 else r["ms_sweep_low_age"]
        swept = sweep_age <= cfg.sweep_window
        if cfg.b_require_sweep and not swept:
            self.last_reject = f"{base.setup} {base.direction.value}: no liquidity sweep"
            return None
        if swept:
            bonus += 8
            notes.append("recent liquidity sweep")

        score = min(100.0, base.confidence + bonus)
        return dataclasses.replace(
            base, model=self.name, setup=f"BBMA-{base.setup}+SMC", confidence=score, grade=grade_for(score),
            structure_confirmation="; ".join(notes) or "SMC checks not required / neutral",
            reasons=base.reasons + tuple(f"SMC: {x} " for x in notes),
        )
