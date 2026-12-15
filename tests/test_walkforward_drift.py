import numpy as np
import pandas as pd

from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.monitoring.drift import drift_lines
from gbi.research_engine.walkforward import render, walk_forward_optimise

T = pd.Timestamp("2026-12-15 14:00", tz="UTC")


def test_walk_forward_chooses_on_past_and_scores_on_future(raw, cfg):
    grid = {("levels", "sl_lookback"): [3, 10]}
    w = walk_forward_optimise(raw, cfg, "D_ASIA", Style.SCALPING, grid, min_train=1)
    assert len(w.windows) >= 3 and len(w.optimised) == sum(x["n"] for x in w.windows)
    assert cfg.levels.sl_lookback == 5  # configuration untouched
    assert "Nothing is applied" in render(w)


def seed(db, n, r):
    for i in range(n):
        t = T + pd.Timedelta(minutes=5 * i)
        s = Signal("C_SMC", "XAUUSD", Style.SCALPING, Direction.BUY, "X", Timeframe.M5, "x", "x", "x", 100, 99, 101, 102,
                   2.0, 60, grade_for(60), t, t)
        db.insert_signal(s)
        db.record_outcome(s.signal_id, "SL", r, t, False)


def test_drift_warns_only_with_enough_bad_live_trades():
    baseline = [{"r": float(x)} for x in np.tile([2.0, -1.0], 100)]
    for n, r, expected in ((5, -1.0, "terlalu awal"), (40, -1.0, "AMARAN"), (40, 0.5, "selari")):
        db = Database()
        db.save_backtest("C_SMC", "SCALPING", "t", {}, {}, baseline)
        seed(db, n, r)
        assert expected in drift_lines(db)[0]
    assert drift_lines(Database()) == []
