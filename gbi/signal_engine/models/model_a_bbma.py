"""MODEL A - Pure BBMA (Oma Ally-style). No SMC input of any kind."""
from __future__ import annotations

import dataclasses

from gbi.bbma_engine.setups import SETUP_PRIORITY
from gbi.core import Direction, Signal, grade_for
from gbi.indicators.regime import classify_regime
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.bias import bias_report
from gbi.signal_engine.context import MarketContext, Row
from gbi.signal_engine.levels import compute_levels
from gbi.signal_engine.models.model_a_oa import OASop

BASE_SCORE = {"reentry": 55, "mhv": 50, "momentum": 40, "extreme": 35}


class ModelA(Strategy):
    name = "A_BBMA"

    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None:
        if self.app.bbma.profile == "oa_sop":
            oa = OASop(self.app)
            sig = oa.evaluate(ctx, style)
            self.last_reject = oa.last_reject
            return dataclasses.replace(sig, model=self.name) if sig else None
        self.last_reject = ""
        r = ctx.at(style.base_tf)
        if r is None or r["atr"] != r["atr"]:
            self.last_reject = "insufficient data"
            return None
        cfg = self.app.bbma
        for direction in (Direction.BUY, Direction.SELL):
            side = direction.value.lower()
            for kind in SETUP_PRIORITY:
                if kind not in cfg.entry_setups or not r[f"bbma_{kind}_{side}"]:
                    continue
                sig = self._build(ctx, style, r, direction, kind)
                if sig is not None:
                    return sig
        return None

    def _build(self, ctx: MarketContext, style: ResolvedStyle, r: Row, direction: Direction, kind: str) -> Signal | None:
        cfg, lv = self.app.bbma, self.app.levels
        s = direction.sign
        side = direction.value.lower()
        ok, n_aligned, bias_txt = bias_report(ctx, style.bias_tfs, direction)
        if cfg.require_htf_alignment and not ok:
            self.last_reject = f"{kind} {side}: HTF bias not aligned ({bias_txt})"
            return None
        if cfg.csak_veto:
            opp = "sell" if direction is Direction.BUY else "buy"  # alert against *this* side
            if r.window(f"bbma_csak_{'sell' if direction is Direction.SELL else 'buy'}", cfg.csak_veto_window).any():
                self.last_reject = f"{kind} {side}: CSAK veto"
                return None
        atr, entry = r["atr"], r["close"]
        n = max(cfg.mhv_window, cfg.reentry_window, lv.sl_lookback)
        if direction is Direction.SELL:
            extreme = r.window("high", max(lv.sl_lookback, 2)).max()
            ref = r.window("high", n).max()
            extreme = max(extreme, ref if kind == "extreme" else extreme)
            tp1s, tp2s = r["bb_mid"], r["bb_lo"]
        else:
            extreme = r.window("low", max(lv.sl_lookback, 2)).min()
            tp1s, tp2s = r["bb_mid"], r["bb_up"]
        levels, why = compute_levels(direction, entry, extreme, atr, tp1s, tp2s, lv)
        if levels is None:
            self.last_reject = f"{kind} {side}: {why}"
            return None
        regime = classify_regime(r["atr_ratio"], r["er"], r["bb_mid_slope"])
        score, reasons = BASE_SCORE[kind], [f"BBMA {kind.upper()} {direction.value} on {style.base_tf.value} (closed candle)"]
        if n_aligned:
            pts = 10 + 10 * (n_aligned == len(style.bias_tfs))
            score += pts
            reasons.append(f"HTF bias aligned ({bias_txt}) +{pts}")
        if levels.rr >= 3:
            score += 10
            reasons.append(f"RR {levels.rr:.2f} >= 3 +10")
        elif levels.rr >= 2.5:
            score += 5
            reasons.append(f"RR {levels.rr:.2f} >= 2.5 +5")
        ar = r["atr_ratio"]
        if ar == ar and 0.7 <= ar <= 1.8:
            score += 5
            reasons.append("volatility normal +5")
        if (regime == "TREND_UP" and s > 0) or (regime == "TREND_DOWN" and s < 0):
            score += 10
            reasons.append(f"regime {regime} supports direction +10")
        score = min(score, 100)
        t = r.close_time
        return Signal(
            model=self.name, instrument=ctx.instrument, style=style.style, direction=direction, setup=kind.upper(),
            timeframe=style.base_tf, htf_bias=bias_txt, bbma_confirmation=f"{kind.upper()} rule satisfied on closed bar",
            structure_confirmation="n/a (pure BBMA)", entry=levels.entry, stop_loss=levels.sl, tp1=levels.tp1,
            tp2=levels.tp2, rr=levels.rr, confidence=float(score), grade=grade_for(score), created_at=t,
            expires_at=self._expiry(t, style), reasons=tuple(reasons),
            invalidations=(f"Close beyond stop {levels.sl:.2f}", "HTF bias flips against direction",
                           f"Not filled within {style.expiry_bars} bars of signal"),
            regime=regime,
        )
