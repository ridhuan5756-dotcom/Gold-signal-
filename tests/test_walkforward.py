import numpy as np
import pandas as pd
import pytest

from gbi.core import Style, Timeframe
from gbi.research_engine.walkforward import apply_params, score_trades, select_best, walk_forward_optimise

GRID = {"bbma.mhv_window": [6, 10], "levels.sl_atr_buffer": [0.15, 0.25]}


def test_apply_params_copies_and_validates(cfg):
    a = apply_params(cfg, {"bbma.mhv_window": 3})
    assert a.bbma.mhv_window == 3 and cfg.bbma.mhv_window == 10
    with pytest.raises(ValueError):
        apply_params(cfg, {"bbma.nope": 1})


def test_score_penalises_small_samples_and_floors():
    assert score_trades(np.ones(3), 10) == float("-inf")
    big = np.tile([1.0, -0.5], 50)
    small = np.array([1.0, -0.5] * 6)
    assert score_trades(big, 10) > score_trades(small, 10)  # same mean, more evidence wins


def test_select_best_falls_back_to_defaults_when_thin():
    r = {(1,): np.array([2.0, 2.0]), (2,): np.array([1.0])}
    assert select_best(r, 10, (2,)) == ((2,), float("-inf"), True)
    r2 = {(1,): np.tile([1.0, -0.2], 20), (2,): np.tile([0.1, -0.2], 20)}
    assert select_best(r2, 10, (2,))[0] == (1,)


def test_walk_forward_chosen_params_never_depend_on_future_data(raw, cfg):
    """Truncating all data right after window 2's test span must not change windows 1-2 (selection or results)."""
    start = raw[Timeframe.M15].index[0]
    train, test = pd.Timedelta(days=12), pd.Timedelta(days=6)
    full = walk_forward_optimise(raw, cfg, "A_BBMA", Style.INTRADAY, GRID, train, test, test, min_train_trades=1)
    cut = start + train + 2 * test
    part_raw = {tf: df[df.index + tf.delta <= cut] for tf, df in raw.items()}
    part = walk_forward_optimise(part_raw, cfg, "A_BBMA", Style.INTRADAY, GRID, train, test, test, min_train_trades=1)
    assert len(part.windows) == 2 and len(full.windows) > 2
    for a, b in zip(full.windows[:2], part.windows):
        assert a.chosen == b.chosen
        assert (a.train_n, a.test_n) == (b.train_n, b.test_n)
        assert a.test_exp_r == b.test_exp_r or (a.test_exp_r != a.test_exp_r and b.test_exp_r != b.test_exp_r)


def test_walk_forward_test_spans_disjoint_and_trades_inside_them(raw, cfg):
    r = walk_forward_optimise(raw, cfg, "C_SMC", Style.INTRADAY, GRID, pd.Timedelta(days=12), pd.Timedelta(days=6), None, min_train_trades=1)
    for w, nxt in zip(r.windows, r.windows[1:]):
        assert w.test[1] <= nxt.test[0] + pd.Timedelta(seconds=1)
        assert w.train[1] == w.test[0]
    if len(r.oos_trades):
        t = r.oos_trades
        assert t["entry_time"].is_monotonic_increasing
        assert t["entry_time"].min() >= r.windows[0].test[0] and t["exit_time"].max() <= r.windows[-1].test[1]
    assert r.verdict.startswith(("INSUFFICIENT", "NO EDGE", "POSITIVE", "WF EDGE"))
