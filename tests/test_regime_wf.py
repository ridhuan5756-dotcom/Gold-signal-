import pandas as pd
import pytest

from gbi.core import Style, Timeframe
from gbi.research_engine.regime_wf import REGIMES, drop_overlaps, regime_walk_forward, render_markdown

GRID = {"bbma.mhv_window": [6, 10], "levels.sl_atr_buffer": [0.15, 0.25]}
T = pd.Timestamp("2026-01-01", tz="UTC")


def test_drop_overlaps_keeps_earliest_and_non_overlapping():
    h = pd.Timedelta(hours=1)
    df = pd.DataFrame({"entry_time": [T, T + h, T + 3 * h, T + 2 * h], "exit_time": [T + 2 * h, T + 4 * h, T + 5 * h, T + 3 * h], "r": [1, 2, 3, 4]})
    out = drop_overlaps(df)
    assert list(out["r"]) == [1, 4, 3]  # T..2h kept; T+1h overlaps -> dropped; T+2h..3h kept; T+3h..5h kept
    assert drop_overlaps(pd.DataFrame()).empty


def test_regime_wf_structure_and_no_overlap(raw, cfg):
    r = regime_walk_forward(raw, cfg, "A_BBMA", Style.INTRADAY, GRID, pd.Timedelta(days=12), pd.Timedelta(days=6), None,
                            min_train_trades=2, min_regime_trades=2)
    assert set(r.series) == {"defaults", "global", "regime"} and r.windows
    for w in r.windows:
        assert set(w.by_regime) == set(REGIMES)
    reg = r.series["regime"]
    if len(reg):
        assert set(reg["regime"]) <= set(REGIMES)
        assert (reg["entry_time"].iloc[1:].to_numpy() >= reg["exit_time"].iloc[:-1].to_numpy()).all()  # one position at a time
    assert r.verdict.split()[0] in {"INSUFFICIENT", "NO", "POSITIVE", "REGIME-CONDITIONAL", "EDGE"}
    md = render_markdown(r, "test", True)
    assert "Regime-conditional" in md and "SYNTHETIC" in md and "Fallbacks to defaults" in md


def test_regime_choices_never_depend_on_future_data(raw, cfg):
    start = raw[Timeframe.M15].index[0]
    train, test = pd.Timedelta(days=12), pd.Timedelta(days=6)
    kw = dict(train=train, test=test, step=test, min_train_trades=2, min_regime_trades=2)
    full = regime_walk_forward(raw, cfg, "A_BBMA", Style.INTRADAY, GRID, **kw)
    cut = start + train + 2 * test
    part = regime_walk_forward({tf: d[d.index + tf.delta <= cut] for tf, d in raw.items()}, cfg, "A_BBMA", Style.INTRADAY, GRID, **kw)
    assert len(part.windows) == 2 < len(full.windows)
    for a, b in zip(full.windows[:2], part.windows):
        assert a.global_chosen == b.global_chosen
        for reg in REGIMES:
            assert (a.by_regime[reg].chosen, a.by_regime[reg].train_n, a.by_regime[reg].test_n) == \
                   (b.by_regime[reg].chosen, b.by_regime[reg].train_n, b.by_regime[reg].test_n)
