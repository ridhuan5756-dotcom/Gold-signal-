"""Session and previous-day levels. Causal: a level is only visible after the period it summarises has ended."""
from __future__ import annotations

import pandas as pd

ASIA_END_HOUR = 8      # London local time: Asian range = 00:00-08:00
SESSION_END_HOUR = 21  # London local time: signals allowed 08:00-21:00 (London + New York)


def _first_per_day(flag: pd.Series, day) -> pd.Series:
    return flag & (flag.astype(int).groupby(day).cumsum() == 1)


def add_session_columns(d: pd.DataFrame) -> pd.DataFrame:
    """Add in_session, asia_hi/lo, pdh/pdl and the first breakout / sweep of each day."""
    d = d.copy()
    if len(d) < 2:
        base = pd.Timedelta(minutes=5)
    else:
        base = d.index.to_series().diff().median()
    london = d.index.tz_convert("Europe/London")
    ldn_day = london.date
    in_session = pd.Series((london.hour >= ASIA_END_HOUR) & (london.hour < SESSION_END_HOUR), index=d.index)
    d["in_session"] = in_session

    asian = london.hour < ASIA_END_HOUR
    g = d[asian].groupby(ldn_day[asian])
    enough = g.size() >= 0.5 * (pd.Timedelta(hours=ASIA_END_HOUR) / base)
    for col, src, how in (("asia_hi", "high", "max"), ("asia_lo", "low", "min")):
        level = getattr(g[src], how)().where(enough)
        d[col] = pd.Series(ldn_day, index=d.index).map(level).astype(float).where(in_session)

    # trading day as brokers count it: it rolls at 17:00 New York
    ny = d.index.tz_convert("America/New_York") + pd.Timedelta(hours=7)
    g = d.groupby(ny.date)
    enough = g.size() >= 0.5 * (pd.Timedelta(hours=23) / base)
    for col, src, how in (("pdh", "high", "max"), ("pdl", "low", "min")):
        level = getattr(g[src], how)().where(enough).shift(1)
        d[col] = pd.Series(ny.date, index=d.index).map(level).astype(float)

    c, o = d["close"], d["open"]
    d["asia_break_up"] = _first_per_day(in_session & (c > d["asia_hi"]), ldn_day)
    d["asia_break_down"] = _first_per_day(in_session & (c < d["asia_lo"]), ldn_day)
    d["sweep_pdl"] = _first_per_day(in_session & (d["low"] < d["pdl"]) & (c > d["pdl"]) & (o >= d["pdl"]), ldn_day)
    d["sweep_pdh"] = _first_per_day(in_session & (d["high"] > d["pdh"]) & (c < d["pdh"]) & (o <= d["pdh"]), ldn_day)
    return d
