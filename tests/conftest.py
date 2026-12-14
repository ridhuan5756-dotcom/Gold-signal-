import pandas as pd
import pytest

from gbi.config.settings import load_config
from gbi.core import Timeframe
from gbi.data.sources import resample_ohlcv, synthetic_xauusd
from gbi.signal_engine.pipeline import prepare_frames


@pytest.fixture(scope="session")
def cfg():
    return load_config("config/default.toml")


@pytest.fixture(scope="session")
def m5():
    return synthetic_xauusd(12000, seed=3)


@pytest.fixture(scope="session")
def raw(m5):
    return {tf: (m5 if tf == Timeframe.M5 else resample_ohlcv(m5, tf)) for tf in (Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4)}


@pytest.fixture(scope="session")
def frames(raw, cfg):
    return prepare_frames(raw, cfg)
