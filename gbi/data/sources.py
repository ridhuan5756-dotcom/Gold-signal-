"""Market data sources. READ-ONLY: no source exposes any trading capability."""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np
import pandas as pd

from gbi.core import Timeframe

OHLCV = ["open", "high", "low", "close", "volume"]


def validate_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    missing = set(OHLCV) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError("Index must be a tz-aware DatetimeIndex (UTC bar OPEN time)")
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError("Index must be strictly increasing")
    bad = (df["high"] < df[["open", "close", "low"]].max(axis=1)) | (df["low"] > df[["open", "close", "high"]].min(axis=1))
    if bad.any():
        raise ValueError(f"{int(bad.sum())} bars violate high/low consistency")
    return df


def resample_ohlcv(df: pd.DataFrame, tf: Timeframe) -> pd.DataFrame:
    """Aggregate to a higher timeframe, dropping incomplete trailing/leading buckets."""
    rule = f"{tf.minutes}min"
    how = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    if "spread" in df.columns:
        how["spread"] = "mean"
    agg = df.resample(rule, label="left", closed="left").agg(how)
    base_minutes = int(df.index.to_series().diff().dropna().dt.total_seconds().median() // 60)
    agg = agg.dropna(subset=OHLCV)  # buckets with no trading at all (a missing spread keeps its bar)
    if len(agg) and df.index[0] > agg.index[0]:  # leading bucket started before the data
        agg = agg.iloc[1:]
    if len(agg) and df.index[-1] < agg.index[-1] + tf.delta - pd.Timedelta(minutes=base_minutes):  # still forming
        agg = agg.iloc[:-1]
    return agg


def server_to_utc(times: pd.DatetimeIndex, clock: str) -> pd.DatetimeIndex:
    """Convert naive broker-server bar times to UTC. `clock` is "NY+7" or "UTC+<hours>"."""
    c = clock.upper().replace(" ", "")
    if c == "NY+7":  # follows US daylight saving; the market is closed when the clock changes
        return (times - pd.Timedelta(hours=7)).tz_localize("America/New_York").tz_convert("UTC")
    if c.startswith("UTC"):
        return (times - pd.Timedelta(hours=float(c[3:] or 0))).tz_localize("UTC")
    raise ValueError(f"Unknown MT5 server clock: {clock!r}")


class DataSource(ABC):
    @abstractmethod
    def candles(self, tf: Timeframe, count: int) -> pd.DataFrame: ...

    @abstractmethod
    def spread(self) -> float | None:
        """Current spread in price units, or None if unknown."""


class CSVSource(DataSource):
    """CSV export with columns time,open,high,low,close,volume (UTC). Resamples to higher TFs."""

    def __init__(self, path: str | Path, base_tf: Timeframe, spread_point: float = 1.0):
        df = pd.read_csv(path)
        df["time"] = pd.to_datetime(df["time"], utc=True)
        if "spread" in df.columns:  # price units as `export` writes them; raw MT5 points need spread_point
            df["spread"] = pd.to_numeric(df["spread"], errors="coerce") * spread_point
        self.base_tf = base_tf
        self.df = validate_ohlcv(df.set_index("time").sort_index())

    def candles(self, tf: Timeframe, count: int = 0) -> pd.DataFrame:
        out = self.df if tf == self.base_tf else resample_ohlcv(self.df, tf)
        return out.iloc[-count:] if count else out

    def spread(self) -> float | None:
        return None


class MT5Source(DataSource):
    """Read-only MetaTrader 5 market data. Attaches to an already running terminal.

    Only the market-data API (copy_rates_from_pos / symbol_info_tick) is used. No login
    credentials are accepted or stored, and no trading function is referenced anywhere.
    """

    def __init__(self, symbol: str = "XAUUSD", server_clock: str = "NY+7", terminal_path: str = ""):
        try:
            import MetaTrader5 as mt5  # type: ignore
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("MetaTrader5 package not installed (Windows only). Use CSVSource.") from e
        self._mt5 = mt5
        # With several terminals installed, the path picks the broker whose prices are read.
        if not mt5.initialize(*([terminal_path] if terminal_path else [])):  # pragma: no cover
            raise RuntimeError(f"MT5 terminal not reachable: {mt5.last_error()}")
        self.symbol = symbol
        self.server_clock = server_clock
        self._path = terminal_path
        mt5.symbol_select(symbol, True)
        self._tfmap = {
            Timeframe.M1: mt5.TIMEFRAME_M1, Timeframe.M5: mt5.TIMEFRAME_M5,
            Timeframe.M15: mt5.TIMEFRAME_M15, Timeframe.M30: mt5.TIMEFRAME_M30,
            Timeframe.H1: mt5.TIMEFRAME_H1, Timeframe.H4: mt5.TIMEFRAME_H4}

    def candles(self, tf: Timeframe, count: int) -> pd.DataFrame:  # pragma: no cover
        want = count + 1
        rates = self._mt5.copy_rates_from_pos(self.symbol, self._tfmap[tf], 0, want)
        while rates is None and want > 1000:  # MT5 refuses requests beyond the history it holds
            want = want * 9 // 10
            rates = self._mt5.copy_rates_from_pos(self.symbol, self._tfmap[tf], 0, want)
        if rates is None or len(rates) == 0:
            raise RuntimeError(f"No rates for {self.symbol} {tf.value}: {self._mt5.last_error()}")
        df = pd.DataFrame(rates)
        df["time"] = server_to_utc(pd.DatetimeIndex(pd.to_datetime(df["time"], unit="s")), self.server_clock)
        df = df.set_index("time").rename(columns={"tick_volume": "volume"})
        if "spread" in df.columns:  # MT5 gives it in points
            df["spread"] = df["spread"] * self._mt5.symbol_info(self.symbol).point
        df = df[[c for c in (*OHLCV, "spread") if c in df.columns]]
        return validate_ohlcv(df.iloc[:-1])  # drop the still-forming bar: closed candles only

    def spread(self) -> float | None:  # pragma: no cover
        t = self._mt5.symbol_info_tick(self.symbol)
        return float(t.ask - t.bid) if t else None

    def reconnect(self) -> None:  # pragma: no cover
        """Attach again after the terminal was restarted or lost its connection."""
        self._mt5.shutdown()
        self._mt5.initialize(*([self._path] if self._path else []))
        self._mt5.symbol_select(self.symbol, True)

    def close(self) -> None:  # pragma: no cover
        self._mt5.shutdown()


def synthetic_xauusd(bars: int = 40000, seed: int = 7, start: str = "2024-01-01", tf: Timeframe = Timeframe.M5) -> pd.DataFrame:
    """Synthetic gold-like random walk with regime-switching volatility/drift.

    FOR TESTING AND PIPELINE DEMOS ONLY. Results on this data are not evidence of anything.
    """
    rng = np.random.default_rng(seed)
    regimes = np.zeros(bars, dtype=int)
    i = 0
    while i < bars:
        ln = int(rng.integers(200, 1500))
        regimes[i:i + ln] = rng.integers(0, 3)
        i += ln
    vol = np.array([0.35, 0.8, 1.6])[regimes] * (tf.minutes / 5) ** 0.5
    drift = np.array([0.0, 0.03, -0.03])[regimes] * (tf.minutes / 5)
    ret = drift + vol * rng.standard_normal(bars)
    close = 2000 + np.cumsum(ret)
    open_ = np.concatenate([[2000.0], close[:-1]])
    wick_h = np.abs(rng.standard_normal(bars)) * vol * 0.5
    wick_l = np.abs(rng.standard_normal(bars)) * vol * 0.5
    high = np.maximum(open_, close) + wick_h
    low = np.minimum(open_, close) - wick_l
    idx = pd.date_range(start, periods=bars, freq=f"{tf.minutes}min", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.integers(50, 500, bars)}, index=idx)
