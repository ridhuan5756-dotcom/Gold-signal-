"""Model A vs B vs C comparison under IDENTICAL data, costs, risk rules and split."""
from __future__ import annotations

import copy
import itertools
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from gbi.backtesting.engine import run_backtest
from gbi.backtesting.metrics import bootstrap_expectancy, breakdown, compute_metrics, trades_df
from gbi.config.settings import AppConfig
from gbi.core import Style, Timeframe
from gbi.research_engine.validation import Segments, chronological_split, select_trades, walk_forward_windows
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames


@dataclass
class CellResult:
    model: str
    style: str
    trades_all: pd.DataFrame
    seg: dict[str, dict]
    test_boot: dict
    cost_sens: dict[str, float]
    walk_forward: list[dict]
    verdict: str = ""


@dataclass
class Comparison:
    data_label: str
    ranges: dict[str, tuple[pd.Timestamp, pd.Timestamp]] = field(default_factory=dict)
    segments: dict[str, Segments] = field(default_factory=dict)
    cells: list[CellResult] = field(default_factory=list)
    recommendation: dict[str, str] = field(default_factory=dict)
    news_label: str = "NOT APPLIED (no historical calendar supplied)"
    spread_label: str = ""


def _spread_label(frames: dict, app: AppConfig) -> str:
    base = frames[Timeframe.parse(app.scalping.base_tf)].df
    if "spread" in base.columns and app.costs.bar_spread_mult > 0:
        return (f"per-bar recorded spread where above the {app.costs.spread} floor (median "
                f"{base['spread'].median():.2f}) + slippage {app.costs.slippage}")
    return f"constant spread {app.costs.spread} + slippage {app.costs.slippage} (no per-bar spread in the data)"


def _frames(raw: dict[Timeframe, pd.DataFrame], app: AppConfig):
    return prepare_frames(raw, app)


def run_comparison(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, data_label: str,
                   cost_multipliers: tuple[float, ...] = (0.0, 1.0, 2.0, 3.0), news=None) -> Comparison:
    frames = _frames(raw, app)
    cmp = Comparison(data_label)
    cmp.spread_label = _spread_label(frames, app)
    if news is not None and news.events is not None and len(news.events):
        t = news.events["time_utc"]
        cmp.news_label = f"APPLIED from a historical calendar ({t.min():%Y-%m-%d}..{t.max():%Y-%m-%d}); other dates NOT checked"
    n_tests = len(app.enabled_models) * len(app.enabled_styles)
    for style_name in app.enabled_styles:
        style = resolve_style(app, Style(style_name))
        base_idx = frames[style.base_tf].df.index
        start, end = base_idx[0], base_idx[-1] + style.base_tf.delta
        seg = chronological_split(start, end, app.research.train_frac, app.research.val_frac)
        cmp.ranges[style_name], cmp.segments[style_name] = (start, end), seg
        for model in app.enabled_models:
            all_t = trades_df(run_backtest(build_strategy(model, app), style, frames, app, news=news))
            segs = {k: compute_metrics(select_trades(all_t, getattr(seg, k))) for k in ("train", "val", "test")} if len(all_t) else {k: {"trades": 0} for k in ("train", "val", "test")}
            test_df = select_trades(all_t, seg.test) if len(all_t) else all_t
            boot = bootstrap_expectancy(test_df["r"].to_numpy() if len(test_df) else np.array([]),
                                        app.research.bootstrap_n, app.research.seed, app.research.alpha)
            cs: dict[str, float] = {}
            for mult in cost_multipliers:
                a2 = copy.deepcopy(app)
                a2.costs.spread *= mult
                a2.costs.slippage *= mult
                a2.costs.bar_spread_mult *= mult
                t2 = trades_df(run_backtest(build_strategy(model, a2), style, frames, a2, news=news))
                tt = select_trades(t2, seg.test) if len(t2) else t2
                cs[f"x{mult:g}"] = float(tt["r"].mean()) if len(tt) else float("nan")
            wf = _walk_forward(all_t, start, end)
            cell = CellResult(model, style_name, all_t, segs, boot, cs, wf)
            cell.verdict = verdict(cell, app, n_tests)
            cmp.cells.append(cell)
    for style_name in app.enabled_styles:
        cmp.recommendation[style_name] = recommend(cmp.cells, style_name)
    return cmp


def _walk_forward(t: pd.DataFrame, start, end) -> list[dict]:
    span = end - start
    wins = walk_forward_windows(start, end, train=span / 3, test=span / 6, step=span / 6)
    out = []
    for (tr, te) in wins:
        d = select_trades(t, te) if len(t) else t
        out.append({"window": f"{te[0]:%Y-%m-%d}..{te[1]:%Y-%m-%d}", "trades": len(d), "expectancy_r": float(d["r"].mean()) if len(d) else float("nan")})
    return out


def verdict(c: CellResult, app: AppConfig, n_tests: int) -> str:
    """Statistical-evidence gate. Bonferroni-adjusted over the number of cells compared."""
    m = c.seg["test"]
    n = m.get("trades", 0)
    if n < app.research.min_trades:
        return f"INSUFFICIENT DATA (n={n} < {app.research.min_trades})"
    adj_alpha = app.research.alpha / n_tests
    if m["expectancy_r"] > 0 and m["profit_factor"] > 1 and c.test_boot["lo"] > 0 and c.test_boot["p_value"] < adj_alpha:
        return "EDGE SUPPORTED (OOS, after costs, multiple-comparison adjusted)"
    if m["expectancy_r"] > 0:
        return "POSITIVE BUT NOT STATISTICALLY SIGNIFICANT"
    return "NO EDGE (OOS expectancy <= 0)"


def recommend(cells: list[CellResult], style: str) -> str:
    sup = [c for c in cells if c.style == style and c.verdict.startswith("EDGE SUPPORTED")]
    if not sup:
        return ("NO MODEL RECOMMENDED: none shows a statistically supported out-of-sample edge after costs. "
                "Do not trade this style on these results.")
    best = max(sup, key=lambda c: c.test_boot["lo"])
    return f"{best.model} (highest lower-95% bound of OOS expectancy: {best.test_boot['lo']:+.3f}R)"


def optimise(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
             grid: dict[str, list], section: str = "bbma") -> pd.DataFrame:
    """Grid search scored on TRAIN, reported on VALIDATION. The untouched TEST segment is never read here.
    Output is a recommendation table only - nothing is applied to production config."""
    base_idx = prepare_frames({Timeframe.parse(app.scalping.base_tf): raw[Timeframe.parse(app.scalping.base_tf)]}, app)
    start = list(base_idx.values())[0].df.index[0]
    end = list(base_idx.values())[0].df.index[-1]
    seg = chronological_split(start, end, app.research.train_frac, app.research.val_frac)
    rows = []
    keys = list(grid)
    for combo in itertools.product(*[grid[k] for k in keys]):
        a = copy.deepcopy(app)
        for k, v in zip(keys, combo):
            setattr(getattr(a, section), k, v)
        frames = prepare_frames(raw, a)
        t = trades_df(run_backtest(build_strategy(model, a), resolve_style(a, style), frames, a))
        tr, va = (compute_metrics(select_trades(t, s)) if len(t) else {"trades": 0} for s in (seg.train, seg.val))
        rows.append({**dict(zip(keys, combo)), "train_n": tr.get("trades", 0), "train_exp_r": tr.get("expectancy_r", np.nan),
                     "val_n": va.get("trades", 0), "val_exp_r": va.get("expectancy_r", np.nan)})
    return pd.DataFrame(rows).sort_values("train_exp_r", ascending=False)
