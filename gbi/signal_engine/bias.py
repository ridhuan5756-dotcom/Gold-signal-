"""Higher-timeframe bias from MA50 side + mid-BB slope (BBMA 'direction')."""
from __future__ import annotations

from gbi.core import Direction, Timeframe
from gbi.signal_engine.context import MarketContext


def tf_bias(ctx: MarketContext, tf: Timeframe) -> int:
    r = ctx.at(tf)
    if r is None:
        return 0
    c, ma50, slope = r["close"], r["ma50"], r["bb_mid_slope"]
    if ma50 != ma50 or slope != slope:
        return 0
    if c > ma50 and slope > 0:
        return 1
    if c < ma50 and slope < 0:
        return -1
    return 0


def bias_report(ctx: MarketContext, tfs: list[Timeframe], direction: Direction) -> tuple[bool, int, str]:
    """(ok, n_aligned, text). ok = no bias TF opposes AND at least one is aligned."""
    parts, aligned, opposed = [], 0, 0
    for tf in tfs:
        b = tf_bias(ctx, tf)
        parts.append(f"{tf.value}:{'BULL' if b > 0 else 'BEAR' if b < 0 else 'NEUTRAL'}")
        if b == direction.sign:
            aligned += 1
        elif b == -direction.sign:
            opposed += 1
    return (opposed == 0 and aligned >= 1), aligned, " / ".join(parts)
