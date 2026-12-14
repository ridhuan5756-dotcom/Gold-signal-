"""MODEL C - Pure SMC benchmark: liquidity sweep -> CHOCH (or optional BOS) entry. No BBMA input."""
from __future__ import annotations

from gbi.core import Direction, Signal, grade_for
from gbi.indicators.regime import classify_regime
from gbi.signal_engine.base import ResolvedStyle, Strategy
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.levels import compute_levels, entry_cost


class ModelC(Strategy):
    name = "C_SMC"

    def evaluate(self, ctx: MarketContext, style: ResolvedStyle) -> Signal | None:
        self.last_reject = ""
        r = ctx.at(style.base_tf)
        if r is None or r["atr"] != r["atr"]:
            self.last_reject = "insufficient data"
            return None
        cfg = self.app.smc
        for direction in (Direction.BUY, Direction.SELL):
            s = direction.sign
            ev = r["ms_choch"] == s or (cfg.c_allow_bos_entry and r["ms_bos"] == s)
            if not ev:
                continue
            sweep_age = r["ms_sweep_low_age"] if s > 0 else r["ms_sweep_high_age"]
            if sweep_age > cfg.sweep_window:
                self.last_reject = f"{direction.value}: structure shift without prior liquidity sweep"
                continue
            htf = ctx.at(style.bias_tfs[-1]) if style.bias_tfs else None
            ht = htf["ms_trend"] if htf else 0
            if cfg.c_htf_alignment == "aligned" and ht != s or cfg.c_htf_alignment == "not_opposing" and ht == -s:
                self.last_reject = f"{direction.value}: HTF structure opposes"
                continue
            sig = self._build(ctx, style, r, htf, direction, sweep_age, ht)
            if sig is not None:
                return sig
        return None

    def _build(self, ctx, style, r, htf, direction, sweep_age, ht):
        cfg, lv = self.app.smc, self.app.levels
        s = direction.sign
        entry, atr = r["close"], r["atr"]
        w = max(sweep_age, 1) + 1
        extreme = r.window("low", w).min() if s > 0 else r.window("high", w).max()
        liq = None  # nearest HTF opposite liquidity = HTF swing in profit direction
        if htf is not None:
            cand = htf["ms_swing_high"] if s > 0 else htf["ms_swing_low"]
            liq = cand if cand == cand else None
        levels, why = compute_levels(direction, entry, extreme, atr, None, liq, lv, rr_floor=True, max_rr=cfg.c_max_rr,
                                     cost=entry_cost(direction, self.app.costs))
        if levels is None:
            self.last_reject = f"{direction.value}: {why}"
            return None
        regime = classify_regime(r["atr_ratio"], r["er"], r["bb_mid_slope"])
        score, reasons = 50, [f"Liquidity sweep {sweep_age} bars ago followed by {'CHOCH' if r['ms_choch'] == s else 'BOS'} {direction.value}"]
        eq = r["ms_sweep_low_eq"] if s > 0 else r["ms_sweep_high_eq"]
        if r.window("ms_sweep_low_eq" if s > 0 else "ms_sweep_high_eq", sweep_age + 1).any():
            score += 10
            reasons.append("swept equal highs/lows (engineered liquidity) +10")
        if ht == s:
            score += 15
            reasons.append("HTF structure aligned +15")
        pos = r["ms_range_pos"]
        if pos == pos and ((s > 0 and pos < 0.5) or (s < 0 and pos > 0.5)):
            score += 10
            reasons.append("entry from discount/premium +10")
        zl = r["ms_demand_lo"] if s > 0 else r["ms_supply_lo"]
        if zl == zl:
            score += 5
            reasons.append("fresh supply/demand zone present +5")
        if r["atr_ratio"] == r["atr_ratio"] and 0.7 <= r["atr_ratio"] <= 1.8:
            score += 5
            reasons.append("volatility normal +5")
        t = r.close_time
        return Signal(
            model=self.name, instrument=ctx.instrument, style=style.style, direction=direction, setup="SWEEP+CHOCH",
            timeframe=style.base_tf, htf_bias=f"{style.bias_tfs[-1].value} structure {'BULL' if ht > 0 else 'BEAR' if ht < 0 else 'NEUTRAL'}",
            bbma_confirmation="n/a (pure SMC)", structure_confirmation=" ; ".join(reasons[:1]), entry=levels.entry,
            stop_loss=levels.sl, tp1=levels.tp1, tp2=levels.tp2, rr=levels.rr, confidence=float(min(score, 100)),
            grade=grade_for(min(score, 100)), created_at=t, expires_at=self._expiry(t, style), reasons=tuple(reasons),
            invalidations=(f"Close beyond sweep extreme {levels.sl:.2f}", "Opposite CHOCH on base timeframe"),
            regime=regime,
        )
