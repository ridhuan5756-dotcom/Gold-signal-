"""BBMA profile oa_sop: the documented SOP rules (events in gbi/bbma_engine/oa_sop.py)."""
from __future__ import annotations

import dataclasses

from gbi.core import Direction, Signal, grade_for
from gbi.indicators.regime import classify_regime
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.bias import bias_report
from gbi.signal_engine.context import MarketContext, Row
from gbi.signal_engine.levels import compute_levels, entry_cost
from gbi.signal_engine.lifecycle import trade_rules

BASE_SCORE = {"full_setup": 70, "reentry": 60, "mhv": 55, "trigger": 55, "extreme": 50, "momentum": 50}
HTF_ZONE_BARS = 3  # an HTF reentry zone or ZZL within its last 3 candles counts


class OASop(Strategy):
    name = "A_BBMA_OA"

    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None:
        self.last_reject = ""
        r = ctx.at(style.base_tf)
        if r is None or r["atr"] != r["atr"]:
            self.last_reject = "insufficient data"
            return None
        for direction in (Direction.BUY, Direction.SELL):
            for setup in self._fired(r, direction.value.lower()):
                sig = self._build(ctx, style, r, direction, setup)
                if sig is not None:
                    return sig
        return None

    def _fired(self, r: Row, side: str) -> list[str]:
        """Setups firing on this candle, strongest first."""
        o = self.app.bbma.oa
        out = []
        if o.mtf_mode == "htf_zone_ltf_trigger":
            if r[f"oa_extreme_entry_{side}"]:
                out.append("extreme")
            if r[f"oa_mhv_entry_{side}"]:
                out.append("mhv")
            if r[f"oa_csak_{side}"]:  # allowed as a trigger only because a higher-timeframe zone is required
                out.append("trigger")
        else:
            if "reentry" in o.entry_setups and r[f"oa_reentry_entry_{side}"]:
                out.append("full_setup" if r[f"oa_reentry_full_{side}"] else "reentry")
            if "mhv" in o.entry_setups and r[f"oa_mhv_entry_{side}"]:
                out.append("mhv")
            if "extreme" in o.entry_setups and r[f"oa_extreme_entry_{side}"]:
                out.append("extreme")
        if o.momentum_entry and r[f"oa_momentum_entry_{side}"]:
            out.append("momentum")
        return out

    def _direction(self, ctx: MarketContext, style: ResolvedStyle, direction: Direction) -> tuple[bool, int, str]:
        """(allowed, bonus points, text) from the higher timeframes, per mtf_mode."""
        side = direction.value.lower()
        if self.app.bbma.oa.mtf_mode == "htf_zone_ltf_trigger":
            htf = style.bias_tfs[-1]
            r = ctx.at(htf)
            if r is None or len(r.window(f"oa_zzl_{side}", HTF_ZONE_BARS)) == 0:
                return False, 0, f"{htf.value}: no data"
            zzl = bool(r.window(f"oa_zzl_{side}", HTF_ZONE_BARS).any())
            zone = bool(r.window(f"oa_reentry_zone_{side}", HTF_ZONE_BARS).any())
            what = "+".join(n for n, on in (("reentry zone", zone), ("ZZL", zzl)) if on)
            return zzl or zone, 15 if what else 0, f"{htf.value} {what or 'no reentry zone or ZZL'}"
        ok, aligned, text = bias_report(ctx, style.bias_tfs, direction)
        bonus = 10 + 10 * (aligned == len(style.bias_tfs)) if aligned else 0
        return ok or not self.app.bbma.require_htf_alignment, bonus, text

    def _build(self, ctx: MarketContext, style: ResolvedStyle, r: Row, direction: Direction, setup: str) -> Signal | None:
        o, lv = self.app.bbma.oa, self.app.levels
        s, side = direction.sign, direction.value.lower()
        allowed, bonus, bias_txt = self._direction(ctx, style, direction)
        if not allowed:
            self.last_reject = f"{setup} {side}: higher timeframe not aligned ({bias_txt})"
            return None
        magic = setup == "extreme" and r.window(f"oa_magic_extreme_{side}", o.reverse_window + o.retest_window).any()
        name = "OA-" + ("MAGIC-EXTREME" if magic else setup.upper().replace("_", "-"))
        rule, min_rr = trade_rules(name, self.app)
        atr, entry = r["atr"], r["close"]
        levels_cfg = dataclasses.replace(lv, min_rr=min_rr)
        ref = r[f"oa_stop_{side}"]
        if o.sl_mode == "reverse_candle" and ref == ref:
            extreme = ref - s * self.app.costs.spread  # beyond the reverse candle plus a spread buffer
            levels_cfg = dataclasses.replace(levels_cfg, sl_atr_buffer=0.0)
        else:
            window = r.window("low" if s > 0 else "high", max(lv.sl_lookback, 2))
            extreme = window.min() if s > 0 else window.max()

        ma5, ma10 = r["ma5h" if s > 0 else "ma5l"], r["ma10h" if s > 0 else "ma10l"]
        mid, far = r["bb_mid"], r["bb_up" if s > 0 else "bb_lo"]
        nearer, farther = (min, max) if s > 0 else (max, min)
        both = farther(ma5, ma10)
        first, final = {"opp_ma5_touch": (ma5, ma5), "opp_ma5_ma10": (ma5, both),
                        "mid_bb_cap": (ma5, nearer(both, mid)), "mid_bb": (mid, mid),
                        "hold_while_outside": (mid, far), "": (mid, far)}[rule]
        # a momentum candle is already beyond the band, so no line is left to aim at: use the minimum RR
        levels, why = compute_levels(direction, entry, extreme, atr, first, final, levels_cfg,
                                     rr_floor=setup == "momentum", cost=entry_cost(direction, self.app.costs))
        if levels is None:
            self.last_reject = f"{setup} {side}: {why}"
            return None
        if rule:  # documented targets: the MA / mid-BB lines themselves, not an R multiple
            levels = dataclasses.replace(levels, tp1=first if (first - entry) * s > 0 else final)

        score = BASE_SCORE[setup] + bonus + (5 if magic else 0)
        reasons = [f"BBMA {name} {direction.value} on {style.base_tf.value} (closed candle)",
                   f"higher timeframe: {bias_txt}"]
        if setup in ("reentry", "full_setup") and r[f"oa_reentry_midbb_{side}"]:
            score += 5
            reasons.append("mid-BB confluence +5")
        zzl = bool(r[f"oa_zzl_{side}"])
        if zzl:
            reasons.append("inside Zero Loss trend zone")
        if rule:
            reasons.append(f"exit follows a moving line ({rule}); TP shown is its level now")
        score = min(score, 100)
        t = r.close_time
        return Signal(
            model=self.name, instrument=ctx.instrument, style=style.style, direction=direction, setup=name,
            timeframe=style.base_tf, htf_bias=bias_txt, bbma_confirmation=f"{name} (oa_sop)",
            structure_confirmation="ZZL" if zzl else "n/a (pure BBMA)", entry=levels.entry, stop_loss=levels.sl,
            tp1=levels.tp1, tp2=levels.tp2, rr=levels.rr, confidence=float(score), grade=grade_for(score),
            created_at=t, expires_at=self._expiry(t, style), reasons=tuple(reasons),
            invalidations=(f"Close beyond stop {levels.sl:.2f}", "Momentum candle closes outside the band against it"),
            regime=classify_regime(r["atr_ratio"], r["er"], r["bb_mid_slope"]),
        )
