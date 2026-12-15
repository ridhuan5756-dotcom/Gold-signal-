"""BBMA "oa_sop" events: the published Oma Ally SOP rules (docs/BBMA_RULES.md, profile oa_sop).

Every comparison against a Bollinger band or an MA line uses the CLOSE (or, for the extreme, the MA itself):
a wick through a line never counts. All events use closed candles only.

Rules are written for SELL; BUY is the identical code on the price-mirrored frame. Adds columns
oa_<name>_<buy|sell> (events / states) and oa_stop_<buy|sell> (price a reverse_candle stop sits beyond),
plus oa_flat (band too narrow to mean anything).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from gbi.bbma_engine.setups import _mirror
from gbi.config.settings import BBMAConfig

# events and states, per direction
NAMES = ("extreme", "magic_extreme", "reverse", "retest", "csa", "csak", "csm", "mhv", "zzl", "reentry_zone",
         "extreme_entry", "mhv_entry", "reentry_entry", "reentry_full", "reentry_midbb", "momentum_entry")


def _rising(x: np.ndarray) -> np.ndarray:
    return x & ~np.concatenate([[False], x[:-1]])


def _first_since(x: np.ndarray, reset: np.ndarray) -> np.ndarray:
    """x the first time it happens since `reset` last did: the first candle of a swing, not every re-cross."""
    out = np.zeros(len(x), bool)
    armed = True
    for i in range(len(x)):
        if reset[i]:
            armed = True
        elif x[i] and armed:
            out[i], armed = True, False
    return out


def _simple(m: pd.DataFrame, cfg: BBMAConfig) -> dict[str, np.ndarray]:
    """Events that depend on one candle (and its predecessor)."""
    cl, up, lo, mid = (m[c].to_numpy() for c in ("close", "bb_up", "bb_lo", "bb_mid"))
    ma5h, ma10h, ma5l, ma10l, ema = (m[c].to_numpy() for c in ("ma5h", "ma10h", "ma5l", "ma10l", "ma50"))
    valid = ~np.isnan(up) & ~np.isnan(ma10h) & ~np.isnan(ema) & (up > mid)
    past_mas = (cl < ma5l) & (cl < ma10l) & valid
    back = (cl > np.maximum(ma5h, ma10h)) & valid  # closed through MA5/MA10 the other way
    return {
        "extreme": (ma5h > up) & valid,
        "magic_extreme": (ma5h > up) & (ma10h > up) & valid,
        "csa": _first_since(past_mas, back),           # direction candle: first close past MA5 and MA10
        # Candlestick Arah Kukuh: the first candle that also closes past mid-BB
        "csak": _first_since(past_mas & (cl < mid), back | ((cl > mid) & valid)),
        "csm": (cl < lo) & valid,                      # momentum candle: close outside the band
        "zzl": (cl < ema) & (np.maximum(ma5h, ma10h) < mid) & (np.maximum(ma5l, ma10l) < mid) & (mid < ema) &
               (cl <= np.maximum(ma5h, ma10h)) & valid,
        "valid": valid,
    }


def _sell(m: pd.DataFrame, cfg: BBMAConfig, min_pullback: int, flat: np.ndarray, expanding: np.ndarray) -> dict:
    o = cfg.oa
    e = _simple(m, cfg)
    op, hi, cl, up, mid, atr = (m[c].to_numpy() for c in ("open", "high", "close", "bb_up", "bb_mid", "atr"))
    ma5h, ma10h = m["ma5h"].to_numpy(), m["ma10h"].to_numpy()
    top_ma, low_ma = np.maximum(ma5h, ma10h), np.minimum(ma5h, ma10h)
    against = (cl > up) & e["valid"]  # momentum still pushing the other way
    n = len(m)
    out = {k: np.zeros(n, bool) for k in NAMES}
    out.update({k: e[k] for k in ("extreme", "magic_extreme", "csa", "csak", "csm", "zzl")})
    stop = np.full(n, np.nan)

    # --- Extreme -> reverse -> retest, then MHV (new push without a close outside) -> reverse -> retest
    last_ext = -10**9
    ext_rev = None          # (index, close, high) of the reverse candle awaiting its retest
    ext_used = False        # one Extreme entry per run of extreme bars
    first_reverse = None    # (index, close) of the first reverse candle since the extreme
    moved_away = False      # a later close went beyond that reverse candle: what follows is a NEW push
    push = None             # index of the new push candle
    mhv_rev = None          # (index, close, high)
    csa_seen = None         # CSA after the MHV reverse (mhv_require_csa)
    # --- Reentry
    last_csak = last_csm = -10**9
    broken_at = -10**9      # last close through MA5/MA10
    low_close, low_at = np.inf, -1
    first_zone = None       # first candle of this pullback that reached the zone
    taken = False           # one reentry per pullback
    full_available = False  # the first reentry after a CSAK / CSM

    for i in range(n):
        if not e["valid"][i]:
            continue
        # ---------------- extreme / MHV
        if e["extreme"][i]:
            if not (i > 0 and e["extreme"][i - 1]):
                ext_used, first_reverse, push, mhv_rev, csa_seen, moved_away = False, None, None, None, None, False
            last_ext = i
        if against[i]:  # a close outside the band cancels whatever was waiting
            ext_rev, push, mhv_rev, csa_seen, first_reverse, moved_away = None, None, None, None, None, False
        else:
            bear = cl[i] < op[i]
            # retest of an earlier reverse candle: close back into its body or above, never outside the band
            if ext_rev and 0 < i - ext_rev[0] <= o.retest_window and cl[i] > ext_rev[1]:
                out["retest"][i] = True
                if not ext_used:
                    out["extreme_entry"][i] = True
                    stop[i] = max(ext_rev[2], hi[i])
                    ext_used = True
                ext_rev = None
            if mhv_rev and 0 < i - mhv_rev[0] <= o.retest_window:
                ready = not o.mhv_require_csa or (csa_seen is not None and i > csa_seen[0])
                level = csa_seen[1] if o.mhv_require_csa and csa_seen else mhv_rev[1]
                if ready and cl[i] > level:
                    out["retest"][i] = out["mhv_entry"][i] = True
                    stop[i] = max(mhv_rev[2], hi[i])
                    mhv_rev = None
            if (mhv_rev and o.mhv_require_csa and csa_seen is None and 0 < i - mhv_rev[0] <= cfg.mhv_window
                    and e["csa"][i]):
                csa_seen = (i, cl[i])
                mhv_rev = (i, mhv_rev[1], mhv_rev[2])  # the retest window now runs from the CSA
            # reverse candle shortly after the extreme
            if bear and i - last_ext <= o.reverse_window and first_reverse is None:
                out["reverse"][i] = True
                ext_rev, first_reverse = (i, cl[i], hi[i]), (i, cl[i])
            elif first_reverse is not None and i > first_reverse[0] and i - last_ext <= cfg.mhv_window:
                if push is None:
                    if moved_away and cl[i] > op[i] and cl[i] >= mid[i] + o.mhv_push_frac * (up[i] - mid[i]):
                        push = i
                    elif cl[i] < first_reverse[1]:
                        moved_away = True
                elif bear and cl[i] < cl[push]:
                    out["reverse"][i] = out["mhv"][i] = True
                    mhv_rev, push = (i, cl[i], max(hi[push], hi[i])), None

        # ---------------- reentry (trend side, after CSAK and/or CSM)
        if cl[i] > top_ma[i]:
            broken_at, first_zone, taken = i, None, False
        if e["csak"][i]:
            last_csak, full_available, low_close, first_zone, taken = i, True, np.inf, None, False
        if e["csm"][i]:
            if i - last_csm > cfg.reentry_window or broken_at > last_csm:
                full_available = True
            last_csm = i
        have_csak = i - last_csak <= cfg.reentry_window and last_csak > broken_at
        have_csm = i - last_csm <= cfg.reentry_window and last_csm > broken_at
        ok = {"csak": have_csak, "csm": have_csm, "either": have_csak or have_csm,
              "both": have_csak and have_csm}[o.reentry_prereq]
        if not ok:
            low_close, first_zone, taken = np.inf, None, False
            continue
        if cl[i] < low_close:  # the trend made a new low: a new pullback starts from here
            low_close, low_at, first_zone, taken = cl[i], i, None, False
            continue
        tol = o.confluence_tol_atr * atr[i]
        in_mas = low_ma[i] <= cl[i] <= top_ma[i]
        near_mid = low_ma[i] - tol <= mid[i] <= top_ma[i] + tol
        if o.reentry_zone == "midbb_only":
            zone = abs(cl[i] - mid[i]) <= tol and cl[i] <= top_ma[i]
        else:
            zone = in_mas and (o.reentry_zone == "ma5_ma10" or near_mid)
        zone = zone and i - low_at >= min_pullback and not flat[i]
        out["reentry_zone"][i] = zone
        if taken:
            continue
        fire = False
        if o.reentry_entry_candle == "first_retest":
            fire = zone
        elif first_zone is not None and i == first_zone + 1:
            fire = cl[i] <= top_ma[i] and not flat[i]  # the second candle: still not through
        if fire and (not o.reentry_only_in_zzl or e["zzl"][i]):
            out["reentry_entry"][i] = True
            out["reentry_full"][i] = full_available
            out["reentry_midbb"][i] = near_mid
            stop[i] = hi[i]
            taken, full_available = True, False
        first_zone = i if zone else None

    entry = _rising(e["csm"]) & (expanding | (not o.momentum_needs_expansion)) & ~flat
    out["momentum_entry"] = entry
    stop = np.where(np.isnan(stop) & entry, hi, stop)
    out["stop"] = stop
    return out


def detect_oa(d: pd.DataFrame, cfg: BBMAConfig) -> pd.DataFrame:
    """Return `d` plus the oa_* columns. Needs compute_indicators() output."""
    o = cfg.oa
    width = (d["bb_up"] - d["bb_lo"]).to_numpy()
    flat = width < o.flat_band_atr * d["atr"].to_numpy()
    expanding = width > np.concatenate([np.full(o.expansion_bars, np.nan), width[:-o.expansion_bars]])[:len(width)]
    spacing = d.index.to_series().diff().median() if len(d) > 1 else pd.Timedelta(minutes=5)
    min_pullback = o.reentry_min_pullback_htf if spacing >= pd.Timedelta(days=1) else o.reentry_min_pullback

    mirrored = _mirror(d)
    mirrored["ma50"] = -d["ma50"]
    sell = _sell(d, cfg, min_pullback, flat, expanding)
    buy = _sell(mirrored, cfg, min_pullback, flat, expanding)
    new = {f"oa_{k}_sell": sell[k] for k in NAMES}
    new.update({f"oa_{k}_buy": buy[k] for k in NAMES})
    new["oa_stop_sell"] = sell["stop"]
    new["oa_stop_buy"] = -buy["stop"]
    new["oa_flat"] = flat
    return pd.concat([d, pd.DataFrame(new, index=d.index)], axis=1)
