"""Causal indicators: value at bar i uses only bars <= i (no look-ahead)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from gbi.config.settings import BBMAConfig


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    out = s.ewm(span=n, adjust=False).mean()
    out.iloc[: n - 1] = np.nan  # warm-up masked so truncated/full series agree
    return out


def smma(s: pd.Series, n: int) -> pd.Series:
    out = s.ewm(alpha=1.0 / n, adjust=False).mean()
    out.iloc[: n - 1] = np.nan
    return out


def lwma(s: pd.Series, n: int) -> pd.Series:
    x = s.to_numpy(dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        w = np.arange(1, n + 1, dtype=float)
        win = np.lib.stride_tricks.sliding_window_view(x, n)
        out[n - 1:] = win @ w / w.sum()
    return pd.Series(out, index=s.index)


_MA = {"sma": sma, "ema": ema, "smma": smma, "lwma": lwma}


def moving_average(s: pd.Series, n: int, kind: str) -> pd.Series:
    try:
        return _MA[kind.lower()](s, n)
    except KeyError as e:
        raise ValueError(f"Unknown MA type {kind!r}; choose from {sorted(_MA)}") from e


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    pc = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    tr.iloc[0] = df["high"].iloc[0] - df["low"].iloc[0]
    return smma(tr, n)


def efficiency_ratio(close: pd.Series, n: int = 20) -> pd.Series:
    net = (close - close.shift(n)).abs()
    path = close.diff().abs().rolling(n).sum()
    return (net / path.replace(0, np.nan)).fillna(0.0)


def compute_indicators(df: pd.DataFrame, cfg: BBMAConfig) -> pd.DataFrame:
    """Return df plus BBMA indicator columns. Population std (ddof=0) like MT5."""
    d = df.copy()
    price = d["close"]
    mid = sma(price, cfg.bb_period)
    sd = price.rolling(cfg.bb_period).std(ddof=0)
    d["bb_mid"] = mid
    d["bb_up"] = mid + cfg.bb_dev * sd
    d["bb_lo"] = mid - cfg.bb_dev * sd
    d["ma5h"] = moving_average(d["high"], cfg.ma_fast_period, cfg.ma_fast_type)
    d["ma5l"] = moving_average(d["low"], cfg.ma_fast_period, cfg.ma_fast_type)
    d["ma10h"] = moving_average(d["high"], cfg.ma_slow_period, cfg.ma_slow_type)
    d["ma10l"] = moving_average(d["low"], cfg.ma_slow_period, cfg.ma_slow_type)
    d["ma50"] = moving_average(price, cfg.ma50_period, cfg.ma50_type)
    d["ema20"] = ema(price, 20)
    d["atr"] = atr(d, cfg.atr_period)
    width = d["bb_up"] - d["bb_lo"]
    d["bb_width"] = width
    d["bb_width_ratio"] = width / width.rolling(cfg.expansion_lookback).mean()
    d["bb_expanding"] = width > width.shift(3)
    d["bb_mid_slope"] = mid - mid.shift(cfg.bias_slope_bars)
    d["atr_ratio"] = d["atr"] / d["atr"].rolling(100, min_periods=30).median()
    d["er"] = efficiency_ratio(price, 20)
    return d
