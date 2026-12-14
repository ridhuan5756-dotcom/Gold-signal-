"""BBMA setup detection (rules in docs/BBMA_RULES.md). Fully vectorised and causal.

Adds boolean event columns  bbma_<kind>_<buy|sell>  for kinds:
extreme, mhv, reentry, momentum, csak.  BUY rules are the exact mirror of SELL rules:
the frame is price-reflected (p -> -p, high<->low, upper<->lower) and the SELL logic reused.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from gbi.config.settings import BBMAConfig

NEVER = 10**9


def bars_since_prev(flag: np.ndarray) -> np.ndarray:
    """Distance (>=1) from each bar to the most recent True strictly before it; NEVER if none."""
    n = len(flag)
    pos = np.arange(n)
    last = np.maximum.accumulate(np.where(flag, pos, -1))
    prev_last = np.concatenate([[-1], last[:-1]])
    return np.where(prev_last >= 0, pos - prev_last, NEVER)


def bars_since(flag: np.ndarray) -> np.ndarray:
    """Distance (>=0) to the most recent True including the current bar."""
    pos = np.arange(len(flag))
    last = np.maximum.accumulate(np.where(flag, pos, -1))
    return np.where(last >= 0, pos - last, NEVER)


def _mirror(d: pd.DataFrame) -> pd.DataFrame:
    m = pd.DataFrame(index=d.index)
    m["open"], m["close"] = -d["open"], -d["close"]
    m["high"], m["low"] = -d["low"], -d["high"]
    m["bb_up"], m["bb_lo"], m["bb_mid"] = -d["bb_lo"], -d["bb_up"], -d["bb_mid"]
    m["ma5h"], m["ma5l"] = -d["ma5l"], -d["ma5h"]
    m["ma10h"], m["ma10l"] = -d["ma10l"], -d["ma10h"]
    m["atr"] = d["atr"]
    return m


def _sell_events(d: pd.DataFrame, cfg: BBMAConfig) -> dict[str, np.ndarray]:
    atr = d["atr"].to_numpy()
    tol = cfg.touch_tol_atr * atr
    up, mid = d["bb_up"].to_numpy(), d["bb_mid"].to_numpy()
    hi, lo, op, cl = (d[c].to_numpy() for c in ("high", "low", "open", "close"))
    ma5h, ma10h = d["ma5h"].to_numpy(), d["ma10h"].to_numpy()
    ma5l, ma10l = d["ma5l"].to_numpy(), d["ma10l"].to_numpy()
    # zero-width bands (flat/illiquid data) carry no information -> never a setup
    valid = ~np.isnan(up) & ~np.isnan(ma10h) & ~np.isnan(atr) & (up - mid > 0)

    # EXTREME (sell): MA5-high closes outside the upper band (optionally MA10-high too).
    ext = ma5h > up
    if cfg.extreme_require_ma10:
        ext &= ma10h > up
    ext &= valid
    ext_edge = ext & ~np.concatenate([[False], ext[:-1]])

    # MHV (sell): within mhv_window bars after an extreme, price re-tests the upper band but
    # fails to re-extreme: MA5-high back inside band, bearish rejection candle, no new high.
    prior_max = pd.Series(hi).shift(1).rolling(cfg.mhv_window).max().to_numpy()
    ext_d = bars_since_prev(ext)
    mhv = (ext_d <= cfg.mhv_window) & ~ext & (hi >= up - tol) & (cl < up) & (cl < op) & (hi <= prior_max) & valid

    # REENTRY (sell): after an origin (extreme/mhv) price closed below mid-BB, then retests mid-BB
    # from below and is rejected (close back below mid, bearish candle). Rising edge only.
    origin_d = bars_since_prev(ext | mhv)
    below_d = bars_since_prev(cl < mid)
    re = (origin_d <= cfg.reentry_window) & (below_d < origin_d) & (hi >= mid - tol) & (cl < mid) & (cl < op) & valid
    re_edge = re & ~np.concatenate([[False], re[:-1]])

    # MOMENTUM (sell): first close through mid-BB and under MA5/MA10 lows with a real body.
    prev_cl, prev_mid = np.concatenate([[np.nan], cl[:-1]]), np.concatenate([[np.nan], mid[:-1]])
    mom = (cl < mid) & (prev_cl >= prev_mid) & (cl < ma5l) & (cl < ma10l) & ((op - cl) >= cfg.momentum_body_atr * atr) & valid

    # CSAK alert (unverified variant): a candle closing outside the upper band (warns against sells).
    csak = (cl > up) & valid
    return {"extreme": ext_edge, "mhv": mhv, "reentry": re_edge, "momentum": mom, "csak": csak}


def detect_setups(d: pd.DataFrame, cfg: BBMAConfig) -> pd.DataFrame:
    out = d.copy()
    sell = _sell_events(d, cfg)
    buy = _sell_events(_mirror(d), cfg)
    for kind in sell:
        out[f"bbma_{kind}_sell"] = sell[kind]
        out[f"bbma_{kind}_buy"] = buy[kind]
    return out


SETUP_PRIORITY = ("reentry", "mhv", "momentum", "extreme")
