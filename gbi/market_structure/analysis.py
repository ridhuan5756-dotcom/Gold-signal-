"""SMC / market-structure engine (rules in docs/SMC_RULES.md). Causal, non-repainting.

A swing pivot at bar j (left L / right R bars) is only *known* at bar j+R, so it is only
used from bar j+R onward. All event columns at bar i depend on bars <= i only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from gbi.bbma_engine.setups import NEVER, bars_since
from gbi.config.settings import SMCConfig


def pivots(high: np.ndarray, low: np.ndarray, L: int, R: int) -> tuple[np.ndarray, np.ndarray]:
    hs, ls = pd.Series(high), pd.Series(low)
    lmax = hs.shift(1).rolling(L).max()
    rmax = hs[::-1].shift(1).rolling(R).max()[::-1]
    lmin = ls.shift(1).rolling(L).min()
    rmin = ls[::-1].shift(1).rolling(R).min()[::-1]
    ph = ((hs > lmax) & (hs >= rmax)).to_numpy()
    pl = ((ls < lmin) & (ls <= rmin)).to_numpy()
    return ph, pl


def analyze(d: pd.DataFrame, cfg: SMCConfig) -> pd.DataFrame:
    n = len(d)
    h, l, o, c = (d[k].to_numpy(dtype=float) for k in ("high", "low", "open", "close"))
    atr = d["atr"].to_numpy(dtype=float)
    L, R = cfg.pivot_left, cfg.pivot_right
    ph, pl = pivots(h, l, L, R)

    nan = np.full(n, np.nan)
    sh_p, sl_p = nan.copy(), nan.copy()
    trend = np.zeros(n)
    bos, choch = np.zeros(n), np.zeros(n)
    sweep_h, sweep_l = np.zeros(n, bool), np.zeros(n, bool)
    sweep_h_eq, sweep_l_eq = np.zeros(n, bool), np.zeros(n, bool)
    eq_h, eq_l = np.zeros(n, bool), np.zeros(n, bool)
    new_hh, new_hl, new_lh, new_ll = (np.zeros(n, bool) for _ in range(4))
    dem_lo, dem_hi, sup_lo, sup_hi = nan.copy(), nan.copy(), nan.copy(), nan.copy()
    rng_pos = nan.copy()

    last_sh = last_sl = None  # (price, idx)
    sh_broken = sl_broken = False
    sh_eq = sl_eq = False
    tr = 0
    dz = sz = None  # (lo, hi)
    for i in range(n):
        j = i - R
        if j >= 0:
            a = atr[i] if atr[i] == atr[i] else 0.0
            if ph[j]:
                if last_sh is not None:
                    sh_eq = abs(h[j] - last_sh[0]) <= cfg.eq_tol_atr * a
                    if h[j] > last_sh[0]:
                        new_hh[i] = True
                    else:
                        new_lh[i] = True
                else:
                    sh_eq = False
                eq_h[i] = sh_eq
                last_sh, sh_broken = (h[j], j), False
            if pl[j]:
                if last_sl is not None:
                    sl_eq = abs(l[j] - last_sl[0]) <= cfg.eq_tol_atr * a
                    if l[j] < last_sl[0]:
                        new_ll[i] = True
                    else:
                        new_hl[i] = True
                else:
                    sl_eq = False
                eq_l[i] = sl_eq
                last_sl, sl_broken = (l[j], j), False
        if last_sh is not None and not sh_broken and c[i] > last_sh[0]:
            if tr == -1:
                choch[i] = 1
            else:
                bos[i] = 1
            tr, sh_broken = 1, True
            if last_sl is not None:
                k = last_sl[1]
                dz = (l[k], max(o[k], c[k]))
        elif last_sl is not None and not sl_broken and c[i] < last_sl[0]:
            if tr == 1:
                choch[i] = -1
            else:
                bos[i] = -1
            tr, sl_broken = -1, True
            if last_sh is not None:
                k = last_sh[1]
                sz = (min(o[k], c[k]), h[k])
        else:
            if last_sh is not None and not sh_broken and h[i] > last_sh[0] and c[i] <= last_sh[0]:
                sweep_h[i], sweep_h_eq[i] = True, sh_eq
            if last_sl is not None and not sl_broken and l[i] < last_sl[0] and c[i] >= last_sl[0]:
                sweep_l[i], sweep_l_eq[i] = True, sl_eq
        if dz is not None and c[i] < dz[0]:
            dz = None
        if sz is not None and c[i] > sz[1]:
            sz = None
        trend[i] = tr
        if last_sh is not None:
            sh_p[i] = last_sh[0]
        if last_sl is not None:
            sl_p[i] = last_sl[0]
        if dz is not None:
            dem_lo[i], dem_hi[i] = dz
        if sz is not None:
            sup_lo[i], sup_hi[i] = sz
        if last_sh is not None and last_sl is not None and last_sh[0] > last_sl[0]:
            rng_pos[i] = (c[i] - last_sl[0]) / (last_sh[0] - last_sl[0])

    out = d.copy()
    cols = {
        "ms_swing_high": sh_p, "ms_swing_low": sl_p, "ms_trend": trend, "ms_bos": bos, "ms_choch": choch,
        "ms_sweep_high": sweep_h, "ms_sweep_low": sweep_l, "ms_sweep_high_eq": sweep_h_eq,
        "ms_sweep_low_eq": sweep_l_eq, "ms_eq_high": eq_h, "ms_eq_low": eq_l,
        "ms_hh": new_hh, "ms_hl": new_hl, "ms_lh": new_lh, "ms_ll": new_ll,
        "ms_demand_lo": dem_lo, "ms_demand_hi": dem_hi, "ms_supply_lo": sup_lo, "ms_supply_hi": sup_hi,
        "ms_range_pos": rng_pos,
    }
    for k, v in cols.items():
        out[k] = v
    out["ms_sweep_high_age"] = bars_since(sweep_h)
    out["ms_sweep_low_age"] = bars_since(sweep_l)
    out["ms_choch_up_age"] = bars_since(choch == 1)
    out["ms_choch_down_age"] = bars_since(choch == -1)
    out["ms_bos_up_age"] = bars_since(bos == 1)
    out["ms_bos_down_age"] = bars_since(bos == -1)
    return out
