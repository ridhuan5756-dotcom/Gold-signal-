"""Build prepared (indicator + setup + structure) frames from raw OHLCV."""
from __future__ import annotations

import pandas as pd

from gbi.bbma_engine.oa_sop import detect_oa
from gbi.bbma_engine.setups import detect_setups
from gbi.config.settings import AppConfig
from gbi.core import Timeframe
from gbi.indicators.core import compute_indicators
from gbi.indicators.sessions import add_session_columns
from gbi.market_structure.analysis import analyze
from gbi.signal_engine.context import PreparedFrame


def prepare_frame(raw: pd.DataFrame, cfg: AppConfig, tf: Timeframe) -> PreparedFrame:
    d = compute_indicators(raw, cfg.bbma)
    d = detect_setups(d, cfg.bbma)
    d = detect_oa(d, cfg.bbma)
    d = analyze(d, cfg.smc)
    d = add_session_columns(d)
    return PreparedFrame(tf, d)


def prepare_frames(raw: dict[Timeframe, pd.DataFrame], cfg: AppConfig) -> dict[Timeframe, PreparedFrame]:
    return {tf: prepare_frame(df, cfg, tf) for tf, df in raw.items()}
