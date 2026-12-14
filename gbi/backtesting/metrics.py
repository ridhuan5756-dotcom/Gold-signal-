"""Performance statistics. All values in R-multiples (1R = initial risk)."""
from __future__ import annotations

import math
from typing import Iterable

import numpy as np
import pandas as pd


def trades_df(trades: Iterable) -> pd.DataFrame:
    rows = [t.to_dict() if hasattr(t, "to_dict") else t for t in trades]
    return pd.DataFrame(rows)


def _streaks(r: np.ndarray) -> tuple[int, int]:
    mw = ml = cw = cl = 0
    for x in r:
        if x > 0:
            cw, cl = cw + 1, 0
        elif x < 0:
            cl, cw = cl + 1, 0
        else:
            cw = cl = 0
        mw, ml = max(mw, cw), max(ml, cl)
    return mw, ml


def compute_metrics(df: pd.DataFrame) -> dict:
    n = len(df)
    if n == 0:
        return {"trades": 0}
    r = df["r"].to_numpy(dtype=float)
    wins, losses = r[r > 0], r[r < 0]
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0], eq])) - np.concatenate([[0], eq])))
    mw, ml = _streaks(r)
    gp, gl = wins.sum(), -losses.sum()
    hold = df["bars_held"].mean() if "bars_held" in df else float("nan")
    return {
        "trades": n, "win_rate": float((r > 0).mean()), "profit_factor": float(gp / gl) if gl > 0 else float("inf") if gp > 0 else 0.0,
        "expectancy_r": float(r.mean()), "total_r": float(r.sum()), "max_drawdown_r": dd,
        "avg_rr_planned": float(df["rr_planned"].mean()) if "rr_planned" in df else float("nan"),
        "avg_win_r": float(wins.mean()) if len(wins) else 0.0, "avg_loss_r": float(losses.mean()) if len(losses) else 0.0,
        "avg_bars_held": float(hold), "max_consec_wins": mw, "max_consec_losses": ml,
        "tp1_hit_rate": float(df["tp1_hit"].mean()) if "tp1_hit" in df else float("nan"),
    }


def bootstrap_expectancy(r: np.ndarray, n_boot: int = 5000, seed: int = 42, alpha: float = 0.05) -> dict:
    """Percentile CI for mean R and one-sided p-value for H0: mean R <= 0 (centred bootstrap)."""
    r = np.asarray(r, dtype=float)
    if len(r) < 2:
        return {"mean": float(r.mean()) if len(r) else float("nan"), "lo": float("nan"), "hi": float("nan"), "p_value": 1.0}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(r), size=(n_boot, len(r)))
    means = r[idx].mean(axis=1)
    centred = means - r.mean()
    p = float((centred >= r.mean()).mean()) if r.mean() > 0 else 1.0
    return {"mean": float(r.mean()), "lo": float(np.quantile(means, alpha / 2)),
            "hi": float(np.quantile(means, 1 - alpha / 2)), "p_value": max(p, 1.0 / n_boot)}


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    rows = []
    for key, g in df.groupby(by):
        m = compute_metrics(g)
        rows.append({by: key, "trades": m["trades"], "win_rate": m["win_rate"], "profit_factor": m["profit_factor"],
                     "expectancy_r": m["expectancy_r"], "total_r": m["total_r"]})
    return pd.DataFrame(rows).sort_values("expectancy_r", ascending=False)
