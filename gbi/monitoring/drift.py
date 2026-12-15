"""Is live performance consistent with what the backtest promised?"""
from __future__ import annotations

import numpy as np

from gbi.database.db import Database

MIN_LIVE = 20  # fewer closed trades than this cannot show anything


def drift_lines(db: Database, n_boot: int = 4000, seed: int = 42) -> list[str]:
    """One line per model x style with closed live trades, judged against the latest saved backtest."""
    live = db.outcomes_df()
    if live.empty:
        return []
    rng = np.random.default_rng(seed)
    out = []
    for (model, style), g in live.groupby(["model", "style"]):
        r = g["r_multiple"].to_numpy(dtype=float)
        name = f"{model} {style}: live {r.mean():+.2f}R (n={len(r)})"
        past = np.array(db.latest_backtest_r(model, style), float)
        if past.size < MIN_LIVE:
            out.append(f"{name} - tiada backtest untuk dibandingkan")
        elif len(r) < MIN_LIVE:
            out.append(f"{name}, backtest {past.mean():+.2f}R - terlalu awal (perlu {MIN_LIVE} trade)")
        else:
            means = past[rng.integers(0, past.size, (n_boot, len(r)))].mean(axis=1)
            worse = float((means <= r.mean()).mean()) < 0.05
            verdict = "AMARAN: lebih teruk daripada backtest" if worse else "selari dengan backtest"
            out.append(f"{name}, backtest {past.mean():+.2f}R - {verdict}")
    return out
