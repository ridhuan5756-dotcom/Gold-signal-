import dataclasses

import numpy as np
import pandas as pd
import pytest

from gbi.backtesting.engine import run_backtest
from gbi.backtesting.metrics import trades_df
from gbi.config.settings import CostConfig, load_config
from gbi.core import Direction, Style, Timeframe
from gbi.data.sources import CSVSource, resample_ohlcv, synthetic_spread
from gbi.research_engine.compare import run_comparison
from gbi.research_engine.report import render_markdown
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.lifecycle import TradeState, advance, fill_entry
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames


def with_spread(raw, series):
    out = {tf: d for tf, d in raw.items()}
    m5 = raw[Timeframe.M5].copy()
    m5["spread"] = series(len(m5))
    out[Timeframe.M5] = m5
    return out


def bt(raw, cfg, model="A_BBMA", style=Style.SCALPING):
    return trades_df(run_backtest(build_strategy(model, cfg), resolve_style(cfg, style), prepare_frames(raw, cfg), cfg))


def test_constant_bar_spread_equals_fixed_spread(raw, cfg):
    fixed = bt(raw, cfg)
    barred = bt(with_spread(raw, lambda n: np.full(n, cfg.costs.spread)), cfg)
    pd.testing.assert_frame_equal(fixed.drop(columns="spread_entry"), barred.drop(columns="spread_entry"))
    assert (barred["spread_entry"] == cfg.costs.spread).all()


def test_wide_spread_bars_are_blocked_by_risk_filter(raw, cfg):
    base = bt(raw, cfg)
    wide = bt(with_spread(raw, lambda n: np.full(n, 1.5)), cfg)  # always > max_spread 0.60
    assert len(base) > 0 and wide.empty


def test_spikes_reduce_trade_count_and_fills_use_that_bars_spread(raw, cfg):
    spiky = with_spread(raw, lambda n: synthetic_spread(pd.DataFrame(index=range(n)), 3, 0.25, 0.05)["spread"].to_numpy())
    t = bt(spiky, cfg)
    assert len(t) > 0 and t["spread_entry"].max() <= cfg.risk.max_spread  # nothing entered through a spike
    assert t["spread_entry"].nunique() > 1


def test_nan_spread_falls_back_to_constant(raw, cfg):
    t = bt(with_spread(raw, lambda n: np.full(n, np.nan)), cfg)
    assert len(t) > 0 and (t["spread_entry"] == cfg.costs.spread).all()


def test_use_bar_spread_false_ignores_column(raw, cfg):
    c2 = dataclasses.replace(cfg, costs=dataclasses.replace(cfg.costs, use_bar_spread=False))
    t = bt(with_spread(raw, lambda n: np.full(n, 1.5)), c2)
    assert len(t) > 0 and (t["spread_entry"] == c2.costs.spread).all()


def test_lifecycle_spread_override():
    c = CostConfig(spread=0.3, slippage=0.0)
    assert fill_entry(Direction.BUY, 100, c, spread=1.0) == pytest.approx(101.0)
    st = TradeState(Direction.SELL, 100, 101, 99, 98)
    assert advance(st, high=100.2, low=97.6, costs=c) == ["TP1", "TP2"]          # 97.6+0.3 <= 98
    st2 = TradeState(Direction.SELL, 100, 101, 99, 98)
    assert advance(st2, high=100.2, low=97.6, costs=c, spread=0.5) == ["TP1"]    # 97.6+0.5 > 98: wider spread denies TP2


def test_csv_spread_points_converted_and_resampled(tmp_path):
    idx = pd.date_range("2024-01-01", periods=24, freq="5min", tz="UTC")
    df = pd.DataFrame({"time": idx.strftime("%Y-%m-%dT%H:%M:%SZ"), "open": 2000.0, "high": 2001.0, "low": 1999.0, "close": 2000.5,
                       "volume": 1, "spread": 30})
    p = tmp_path / "x.csv"; df.to_csv(p, index=False)
    src = CSVSource(p, Timeframe.M5, spread_point=0.01)
    assert src.candles(Timeframe.M5)["spread"].iloc[0] == pytest.approx(0.30)   # 30 points = $0.30
    assert src.candles(Timeframe.M15)["spread"].iloc[0] == pytest.approx(0.30)


def test_comparison_reports_spread_model_and_scales_in_sensitivity(raw, cfg):
    r1 = run_comparison(raw, cfg, "t", cost_multipliers=(1.0,))
    assert "CONSTANT spread" in r1.spread_label and "Spread model: CONSTANT" in render_markdown(r1, True)
    sp = with_spread(raw, lambda n: np.full(n, 0.3))
    r2 = run_comparison(sp, cfg, "t", cost_multipliers=(0.0, 1.0))
    assert "PER-BAR historical spread" in r2.spread_label
    for c in r2.cells:  # x1 with per-bar 0.3 == constant 0.3
        base = [x for x in r1.cells if (x.model, x.style) == (c.model, c.style)][0]
        a, b = c.cost_sens["x1"], base.cost_sens["x1"]
        assert (a != a and b != b) or a == pytest.approx(b)
