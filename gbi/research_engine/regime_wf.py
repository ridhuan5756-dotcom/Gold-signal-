"""Regime-conditional walk-forward: choose parameters per market regime inside each window.

Regime = the label stored on every trade at signal time (gbi/indicators/regime.py). The choice rule is the same as
the global optimiser's (best past mean R with enough trades, else the configured parameters), applied to that regime's
past trades only. Three out-of-sample series are compared on the same windows. Report only.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from gbi.config.settings import AppConfig
from gbi.core import Style, Timeframe
from gbi.research_engine.validation import select_trades
from gbi.research_engine.walkforward import GRIDS, evidence, parameter_runs, pick_on_past, windows_for

REGIMES = ("TREND_UP", "TREND_DOWN", "RANGE", "VOLATILE")


def drop_overlaps(df: pd.DataFrame) -> pd.DataFrame:
    """One open trade at a time: merged choices from different parameter sets must not overlap."""
    if df.empty:
        return df
    df = df.sort_values("entry_time")
    keep, last_exit = [], None
    for i, r in df.iterrows():
        if last_exit is None or r["entry_time"] >= last_exit:
            keep.append(i)
            last_exit = r["exit_time"]
    return df.loc[keep].reset_index(drop=True)


@dataclass
class RegimeWalkForward:
    model: str
    style: str
    windows: list[dict]                 # per window: test span and, per regime, (params, past n, test n)
    series: dict[str, np.ndarray]       # "configured" | "global" | "regime" -> out-of-sample R
    verdict: str


def regime_walk_forward(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                        grid: dict[tuple[str, str], list] | None = None, min_train: int = 20, min_regime: int = 10,
                        train: pd.Timedelta | None = None, test: pd.Timedelta | None = None,
                        news=None) -> RegimeWalkForward:
    runs = parameter_runs(raw, app, model, style, GRIDS[model] if grid is None else grid, news)
    windows, parts = [], {"configured": [], "global": [], "regime": []}
    for train_span, test_span in windows_for(raw, app, style, train, test):
        past = [select_trades(t, train_span) if len(t) else t for _, t in runs]
        future = [select_trades(t, test_span) if len(t) else t for _, t in runs]
        parts["configured"].append(future[0])
        parts["global"].append(future[pick_on_past(past, min_train)[0]])
        chosen, mixed = {}, []
        for regime in REGIMES:
            own = [t[t["regime"] == regime] if len(t) else t for t in past]
            best, _ = pick_on_past(own, min_regime)
            out = future[best]
            out = out[out["regime"] == regime] if len(out) else out
            mixed.append(out)
            chosen[regime] = (runs[best][0] or "default", len(own[best]), len(out))
        mixed = [m for m in mixed if len(m)]
        parts["regime"].append(drop_overlaps(pd.concat(mixed, ignore_index=True)) if mixed else pd.DataFrame())
        windows.append({"test": f"{test_span[0]:%Y-%m-%d}..{test_span[1]:%Y-%m-%d}", "by_regime": chosen})
    series = {k: np.array([r for p in v if len(p) for r in p["r"]], float) for k, v in parts.items()}
    verdict = evidence(series["regime"], app)
    if verdict.startswith("POSITIVE (") and not all(
            series["regime"].mean() > series[k].mean() for k in ("configured", "global") if len(series[k])):
        verdict += " - but NOT better than the simpler choices: keep it simple"
    return RegimeWalkForward(model, style.value, windows, series, verdict)


def render(w: RegimeWalkForward) -> str:
    out = [f"# Regime-conditional walk-forward: {w.model} {w.style}", "", "| Variant | Trades | Mean R | Total R |",
           "|---|---|---|---|"]
    for key, label in (("configured", "Configured parameters"), ("global", "Re-optimised"),
                       ("regime", "Regime-conditional")):
        r = w.series[key]
        out.append(f"| {label} | {len(r)} | {r.mean():+.3f} | {r.sum():+.1f} |" if len(r) else f"| {label} | 0 | - | - |")
    out += ["", f"**Regime-conditional evidence:** {w.verdict}", "", "Choices per window (params / past n / test n):", ""]
    for x in w.windows:
        out.append(f"- {x['test']}: " + "; ".join(f"{k} {v[0]} / {v[1]} / {v[2]}" for k, v in x["by_regime"].items()))
    out += ["", "`default` = not enough past trades of that regime. Nothing is applied to the configuration."]
    return "\n".join(out)
