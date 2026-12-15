"""Record-only candidates H and I. Rules were fixed here, from the sources named below, BEFORE any run on real data.

Nothing in this file was tuned. The numbers are conventions, not results: change one and it is a different model
(and a different forward test). Stop, target and costs are the shared rules of D, E and F (`_Candidate`):
stop beyond the last `sl_lookback` bars, 2R target measured after entry costs, one open trade per model x style.
Both models are tested on the M15 base timeframe (INTRADAY) only and return nothing on other timeframes.

H_DONCHIAN - Donchian channel breakout. Source: the classic Donchian / turtle rule, 20 bars; the practitioner test
    behind docs/INDICATOR_RESEARCH.md used M15. Fires on the FIRST close beyond the highest high / lowest low of the
    previous 20 bars (a close already beyond the channel on the bar before does not fire again). London + New York
    hours only (`in_session`, 08:00-21:00 London time), as for D, E, F.

I_LDN_NY - London range continuation into New York. Source: the descriptive study in docs/INDICATOR_RESEARCH.md
    (New York tends to extend London's range). London range = high / low of the M15 bars that OPEN from 08:00 up to
    but not including 13:00 London time (needs at least 10 of the 20 bars). Fires on the first close beyond that
    range among bars that open from 13:00 up to but not including 18:00 London time; once per day, either side.
    London clock, so summer time is handled.
"""
from __future__ import annotations

import numpy as np

from gbi.core import Direction, Timeframe
from gbi.signal_engine.models.session_models import _Candidate

DONCHIAN_BARS = 20
LONDON_OPEN, LONDON_END, NY_END = 8, 13, 18   # London local hours (bar open times)
MIN_RANGE_BARS = 10                            # of the 20 M15 bars between 08:00 and 13:00
LOOKBACK_BARS = 48                             # 12 h of M15 bars: covers 08:00 from any bar up to 18:00


class DonchianBreakout(_Candidate):
    name, setup = "H_DONCHIAN", "DONCHIAN-20"

    def trigger(self, ctx, style, r, direction):
        if style.base_tf != Timeframe.M15:
            self.last_reject = "rule fixed for M15 only"
            return None
        n = DONCHIAN_BARS
        if r.pos < n + 1 or not r["in_session"]:
            return None
        up = direction is Direction.BUY
        edge = r.window("high" if up else "low", n + 2)
        close = r.window("close", 2)
        if up:
            level, prior = edge[-n - 1:-1].max(), edge[-n - 2:-2].max()   # channel now / on the previous bar
            fresh = close[-1] > level and close[-2] <= prior
        else:
            level, prior = edge[-n - 1:-1].min(), edge[-n - 2:-2].min()
            fresh = close[-1] < level and close[-2] >= prior
        if not fresh:
            return None
        return f"Closed {'above' if up else 'below'} the {n}-bar Donchian {'high' if up else 'low'} {level:.2f}"


class LondonNYContinuation(_Candidate):
    name, setup = "I_LDN_NY", "LDN-NY-CONTINUATION"

    def trigger(self, ctx, style, r, direction):
        if style.base_tf != Timeframe.M15:
            self.last_reject = "rule fixed for M15 only"
            return None
        lo_pos = max(0, r.pos - LOOKBACK_BARS + 1)
        idx = r.frame.df.index[lo_pos:r.pos + 1].tz_convert("Europe/London")
        hour = np.asarray(idx.hour)
        if not LONDON_END <= hour[-1] < NY_END:
            return None
        today = np.asarray(idx.date) == idx[-1].date()
        in_range = today & (hour >= LONDON_OPEN) & (hour < LONDON_END)
        if in_range.sum() < MIN_RANGE_BARS:
            return None
        high = r.frame.arr("high")[lo_pos:r.pos + 1]
        low = r.frame.arr("low")[lo_pos:r.pos + 1]
        close = r.frame.arr("close")[lo_pos:r.pos + 1]
        top, bottom = high[in_range].max(), low[in_range].min()
        ny_before = today & (hour >= LONDON_END)
        ny_before[-1] = False                     # bars of the New York window before this one
        if ((close[ny_before] > top) | (close[ny_before] < bottom)).any():
            return None                           # the day's one breakout already happened
        up = direction is Direction.BUY
        if not (close[-1] > top if up else close[-1] < bottom):
            return None
        return (f"First close of the New York window {'above' if up else 'below'} the London range "
                f"{bottom:.2f}-{top:.2f}")
