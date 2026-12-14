import numpy as np
import pandas as pd
import pytest

from gbi.backtesting.engine import run_backtest
from gbi.backtesting.metrics import bootstrap_expectancy, compute_metrics, trades_df
from gbi.config.settings import CostConfig
from gbi.core import Direction, Style, Timeframe
from gbi.research_engine.validation import chronological_split, select_trades, walk_forward_windows
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.lifecycle import TradeState, advance, fill_entry
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames


def test_same_bar_sl_and_tp_is_loss():
    st = TradeState(Direction.BUY, 100, 99, 101, 102)
    assert advance(st, high=103, low=98.5, costs=CostConfig(spread=0, slippage=0)) == ["SL"]
    assert st.r_multiple() == pytest.approx(-1)


def test_sell_uses_ask_for_exit_and_costs_reduce_r():
    c = CostConfig(spread=0.3, slippage=0.05)
    entry = fill_entry(Direction.SELL, 100, c)
    st = TradeState(Direction.SELL, entry, entry + 1, entry - 1, entry - 2)
    advance(st, high=entry, low=entry - 2.0 - 0.3, costs=c)
    assert st.exit_reason == "TP2" and st.r_multiple() == pytest.approx(2.0)
    buy = fill_entry(Direction.BUY, 100, c)
    assert buy == pytest.approx(100.35)


@pytest.mark.parametrize("model", ["A_BBMA", "B_HYBRID", "C_SMC", "D_ASIA", "E_PULLBACK", "F_SWEEP"])
def test_signals_do_not_depend_on_future_bars(model, raw, cfg):
    """Signal at time t must be identical whether or not bars after t exist."""
    style = resolve_style(cfg, Style.SCALPING)
    full = prepare_frames(raw, cfg)
    cut_t = full[Timeframe.M5].df.index[7000]
    trunc_raw = {tf: df[df.index + tf.delta <= cut_t + Timeframe.M5.delta] for tf, df in raw.items()}
    part = prepare_frames(trunc_raw, cfg)
    s_full, s_part = build_strategy(model, cfg), build_strategy(model, cfg)
    c1, c2 = MarketContext(full), MarketContext(part)
    for t in full[Timeframe.M5].df.index[5500:7001]:
        now = t + Timeframe.M5.delta
        c1.now = c2.now = now
        a, b = s_full.evaluate(c1, style), s_part.evaluate(c2, style)
        assert (a is None) == (b is None)
        if a:
            assert (a.entry, a.stop_loss, a.tp2, a.confidence) == (b.entry, b.stop_loss, b.tp2, b.confidence)


def test_backtest_trade_integrity(frames, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    tr = run_backtest(build_strategy("A_BBMA", cfg), style, frames, cfg)
    assert tr, "synthetic sample should yield trades"
    prev_exit = None
    for t in tr:
        assert t.entry_time > t.signal_time - pd.Timedelta(minutes=1) and t.exit_time >= t.entry_time
        if prev_exit is not None:
            assert t.signal_time >= prev_exit  # no overlapping trades
        prev_exit = t.exit_time
        assert t.r >= -1.5 - 1e-9 and t.r <= t.rr_planned + 0.5
        assert (t.entry - t.sl) * (1 if t.direction == "BUY" else -1) > 0


def test_models_identical_data_and_costs_are_deterministic(frames, cfg):
    style = resolve_style(cfg, Style.INTRADAY)
    a = trades_df(run_backtest(build_strategy("C_SMC", cfg), style, frames, cfg))
    b = trades_df(run_backtest(build_strategy("C_SMC", cfg), style, frames, cfg))
    pd.testing.assert_frame_equal(a, b)


def test_model_b_never_creates_signal_model_a_rejects(frames, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    A, B = build_strategy("A_BBMA", cfg), build_strategy("B_HYBRID", cfg)
    ctx = MarketContext(frames)
    for t in frames[Timeframe.M5].df.index[400:6000]:
        ctx.now = t + Timeframe.M5.delta
        if B.evaluate(ctx, style) is not None:
            assert A.evaluate(ctx, style) is not None


def test_metrics_and_streaks():
    df = pd.DataFrame({"r": [2, 2, -1, -1, -1, 2], "bars_held": 3, "rr_planned": 2.0, "tp1_hit": True})
    m = compute_metrics(df)
    assert m["win_rate"] == pytest.approx(0.5) and m["profit_factor"] == pytest.approx(2.0)
    assert m["max_consec_losses"] == 3 and m["max_consec_wins"] == 2 and m["max_drawdown_r"] == pytest.approx(3.0)


def test_bootstrap_ci_excludes_zero_for_strong_edge_only():
    rng = np.random.default_rng(0)
    assert bootstrap_expectancy(rng.normal(0.5, 1, 300), 2000)["lo"] > 0
    assert bootstrap_expectancy(rng.normal(0.0, 1, 300), 2000)["lo"] < 0


def test_split_is_chronological_and_purges_straddlers():
    s, e = pd.Timestamp("2024-01-01", tz="UTC"), pd.Timestamp("2024-01-11", tz="UTC")
    seg = chronological_split(s, e, 0.5, 0.2)
    assert seg.train[1] == seg.val[0] and seg.val[1] == seg.test[0] and seg.test[1] == e
    t = pd.DataFrame({"entry_time": [seg.train[1] - pd.Timedelta(hours=1)], "exit_time": [seg.train[1] + pd.Timedelta(hours=1)]})
    assert select_trades(t, seg.train).empty and select_trades(t, seg.val).empty
    assert len(walk_forward_windows(s, e, pd.Timedelta(days=4), pd.Timedelta(days=2))) == 3
