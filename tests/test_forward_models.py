"""Record-only candidates H_DONCHIAN and I_LDN_NY: fixed rules, no look-ahead, M15 only. Synthetic data only."""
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

M15 = pd.Timedelta(minutes=15)


def frame(start, bars, hi=2001.0, lo=1999.0, cl=2000.0, atr=3.0, overrides=None):
    """Flat M15 candles from `start` (UTC); `overrides` maps bar number -> (high, low, close)."""
    idx = pd.date_range(start, periods=bars, freq="15min", tz="UTC")
    d = pd.DataFrame({"open": cl, "high": hi, "low": lo, "close": cl, "atr": atr, "atr_ratio": 1.0, "er": 0.3,
                      "bb_mid_slope": 0.0, "in_session": True}, index=idx)
    for i, (h, l, c) in (overrides or {}).items():
        d.iloc[i, d.columns.get_loc("high")], d.iloc[i, d.columns.get_loc("low")] = h, l
        d.iloc[i, d.columns.get_loc("close")] = c
    return d


def run(model, d, bar, tf=Timeframe.M15, style=Style.INTRADAY, cfg=None):
    cfg = cfg or AppConfig()
    ctx = MarketContext({tf: PreparedFrame(tf, d)}, now=d.index[bar] + tf.delta, spread=0.3)
    strat = build_strategy(model, cfg)
    return strat.evaluate(ctx, resolve_style(cfg, style)), strat


def test_both_models_are_registered():
    assert {"H_DONCHIAN", "I_LDN_NY"} <= set(REGISTRY)


# ---------------------------------------------------------------- H_DONCHIAN
def test_donchian_fires_on_first_close_beyond_the_20_bar_channel():
    d = frame("2026-12-02 08:00", 60, overrides={40: (2004.0, 2000.0, 2003.0), 41: (2005.0, 2002.0, 2004.5)})
    sig, _ = run("H_DONCHIAN", d, 40)
    assert sig is not None and sig.direction is Direction.BUY and sig.model == "H_DONCHIAN"
    assert "Donchian" in sig.structure_confirmation and sig.entry == 2003.0 and sig.stop_loss < 1999.0
    assert run("H_DONCHIAN", d, 41)[0] is None          # already beyond the channel: not a fresh breakout
    assert run("H_DONCHIAN", d, 39)[0] is None          # before the breakout


def test_donchian_sell_mirrors_buy():
    d = frame("2026-12-02 08:00", 60, overrides={40: (2000.0, 1996.0, 1997.0)})
    sig, _ = run("H_DONCHIAN", d, 40)
    assert sig is not None and sig.direction is Direction.SELL and sig.stop_loss > 2001.0


def test_donchian_needs_london_new_york_hours_and_m15():
    d = frame("2026-12-02 08:00", 60, overrides={40: (2004.0, 2000.0, 2003.0)})
    d.iloc[40, d.columns.get_loc("in_session")] = False
    assert run("H_DONCHIAN", d, 40)[0] is None
    d.iloc[40, d.columns.get_loc("in_session")] = True
    sig, strat = run("H_DONCHIAN", d, 40, tf=Timeframe.M5, style=Style.SCALPING)   # a 15-minute frame read as M5
    assert sig is None and "M15 only" in strat.last_reject


def test_donchian_ignores_a_wick_without_a_close():
    d = frame("2026-12-02 08:00", 60, overrides={40: (2010.0, 1999.0, 2000.5)})
    assert run("H_DONCHIAN", d, 40)[0] is None


# ------------------------------------------------------------------ I_LDN_NY
def ldn_day(start, **kw):
    """Flat day from 07:00 London time. The London range (08:00-13:00 opens) is 1999-2001."""
    return frame(start, 44, **kw)


def test_ldn_ny_first_close_beyond_london_range_in_new_york_window():
    # winter: London = UTC. 07:00 + 24 bars = 13:00; bar 28 opens 14:00
    d = ldn_day("2026-12-02 07:00", overrides={28: (2004.0, 2000.0, 2003.0), 30: (2006.0, 2002.0, 2005.0)})
    sig, _ = run("I_LDN_NY", d, 28)
    assert sig is not None and sig.direction is Direction.BUY and "London range 1999.00-2001.00" in sig.structure_confirmation
    assert run("I_LDN_NY", d, 30)[0] is None            # the day's one breakout already happened
    assert run("I_LDN_NY", d, 27)[0] is None


def test_ldn_ny_sell_and_nothing_before_the_new_york_window():
    # bar 2 opens 07:30 London: before the range window, so it neither sets the range nor fires
    d = ldn_day("2026-12-02 07:00", overrides={2: (2000.0, 1995.0, 1996.0), 28: (2000.0, 1996.0, 1997.0)})
    assert run("I_LDN_NY", d, 2)[0] is None
    sig, _ = run("I_LDN_NY", d, 28)
    assert sig is not None and sig.direction is Direction.SELL


def test_ldn_ny_uses_london_clock_in_summer():
    # July: London = UTC+1, so 13:00 London = 12:00 UTC; 07:00 London = 06:00 UTC
    early = ldn_day("2026-07-01 06:00", overrides={23: (2004.0, 2000.0, 2003.0)})
    assert run("I_LDN_NY", early, 23)[0] is None         # opens 11:45 UTC = 12:45 London: still part of the range
    d = ldn_day("2026-07-01 06:00", overrides={24: (2004.0, 2000.0, 2003.0)})
    sig, _ = run("I_LDN_NY", d, 24)                      # opens 12:00 UTC = 13:00 London
    assert sig is not None and sig.direction is Direction.BUY


def test_ldn_ny_needs_enough_range_bars_and_stops_after_18_london():
    d = ldn_day("2026-12-02 07:00", overrides={28: (2004.0, 2000.0, 2003.0)})
    assert run("I_LDN_NY", d.iloc[16:], 12)[0] is None  # frame starts 11:00: only 8 range bars
    late = frame("2026-12-02 07:00", 52, overrides={46: (2004.0, 2000.0, 2003.0)})    # opens 18:30
    assert run("I_LDN_NY", late, 46)[0] is None


# ------------------------------------------------------------- safety checks
@pytest.mark.parametrize("model", ["H_DONCHIAN", "I_LDN_NY"])
def test_signals_do_not_depend_on_future_bars(model, raw, cfg):
    style = resolve_style(cfg, Style.INTRADAY)
    full = prepare_frames(raw, cfg)
    cut_t = full[Timeframe.M15].df.index[2200]
    part = prepare_frames({tf: df[df.index + tf.delta <= cut_t + M15] for tf, df in raw.items()}, cfg)
    s_full, s_part = build_strategy(model, cfg), build_strategy(model, cfg)
    c1, c2 = MarketContext(full), MarketContext(part)
    for t in full[Timeframe.M15].df.index[1500:2201]:
        c1.now = c2.now = t + M15
        a, b = s_full.evaluate(c1, style), s_part.evaluate(c2, style)
        assert (a is None) == (b is None)
        if a:
            assert (a.entry, a.stop_loss, a.tp2) == (b.entry, b.stop_loss, b.tp2)


@pytest.mark.parametrize("model", ["H_DONCHIAN", "I_LDN_NY"])
def test_backtest_runs_on_synthetic_data_and_is_deterministic(model, frames, cfg):
    style = resolve_style(cfg, Style.INTRADAY)
    a = run_backtest(build_strategy(model, cfg), style, frames, cfg)
    b = run_backtest(build_strategy(model, cfg), style, frames, cfg)
    assert [(t.signal_time, t.direction, t.r) for t in a] == [(t.signal_time, t.direction, t.r) for t in b]
    for t in a:
        assert (t.entry - t.sl) * (1 if t.direction == "BUY" else -1) > 0 and np.isfinite(t.r)


def test_model_source_has_no_trading_calls():
    from pathlib import Path
    src = (Path(__file__).parents[1] / "gbi" / "signal_engine" / "models" / "forward_models.py").read_text(encoding="utf-8")
    for banned in ("order_send", "MetaTrader5", "positions_get", "account_info"):
        assert banned not in src
