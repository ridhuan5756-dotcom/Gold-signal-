import numpy as np
import pandas as pd
import pytest

from gbi.config.settings import BBMAConfig
from gbi.indicators.core import compute_indicators, lwma, moving_average


def test_lwma_known_value():
    s = pd.Series([1.0, 2.0, 3.0])
    assert lwma(s, 3).iloc[-1] == pytest.approx((1 * 1 + 2 * 2 + 3 * 3) / 6)


def test_bollinger_matches_manual(m5):
    d = compute_indicators(m5, BBMAConfig())
    w = m5["close"].iloc[100 - 20 + 1:101]
    assert d["bb_mid"].iloc[100] == pytest.approx(w.mean())
    assert d["bb_up"].iloc[100] == pytest.approx(w.mean() + 2 * w.std(ddof=0))


def test_unknown_ma_type():
    with pytest.raises(ValueError):
        moving_average(pd.Series([1.0, 2.0]), 2, "bogus")


def test_indicators_are_causal(m5):
    cfg = BBMAConfig()
    full = compute_indicators(m5, cfg)
    part = compute_indicators(m5.iloc[:3000], cfg)
    cols = [c for c in full.columns if c != "atr_ratio"]
    pd.testing.assert_frame_equal(full[cols].iloc[:3000], part[cols], check_exact=False, rtol=1e-9)
