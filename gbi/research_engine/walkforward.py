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
from gbi.backtesting.metrics import trades_df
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


def walk_forward_optimise(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                          grid: dict[tuple[str, str], list] | None = None, min_train: int = 20) -> WalkForward:
    grid = GRIDS[model] if grid is None else grid
    keys = list(grid)
    cache: dict[str, dict] = {}

    def backtest(a: AppConfig) -> pd.DataFrame:
        prepared = repr((a.bbma, a.smc))  # only these change the indicator / structure columns
        if prepared not in cache:
            cache[prepared] = prepare_frames(raw, a)
        return trades_df(run_backtest(build_strategy(model, a), resolve_style(a, style), cache[prepared], a))

    runs = [({}, backtest(app))]  # the configured parameters, also the fallback
    for combo in itertools.product(*(grid[k] for k in keys)):
        a = copy.deepcopy(app)
        for (section, name), value in zip(keys, combo):
            setattr(getattr(a, section), name, value)
        runs.append(({f"{s}.{n}": v for (s, n), v in zip(keys, combo)}, backtest(a)))

    base_tf = resolve_style(app, style).base_tf
    start, end = raw[base_tf].index[0], raw[base_tf].index[-1] + base_tf.delta
    span = end - start
    windows, chosen_r, default_r = [], [], []
    for train, test in walk_forward_windows(start, end, train=span / 3, test=span / 6, step=span / 6):
        best, best_score = 0, -np.inf
        for i, (_, t) in enumerate(runs):
            past = select_trades(t, train) if len(t) else t
            if len(past) >= min_train and past["r"].mean() > best_score:
                best, best_score = i, past["r"].mean()
        params, trades = runs[best]
        out = select_trades(trades, test) if len(trades) else trades
        base = select_trades(runs[0][1], test) if len(runs[0][1]) else runs[0][1]
        chosen_r += list(out["r"]) if len(out) else []
        default_r += list(base["r"]) if len(base) else []
        windows.append({"test": f"{test[0]:%Y-%m-%d}..{test[1]:%Y-%m-%d}", "params": params or "default",
                        "train_exp": best_score if best_score > -np.inf else float("nan"), "n": len(out),
                        "test_exp": float(out["r"].mean()) if len(out) else float("nan")})
    return WalkForward(model, style.value, windows, np.array(chosen_r, float), np.array(default_r, float))


def render(w: WalkForward) -> str:
    def line(name: str, r: np.ndarray) -> str:
        return f"- {name}: {len(r)} trades, {r.mean():+.3f}R each, {r.sum():+.1f}R total" if len(r) else f"- {name}: no trades"

    out = [f"# Walk-forward re-optimisation: {w.model} {w.style}", "",
           "| Test window | Chosen on the past | Past R | Trades | Out-of-sample R |", "|---|---|---|---|---|"]
    for x in w.windows:
        out.append(f"| {x['test']} | {x['params']} | {x['train_exp']:+.3f} | {x['n']} | {x['test_exp']:+.3f} |")
    out += ["", line("Re-optimised", w.optimised), line("Configured parameters", w.default), "",
            "A large gap between past R and out-of-sample R means the optimiser is fitting noise. "
            "Nothing is applied to the configuration."]
    return "\n".join(out)
