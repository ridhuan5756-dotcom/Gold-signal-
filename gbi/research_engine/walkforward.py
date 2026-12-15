"""Walk-forward re-optimisation: pick parameters on each past window, score them on the window that follows.

Report only. Production settings are never changed here.
"""
from __future__ import annotations

import copy
import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from gbi.backtesting.engine import run_backtest
from gbi.backtesting.metrics import bootstrap_expectancy, trades_df
from gbi.config.settings import AppConfig
from gbi.core import Style, Timeframe
from gbi.research_engine.validation import select_trades, walk_forward_windows
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames

_LEVELS = {("levels", "sl_lookback"): [3, 5, 10], ("levels", "min_sl_atr"): [0.5, 1.0, 1.5]}
# kept deliberately small: every extra combination is another chance to fit noise
GRIDS: dict[str, dict[tuple[str, str], list]] = {
    "A_BBMA": {("bbma", "mhv_window"): [8, 10, 14], ("bbma", "reentry_window"): [20, 30, 40]},
    "B_HYBRID": {("bbma", "reentry_window"): [20, 30, 40], ("smc", "sweep_window"): [5, 10, 20]},
    "C_SMC": {("smc", "sweep_window"): [5, 10, 20], ("smc", "pivot_left"): [2, 3, 5]},
    "D_ASIA": _LEVELS,
    "E_PULLBACK": _LEVELS,
    "F_SWEEP": _LEVELS,
}


@dataclass
class WalkForward:
    model: str
    style: str
    windows: list[dict]
    optimised: np.ndarray  # out-of-sample R using the parameters chosen per window
    default: np.ndarray    # out-of-sample R over the same windows with the configured parameters
    verdict: str = ""      # what the re-optimised out-of-sample trades support


def parameter_runs(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                   grid: dict[tuple[str, str], list], news=None) -> list[tuple[dict, pd.DataFrame]]:
    """One full backtest per parameter set: [(changed parameters, trades)]. The configured set comes first."""
    keys = list(grid)
    cache: dict[str, dict] = {}

    def backtest(a: AppConfig) -> pd.DataFrame:
        prepared = repr((a.bbma, a.smc))  # only these change the indicator / structure columns
        if prepared not in cache:
            cache[prepared] = prepare_frames(raw, a)
        return trades_df(run_backtest(build_strategy(model, a), resolve_style(a, style), cache[prepared], a, news=news))

    runs = [({}, backtest(app))]  # the configured parameters, also the fallback
    for combo in itertools.product(*(grid[k] for k in keys)):
        a = copy.deepcopy(app)
        for (section, name), value in zip(keys, combo):
            setattr(getattr(a, section), name, value)
        runs.append(({f"{s}.{n}": v for (s, n), v in zip(keys, combo)}, backtest(a)))
    return runs


def pick_on_past(past: list[pd.DataFrame], min_train: int) -> tuple[int, float]:
    """Index of the set with the best mean R among those with enough past trades; 0 (configured) if none."""
    best, best_score = 0, -np.inf
    for i, t in enumerate(past):
        if len(t) >= min_train and t["r"].mean() > best_score:
            best, best_score = i, t["r"].mean()
    return best, best_score


def windows_for(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, style: Style,
                train: pd.Timedelta | None = None, test: pd.Timedelta | None = None) -> list:
    base_tf = resolve_style(app, style).base_tf
    start, end = raw[base_tf].index[0], raw[base_tf].index[-1] + base_tf.delta
    span = end - start
    test = test or span / 6
    return walk_forward_windows(start, end, train=train or span / 3, test=test, step=test)


def evidence(r: np.ndarray, app: AppConfig) -> str:
    """What the out-of-sample trades support. Never claims an edge the sample cannot carry."""
    if len(r) < app.research.min_trades:
        return f"INSUFFICIENT DATA (n={len(r)} < {app.research.min_trades})"
    b = bootstrap_expectancy(r, app.research.bootstrap_n, app.research.seed, app.research.alpha)
    if b["mean"] <= 0:
        return f"NO EDGE (mean {b['mean']:+.3f}R)"
    ok = b["lo"] > 0 and b["p_value"] < app.research.alpha
    return (f"{'POSITIVE' if ok else 'POSITIVE BUT NOT SIGNIFICANT'} (mean {b['mean']:+.3f}R, "
            f"{1 - app.research.alpha:.0%} CI {b['lo']:+.3f}..{b['hi']:+.3f}, p={b['p_value']:.3f})")


def walk_forward_optimise(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                          grid: dict[tuple[str, str], list] | None = None, min_train: int = 20,
                          train: pd.Timedelta | None = None, test: pd.Timedelta | None = None, news=None) -> WalkForward:
    runs = parameter_runs(raw, app, model, style, GRIDS[model] if grid is None else grid, news)
    windows, chosen_r, default_r = [], [], []
    for train_span, test_span in windows_for(raw, app, style, train, test):
        best, best_score = pick_on_past([select_trades(t, train_span) if len(t) else t for _, t in runs], min_train)
        params, trades = runs[best]
        out = select_trades(trades, test_span) if len(trades) else trades
        base = select_trades(runs[0][1], test_span) if len(runs[0][1]) else runs[0][1]
        chosen_r += list(out["r"]) if len(out) else []
        default_r += list(base["r"]) if len(base) else []
        windows.append({"test": f"{test_span[0]:%Y-%m-%d}..{test_span[1]:%Y-%m-%d}", "params": params or "default",
                        "train_exp": best_score if best_score > -np.inf else float("nan"), "n": len(out),
                        "test_exp": float(out["r"].mean()) if len(out) else float("nan")})
    optimised = np.array(chosen_r, float)
    return WalkForward(model, style.value, windows, optimised, np.array(default_r, float), evidence(optimised, app))


def render(w: WalkForward) -> str:
    def line(name: str, r: np.ndarray) -> str:
        return f"- {name}: {len(r)} trades, {r.mean():+.3f}R each, {r.sum():+.1f}R total" if len(r) else f"- {name}: no trades"

    out = [f"# Walk-forward re-optimisation: {w.model} {w.style}", "",
           "| Test window | Chosen on the past | Past R | Trades | Out-of-sample R |", "|---|---|---|---|---|"]
    for x in w.windows:
        out.append(f"| {x['test']} | {x['params']} | {x['train_exp']:+.3f} | {x['n']} | {x['test_exp']:+.3f} |")
    out += ["", line("Re-optimised", w.optimised), line("Configured parameters", w.default),
            *([f"- Re-optimised evidence: {w.verdict}"] if w.verdict else []), "",
            "A large gap between past R and out-of-sample R means the optimiser is fitting noise. "
            "Nothing is applied to the configuration."]
    return "\n".join(out)
