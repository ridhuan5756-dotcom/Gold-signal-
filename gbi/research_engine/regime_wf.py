"""Regime-conditional walk-forward: choose parameters PER MARKET REGIME inside each window.

Regime = quantitative label stored on every trade at signal time (TREND_UP / TREND_DOWN / RANGE / VOLATILE, see
gbi/indicators/regime.py). For each window and each regime, the best grid combination is selected using only TRAIN trades
of that regime (same one-standard-error score and fallback-to-defaults rule as the global optimiser), then evaluated on
the next unseen TEST span. Three stitched OOS series are compared on the same spans:
  defaults | one globally-optimised set per window | regime-conditional sets.
A regime split divides the sample by ~4, so most regimes will fall back to defaults unless there is a lot of data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from gbi.backtesting.metrics import bootstrap_expectancy, compute_metrics
from gbi.config.settings import AppConfig
from gbi.core import Style, Timeframe
from gbi.research_engine.validation import select_trades, walk_forward_windows
from gbi.research_engine.walkforward import DEFAULT_GRID, _run_all_combos, select_best
from gbi.signal_engine.base import resolve_style

REGIMES = ("TREND_UP", "TREND_DOWN", "RANGE", "VOLATILE")


def drop_overlaps(df: pd.DataFrame) -> pd.DataFrame:
    """Trades from different parameter sets may overlap in time; a real system holds one position per style, so keep
    the earliest-entered trade and skip any that enter before the previous kept trade has exited."""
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
class RegimeChoice:
    chosen: dict[str, Any]
    fell_back: bool
    train_n: int
    test_n: int


@dataclass
class RegimeWindow:
    test: tuple[pd.Timestamp, pd.Timestamp]
    by_regime: dict[str, RegimeChoice]
    global_chosen: dict[str, Any]


@dataclass
class RegimeWFResult:
    model: str
    style: str
    grid: dict[str, list]
    windows: list[RegimeWindow] = field(default_factory=list)
    series: dict[str, pd.DataFrame] = field(default_factory=dict)  # defaults | global | regime
    metrics: dict[str, dict] = field(default_factory=dict)
    boot: dict[str, dict] = field(default_factory=dict)
    verdict: str = ""
    regime_counts: dict[str, int] = field(default_factory=dict)
    overlap_dropped: int = 0


def regime_walk_forward(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                        grid: dict[str, list] | None = None, train: pd.Timedelta | None = None,
                        test: pd.Timedelta | None = None, step: pd.Timedelta | None = None,
                        min_train_trades: int | None = None, min_regime_trades: int | None = None, news=None) -> RegimeWFResult:
    grid = grid or DEFAULT_GRID
    rs = resolve_style(app, style)
    idx = raw[rs.base_tf].index
    start, end = idx[0], idx[-1] + rs.base_tf.delta
    span = end - start
    train, test = train or span / 3, test or span / 6
    min_n = min_train_trades or max(10, app.research.min_trades // 2)
    min_reg = min_regime_trades or max(6, app.research.min_trades // 3)
    keys, combos, default_key, all_trades = _run_all_combos(raw, app, model, style, grid, news)
    res = RegimeWFResult(model, style.value, grid)
    parts: dict[str, list[pd.DataFrame]] = {"defaults": [], "global": [], "regime": []}
    dropped = 0
    for tr_span, te_span in walk_forward_windows(start, end, train, test, step):
        in_train = {c: (select_trades(t, tr_span) if len(t) else t) for c, t in all_trades.items()}
        in_test = {c: (select_trades(t, te_span) if len(t) else t) for c, t in all_trades.items()}
        g_best, _, _ = select_best({c: (d["r"].to_numpy() if len(d) else np.array([])) for c, d in in_train.items()}, min_n, default_key)
        parts["global"].append(in_test[g_best])
        parts["defaults"].append(in_test[default_key])
        by_reg, reg_parts = {}, []
        for reg in REGIMES:
            tr_r = {c: (d.loc[d["regime"] == reg, "r"].to_numpy() if len(d) else np.array([])) for c, d in in_train.items()}
            best, _, fell = select_best(tr_r, min_reg, default_key)
            te = in_test[best]
            te = te[te["regime"] == reg] if len(te) else te
            reg_parts.append(te)
            by_reg[reg] = RegimeChoice(dict(zip(keys, best)), fell, len(tr_r[best]), len(te))
        merged = pd.concat([p for p in reg_parts if len(p)], ignore_index=True) if any(len(p) for p in reg_parts) else pd.DataFrame()
        clean = drop_overlaps(merged)
        dropped += len(merged) - len(clean)
        parts["regime"].append(clean)
        res.windows.append(RegimeWindow(te_span, by_reg, dict(zip(keys, g_best))))
    cfg = app.research
    for name, ps in parts.items():
        ps = [p for p in ps if len(p)]
        df = pd.concat(ps, ignore_index=True) if ps else pd.DataFrame()
        res.series[name] = df
        res.metrics[name] = compute_metrics(df) if len(df) else {"trades": 0}
        res.boot[name] = bootstrap_expectancy(df["r"].to_numpy() if len(df) else np.array([]), cfg.bootstrap_n, cfg.seed, cfg.alpha)
    res.overlap_dropped = dropped
    allt = pd.concat([t for t in all_trades.values() if len(t)], ignore_index=True) if any(len(t) for t in all_trades.values()) else pd.DataFrame()
    res.regime_counts = allt["regime"].value_counts().to_dict() if len(allt) else {}
    res.verdict = _verdict(res, app)
    return res


def _verdict(r: RegimeWFResult, app: AppConfig) -> str:
    m, b = r.metrics["regime"], r.boot["regime"]
    n = m.get("trades", 0)
    if n < app.research.min_trades:
        return f"INSUFFICIENT DATA (stitched OOS n={n} < {app.research.min_trades})"
    sig = m["expectancy_r"] > 0 and m["profit_factor"] > 1 and b["lo"] > 0 and b["p_value"] < app.research.alpha
    beats = b["mean"] > r.boot["defaults"]["mean"] and b["mean"] > r.boot["global"]["mean"]
    if sig and beats:
        return "REGIME-CONDITIONAL EDGE SUPPORTED (and beats defaults and global optimisation OOS)"
    if sig:
        return "EDGE SUPPORTED but regime conditioning does NOT beat defaults/global optimisation - keep it simple"
    if m["expectancy_r"] > 0:
        return "POSITIVE BUT NOT STATISTICALLY SIGNIFICANT"
    return "NO EDGE (stitched OOS expectancy <= 0)"


def render_markdown(r: RegimeWFResult, data_label: str, synthetic: bool) -> str:
    f = lambda x, p=3: "n/a" if x != x else f"{x:+.{p}f}"
    L = [f"# Regime-conditional walk-forward: {r.model} / {r.style}", ""]
    if synthetic:
        L += ["> **SYNTHETIC DATA** - pipeline demonstration only, not evidence about real XAUUSD.", ""]
    L += [f"- Data: {data_label}", f"- Grid: `{r.grid}`",
          f"- All-trade regime mix (all parameter sets pooled): {r.regime_counts}", "",
          "| Variant | Trades | Win% | PF | Mean R | 95% CI | p (H0 <= 0) |", "|---|---|---|---|---|---|---|"]
    names = {"defaults": "Fixed defaults", "global": "Global re-optimisation", "regime": "Regime-conditional"}
    for k, label in names.items():
        m, b = r.metrics[k], r.boot[k]
        if m.get("trades", 0) == 0:
            L.append(f"| {label} | 0 | - | - | - | - | - |")
        else:
            L.append(f"| {label} | {m['trades']} | {m['win_rate']:.0%} | {m['profit_factor']:.2f} | {f(b['mean'])} | [{f(b['lo'])}, {f(b['hi'])}] | {b['p_value']:.3f} |")
    L += ["", f"**Verdict:** {r.verdict}", "", "## Choices per window (regime: params / train n / test n; `default*` = fell back for lack of data)", ""]
    for i, w in enumerate(r.windows, 1):
        L.append(f"**Window {i} ({w.test[0]:%Y-%m-%d}..{w.test[1]:%Y-%m-%d})**")
        for reg, c in w.by_regime.items():
            L.append(f"- {reg}: {'default*' if c.fell_back else c.chosen} / {c.train_n} / {c.test_n}")
    fb = sum(c.fell_back for w in r.windows for c in w.by_regime.values())
    tot = sum(len(w.by_regime) for w in r.windows)
    L += ["", f"Fallbacks to defaults: {fb}/{tot} regime-window choices. A high share means there is not enough data to condition on regime.",
          f"Overlapping trades removed when merging regime choices: {r.overlap_dropped}.", "",
          "## Caveats",
          "- Regime-conditional trades come from different parameter sets run independently; merging them and removing overlaps is an approximation of a live system that would switch parameters by current regime.",
          "- Regime is classified from the base-timeframe bar at signal time using only past data; classification thresholds (ER 0.35, ATR ratio 2.0) are themselves untuned assumptions.",
          "- Report only: nothing is applied automatically."]
    return "\n".join(L)
