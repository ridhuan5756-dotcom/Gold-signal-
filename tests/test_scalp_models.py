"""Record-only scalping candidates J_MOMENTUM and K_PYRAMID: fixed rules, no look-ahead, M5 only. Synthetic data only."""
import numpy as np
import pandas as pd
import pytest

from gbi.backtesting.engine import run_backtest
from gbi.config.settings import AppConfig
from gbi.core import Direction, Style, Timeframe
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.context import MarketContext, PreparedFrame
from gbi.signal_engine.models import REGISTRY, build_strategy
from gbi.signal_engine.pipeline import prepare_frames

M5 = pd.Timedelta(minutes=5)
UP = (2000.0, 2005.0, 1999.5, 2004.8)        # open, high, low, close: body 4.8 ATR-units of 3.0, closes in the top 10%
DOWN = (2000.0, 2000.5, 1995.0, 1995.2)


def frame(bars=60, overrides=None, atr=3.0):
    """Flat M5 candles from 08:00 UTC; `overrides` maps bar number -> (open, high, low, close)."""
    idx = pd.date_range("2026-12-02 08:00", periods=bars, freq="5min", tz="UTC")
    d = pd.DataFrame({"open": 2000.0, "high": 2001.0, "low": 1999.0, "close": 2000.0, "atr": atr, "atr_ratio": 1.0,
                      "er": 0.3, "bb_mid_slope": 0.0, "in_session": True}, index=idx)
    for i, (o, h, l, c) in (overrides or {}).items():
        for col, v in zip(("open", "high", "low", "close"), (o, h, l, c)):
            d.iloc[i, d.columns.get_loc(col)] = v
    return d


def run(model, d, bar, tf=Timeframe.M5, style=Style.SCALPING, cfg=None):
    cfg = cfg or AppConfig()
    ctx = MarketContext({tf: PreparedFrame(tf, d)}, now=d.index[bar] + tf.delta, spread=0.3)
    strat = build_strategy(model, cfg)
    return strat.evaluate(ctx, resolve_style(cfg, style)), strat


def test_both_models_are_registered():
    assert {"J_MOMENTUM", "K_PYRAMID"} <= set(REGISTRY)


# ---------------------------------------------------------------- J_MOMENTUM
def test_momentum_fires_on_the_first_impulse_bar_only():
    d = frame(overrides={30: UP, 31: (2004.8, 2010.0, 2004.0, 2009.8)})
    sig, _ = run("J_MOMENTUM", d, 30)
    assert sig is not None and sig.direction is Direction.BUY and sig.model == "J_MOMENTUM"
    assert sig.entry == 2004.8 and sig.stop_loss < 1999.0 and "impulse" in sig.structure_confirmation
    assert run("J_MOMENTUM", d, 31)[0] is None          # second impulse of the same move: not a fresh one
    assert run("J_MOMENTUM", d, 29)[0] is None


def test_momentum_sell_mirrors_buy():
    sig, _ = run("J_MOMENTUM", frame(overrides={30: DOWN}), 30)
    assert sig is not None and sig.direction is Direction.SELL and sig.stop_loss > 2001.0


@pytest.mark.parametrize("bar", [
    (2000.0, 2005.0, 1999.5, 2002.0),       # body under 1 ATR
    (2000.0, 2008.0, 1999.5, 2004.8),       # long upper wick: close not in the top quarter
])
def test_momentum_ignores_weak_bars(bar):
    assert run("J_MOMENTUM", frame(overrides={30: bar}), 30)[0] is None


def test_momentum_needs_a_structure_break():
    d = frame(overrides={25: (2000.0, 2010.0, 1999.0, 2000.0), 30: UP})   # a high of 2010 inside the last 10 bars
    assert run("J_MOMENTUM", d, 30)[0] is None


def test_momentum_needs_session_and_m5():
    d = frame(overrides={30: UP})
    d.iloc[30, d.columns.get_loc("in_session")] = False
    assert run("J_MOMENTUM", d, 30)[0] is None
    d.iloc[30, d.columns.get_loc("in_session")] = True
    sig, strat = run("J_MOMENTUM", d, 30, tf=Timeframe.M15, style=Style.INTRADAY)
    assert sig is None and "M5 only" in strat.last_reject


# ----------------------------------------------------------------- K_PYRAMID
PULLBACK = {i: (2003.0, 2003.5, 2002.6, 2003.0) for i in (31, 32, 33)}   # low 2002.6 >= midpoint 2002.25


def test_pyramid_fires_on_the_first_close_beyond_the_pullback_high():
    d = frame(overrides={30: UP, **PULLBACK, 34: (2003.0, 2004.2, 2002.9, 2004.0)})
    sig, _ = run("K_PYRAMID", d, 34)
    assert sig is not None and sig.direction is Direction.BUY and sig.model == "K_PYRAMID"
    assert "4 bars after an impulse" in sig.structure_confirmation and sig.entry == 2004.0
    assert run("K_PYRAMID", d, 33)[0] is None           # still pulling back
    assert run("K_PYRAMID", d, 29)[0] is None


def test_pyramid_refuses_a_deep_pullback_a_wick_and_a_stale_impulse():
    deep = {**PULLBACK, 32: (2003.0, 2003.5, 2001.5, 2003.0)}           # low 2001.5 < midpoint: gave back too much
    assert run("K_PYRAMID", frame(overrides={30: UP, **deep, 34: (2003.0, 2004.2, 2002.9, 2004.0)}), 34)[0] is None
    wick = frame(overrides={30: UP, **PULLBACK, 34: (2003.0, 2006.0, 2002.9, 2003.4)})   # high above, close not
    assert run("K_PYRAMID", wick, 34)[0] is None
    stale = frame(bars=70, overrides={30: UP, **{i: (2003.0, 2003.5, 2002.6, 2003.0) for i in range(31, 45)},
                                      45: (2003.0, 2004.2, 2002.9, 2004.0)})
    assert run("K_PYRAMID", stale, 45)[0] is None       # 15 bars after the impulse: beyond the 12-bar window


def test_pyramid_sell_mirrors_buy():
    pull = {i: (1997.0, 1997.4, 1996.5, 1997.0) for i in (31, 32, 33)}  # high 1997.4 <= ceiling 1997.75
    d = frame(overrides={30: DOWN, **pull, 34: (1997.0, 1997.1, 1995.9, 1996.0)})
    sig, _ = run("K_PYRAMID", d, 34)
    assert sig is not None and sig.direction is Direction.SELL


# ------------------------------------------------------------- safety checks
@pytest.mark.parametrize("model", ["J_MOMENTUM", "K_PYRAMID"])
def test_signals_do_not_depend_on_future_bars(model, raw, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    full = prepare_frames(raw, cfg)
    cut_t = full[Timeframe.M5].df.index[6000]
    part = prepare_frames({tf: df[df.index + tf.delta <= cut_t + M5] for tf, df in raw.items()}, cfg)
    s_full, s_part = build_strategy(model, cfg), build_strategy(model, cfg)
    c1, c2 = MarketContext(full), MarketContext(part)
    for t in full[Timeframe.M5].df.index[4500:6001]:
        c1.now = c2.now = t + M5
        a, b = s_full.evaluate(c1, style), s_part.evaluate(c2, style)
        assert (a is None) == (b is None)
        if a:
            assert (a.entry, a.stop_loss, a.tp2) == (b.entry, b.stop_loss, b.tp2)


@pytest.mark.parametrize("model", ["J_MOMENTUM", "K_PYRAMID"])
def test_backtest_runs_on_synthetic_data_and_is_deterministic(model, frames, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    a = run_backtest(build_strategy(model, cfg), style, frames, cfg)
    b = run_backtest(build_strategy(model, cfg), style, frames, cfg)
    assert [(t.signal_time, t.direction, t.r) for t in a] == [(t.signal_time, t.direction, t.r) for t in b]
    for t in a:
        assert (t.entry - t.sl) * (1 if t.direction == "BUY" else -1) > 0 and np.isfinite(t.r)


def test_model_source_has_no_trading_calls():
    from pathlib import Path
    src = (Path(__file__).parents[1] / "gbi" / "signal_engine" / "models" / "scalp_models.py").read_text(encoding="utf-8")
    for banned in ("order_send", "MetaTrader5", "positions_get", "account_info"):
        assert banned not in src
