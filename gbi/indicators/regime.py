"""Quantitative market-regime classification (causal; uses precomputed columns)."""
from __future__ import annotations


def classify_regime(atr_ratio: float, er: float, slope: float) -> str:
    if atr_ratio != atr_ratio or er != er:  # NaN
        return "UNKNOWN"
    if atr_ratio > 2.0:
        return "VOLATILE"
    if er > 0.35:
        return "TREND_UP" if slope > 0 else "TREND_DOWN"
    return "RANGE"
