"""Record-only scalping candidates J and K (M5). Rules were fixed here BEFORE any run on real data.

Nothing in this file was tuned. The numbers are conventions, not results: change one and it is a different model
(and a different forward test). Stop, target and costs are the shared rules of D, E, F, H and I (`_Candidate`):
stop beyond the last `sl_lookback` bars, 2R target measured after entry costs, one open trade per model x style.
Both models read the M5 base timeframe (SCALPING) only, inside the London + New York hours (`in_session`).

An IMPULSE bar, in direction d, is a closed bar that has all of:
    - a body of at least 1.0 x ATR in direction d;
    - a close in the outer quarter of its own range (the top quarter for a buy, the bottom for a sell);
    - a close beyond the highest high / lowest low of the 10 bars before it (a structure break).

J_MOMENTUM - the first impulse bar of a move: fires on an impulse bar when the bar before it was not an impulse in
    the same direction. Entry at that bar's close.

K_PYRAMID - the add-on entry. 3 to 12 bars after an impulse bar, price has pulled back without giving up more than
    half of the impulse bar's range (the pullback low stays above the midpoint for a buy), and the current bar is
    the first to close beyond the highest high of the pullback. Entry at that bar's close, with its own stop and
    target. This records the add-on as a trade of its own: the engine keeps one open trade per model, so it does
    not move the first trade's stop or stack positions. What it measures is whether the add-on point has an edge
    after costs; pyramiding itself (sizing and stop management) is the owner's call on the live account.
"""
from __future__ import annotations

from gbi.core import Direction, Timeframe
from gbi.signal_engine.models.session_models import _Candidate

IMPULSE_BODY_ATR = 1.0   # body, in ATR
CLOSE_LOCATION = 0.75    # close position inside the bar's own range
BREAK_BARS = 10          # structure break over the 10 bars before the impulse
MIN_GAP, MAX_GAP = 3, 12  # K: bars between the impulse and the resumption bar
MAX_RETRACE = 0.5        # K: share of the impulse bar's range the pullback may take back


def is_impulse(frame, pos: int, up: bool) -> bool:
    if pos < BREAK_BARS:
        return False
    o, h, l, c = (frame.arr(k)[pos] for k in ("open", "high", "low", "close"))
    atr = frame.arr("atr")[pos]
    rng = h - l
    if atr != atr or atr <= 0 or rng <= 0:
        return False
    if up:
        return bool((c - o) >= IMPULSE_BODY_ATR * atr and (c - l) / rng >= CLOSE_LOCATION
                    and c > frame.arr("high")[pos - BREAK_BARS:pos].max())
    return bool((o - c) >= IMPULSE_BODY_ATR * atr and (h - c) / rng >= CLOSE_LOCATION
                and c < frame.arr("low")[pos - BREAK_BARS:pos].min())


class MomentumImpulse(_Candidate):
    name, setup = "J_MOMENTUM", "M5-IMPULSE"

    def trigger(self, ctx, style, r, direction):
        if style.base_tf != Timeframe.M5:
            self.last_reject = "rule fixed for M5 only"
            return None
        if not r["in_session"]:
            return None
        up = direction is Direction.BUY
        if not is_impulse(r.frame, r.pos, up) or is_impulse(r.frame, r.pos - 1, up):
            return None
        return f"{'Bullish' if up else 'Bearish'} impulse bar: body >= {IMPULSE_BODY_ATR} ATR, broke the {BREAK_BARS}-bar extreme"


class PyramidAddOn(_Candidate):
    name, setup = "K_PYRAMID", "IMPULSE-PULLBACK-ADD"

    def trigger(self, ctx, style, r, direction):
        if style.base_tf != Timeframe.M5:
            self.last_reject = "rule fixed for M5 only"
            return None
        if not r["in_session"] or r.pos < BREAK_BARS + MIN_GAP:
            return None
        up = direction is Direction.BUY
        f = r.frame
        gap = next((k for k in range(MIN_GAP, MAX_GAP + 1) if is_impulse(f, r.pos - k, up)), None)
        if gap is None:
            return None
        i = r.pos - gap
        imp_hi, imp_lo = f.arr("high")[i], f.arr("low")[i]
        held = slice(i + 1, r.pos)                                   # the pullback bars, current bar excluded
        high, low, close = f.arr("high")[held], f.arr("low")[held], f.arr("close")[r.pos]
        if up:
            floor = imp_hi - MAX_RETRACE * (imp_hi - imp_lo)
            ok = low.min() >= floor and close > high.max()
            level = high.max()
        else:
            ceiling = imp_lo + MAX_RETRACE * (imp_hi - imp_lo)
            ok = high.max() <= ceiling and close < low.min()
            level = low.min()
        if not ok:
            return None
        return (f"Resumed {'above' if up else 'below'} the pullback extreme {level:.2f} "
                f"{gap} bars after an impulse bar, retrace within {MAX_RETRACE:.0%}")
