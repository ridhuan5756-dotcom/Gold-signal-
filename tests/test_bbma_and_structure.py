import numpy as np
import pandas as pd

from gbi.bbma_engine.setups import _mirror, _sell_events, bars_since_prev, detect_setups
from gbi.config.settings import BBMAConfig, SMCConfig
from gbi.indicators.core import compute_indicators
from gbi.market_structure.analysis import analyze, pivots


def test_bars_since_prev():
    f = np.array([0, 1, 0, 0, 1, 0], bool)
    assert list(bars_since_prev(f)[:6]) == [10**9, 10**9, 1, 2, 3, 1]


def test_buy_is_exact_mirror_of_sell(frames):
    d = frames[next(iter(frames))].df
    ind = compute_indicators(d[["open", "high", "low", "close", "volume"]], BBMAConfig())
    mirrored = _mirror(ind)
    buy_on_orig = detect_setups(ind, BBMAConfig())
    sell_events = _sell_events(mirrored, BBMAConfig())
    for k in ("extreme", "mhv", "reentry", "momentum"):
        assert (sell_events[k] == buy_on_orig[f"bbma_{k}_buy"].to_numpy()).all()


def test_setup_events_are_causal(m5):
    cfg = BBMAConfig()
    full = detect_setups(compute_indicators(m5, cfg), cfg)
    part = detect_setups(compute_indicators(m5.iloc[:4000], cfg), cfg)
    cols = [c for c in full.columns if c.startswith("bbma_")]
    assert (full[cols].iloc[:4000].to_numpy() == part[cols].to_numpy()).all()


def test_extreme_sell_when_ma5_high_outside_upper_band():
    n = 80
    c = np.full(n, 100.0)
    c[-6:] = [105, 110, 116, 123, 131, 140]  # violent push up
    df = pd.DataFrame({"open": c - 0.5, "high": c + 1, "low": c - 1, "close": c, "volume": 1.0},
                      index=pd.date_range("2024-01-01", periods=n, freq="5min", tz="UTC"))
    out = detect_setups(compute_indicators(df, BBMAConfig()), BBMAConfig())
    assert out["bbma_extreme_sell"].any() and not out["bbma_extreme_buy"].any()


def test_pivot_known_only_after_right_bars():
    h = np.array([1, 2, 3, 9, 3, 2, 1, 1, 1, 1], float)
    ph, _ = pivots(h, h - 0.5, 3, 3)
    assert ph[3] and ph.sum() == 1


def test_structure_is_causal_and_pivot_lag(m5):
    cfg, b = SMCConfig(), BBMAConfig()
    ind = compute_indicators(m5, b)
    full, part = analyze(ind, cfg), analyze(ind.iloc[:4000], cfg)
    cols = ["ms_trend", "ms_bos", "ms_choch", "ms_swing_high", "ms_swing_low", "ms_sweep_high", "ms_sweep_low", "ms_range_pos"]
    pd.testing.assert_frame_equal(full[cols].iloc[:4000], part[cols], check_exact=False)


def test_bos_then_choch_sequence():
    # up-trend (HH/HL) then break of last swing low => CHOCH down
    px = [10, 11, 12, 13, 12, 11.5, 12.5, 14, 15, 14, 13, 12.8, 13.5, 14.5, 16, 15, 14, 13, 12, 11, 10, 9, 8, 8, 8]
    c = np.array(px, float)
    df = pd.DataFrame({"open": c, "high": c + 0.3, "low": c - 0.3, "close": c, "volume": 1.0, "atr": 1.0},
                      index=pd.date_range("2024-01-01", periods=len(c), freq="5min", tz="UTC"))
    out = analyze(df, SMCConfig(pivot_left=2, pivot_right=2))
    assert (out["ms_bos"] == 1).any()
    assert (out["ms_choch"] == -1).any()
    assert out["ms_trend"].iloc[-1] == -1
