"""Walk-forward re-optimisation.

For every rolling window: pick parameters using ONLY trades that were entered and exited inside the TRAIN span,
then record how those parameters performed on the immediately following (never-seen) TEST span. Test spans are
stitched into one out-of-sample series and compared with the fixed default parameters on the same spans.

Output is research evidence only. Nothing here modifies configuration (see promotion_gate / DECISIONS D14).
"""
from __future__ import annotations

import copy
import itertools
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from gbi.backtesting.engine import run_backtest
from gbi.backtesting.metrics import bootstrap_expectancy, compute_metrics, trades_df
from gbi.config.settings import AppConfig
from gbi.core import Style, Timeframe
from gbi.research_engine.validation import select_trades, walk_forward_windows
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames

DEFAULT_GRID: dict[str, list] = {
    "bbma.touch_tol_atr": [0.10, 0.15, 0.25],
    "bbma.mhv_window": [6, 10, 15],
    "levels.sl_atr_buffer": [0.15, 0.25, 0.40],
}


def apply_params(app: AppConfig, params: dict[str, Any]) -> AppConfig:
    """Return a deep copy of `app` with dotted keys ('section.field') overridden."""
    a = copy.deepcopy(app)
    for key, val in params.items():
        section, name = key.split(".", 1)
        obj = getattr(a, section)
        if not hasattr(obj, name):
            raise ValueError(f"Unknown parameter {key!r}")
        setattr(obj, name, val)
    return a


def score_trades(r: np.ndarray, min_trades: int) -> float:
    """Selection score on TRAIN data only: mean R minus one standard error (penalises small samples).
    -inf if fewer than `min_trades`, so thin-sample combos can never win."""
    if len(r) < max(min_trades, 2):
        return float("-inf")
    return float(r.mean() - r.std(ddof=1) / np.sqrt(len(r)))


def select_best(train_r: dict[tuple, np.ndarray], min_trades: int, default_key: tuple) -> tuple[tuple, float, bool]:
    """Pick the best combo by train score. If none has enough trades, keep the defaults (flagged)."""
    scored = {k: score_trades(v, min_trades) for k, v in train_r.items()}
    best = max(scored, key=lambda k: (scored[k], k == default_key))  # ties -> prefer defaults
    if scored[best] == float("-inf"):
        return default_key, float("-inf"), True
    return best, scored[best], False


@dataclass
class WindowResult:
    train: tuple[pd.Timestamp, pd.Timestamp]
    test: tuple[pd.Timestamp, pd.Timestamp]
    chosen: dict[str, Any]
    fell_back_to_default: bool
    train_n: int
    train_exp_r: float
    test_n: int
    test_exp_r: float
    default_test_n: int
    default_test_exp_r: float


@dataclass
class WalkForwardResult:
    model: str
    style: str
    grid: dict[str, list]
    n_combos: int
    windows: list[WindowResult] = field(default_factory=list)
    oos_trades: pd.DataFrame = field(default_factory=pd.DataFrame)
    default_oos_trades: pd.DataFrame = field(default_factory=pd.DataFrame)
    oos_metrics: dict = field(default_factory=dict)
    default_metrics: dict = field(default_factory=dict)
    oos_boot: dict = field(default_factory=dict)
    default_boot: dict = field(default_factory=dict)
    verdict: str = ""
    param_stability: dict[str, dict[Any, int]] = field(default_factory=dict)


def _run_all_combos(raw, app, model, style, grid, news):
    """One full backtest per grid combination (+ the current defaults). Returns keys, combos, default_key, trades-by-combo."""
    keys = list(grid)
    combos = list(itertools.product(*[grid[k] for k in keys]))
    default_key = tuple(getattr(getattr(app, k.split(".")[0]), k.split(".")[1]) for k in keys)
    if default_key not in combos:
        combos.append(default_key)
    all_trades: dict[tuple, pd.DataFrame] = {}
    for combo in combos:
        a = apply_params(app, dict(zip(keys, combo)))
        frames = prepare_frames(raw, a)
        all_trades[combo] = trades_df(run_backtest(build_strategy(model, a), resolve_style(a, style), frames, a, news=news))
    return keys, combos, default_key, all_trades


def walk_forward_optimise(raw: dict[Timeframe, pd.DataFrame], app: AppConfig, model: str, style: Style,
                          grid: dict[str, list] | None = None, train: pd.Timedelta | None = None,
                          test: pd.Timedelta | None = None, step: pd.Timedelta | None = None,
                          min_train_trades: int | None = None, news=None) -> WalkForwardResult:
    grid = grid or DEFAULT_GRID
    rs = resolve_style(app, style)
    base_idx = raw[rs.base_tf].index
    start, end = base_idx[0], base_idx[-1] + rs.base_tf.delta
    span = end - start
    train, test = train or span / 3, test or span / 6
    min_n = min_train_trades or max(10, app.research.min_trades // 2)

    keys, combos, default_key, all_trades = _run_all_combos(raw, app, model, style, grid, news)

    res = WalkForwardResult(model, style.value, grid, len(combos))
    chosen_t, default_t = [], []
    for tr_span, te_span in walk_forward_windows(start, end, train, test, step):
        train_r = {c: (select_trades(t, tr_span)["r"].to_numpy() if len(t) else np.array([])) for c, t in all_trades.items()}
        best, _, fell = select_best(train_r, min_n, default_key)
        t_best = select_trades(all_trades[best], te_span) if len(all_trades[best]) else all_trades[best]
        t_def = select_trades(all_trades[default_key], te_span) if len(all_trades[default_key]) else all_trades[default_key]
        chosen_t.append(t_best)
        default_t.append(t_def)
        trn = train_r[best]
        res.windows.append(WindowResult(
            tr_span, te_span, dict(zip(keys, best)), fell, len(trn), float(trn.mean()) if len(trn) else float("nan"),
            len(t_best), float(t_best["r"].mean()) if len(t_best) else float("nan"),
            len(t_def), float(t_def["r"].mean()) if len(t_def) else float("nan")))

    def stitch(parts: list[pd.DataFrame]) -> pd.DataFrame:
        parts = [p for p in parts if len(p)]
        return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()

    res.oos_trades, res.default_oos_trades = stitch(chosen_t), stitch(default_t)
    cfg = app.research
    for attr_m, attr_b, df in (("oos_metrics", "oos_boot", res.oos_trades), ("default_metrics", "default_boot", res.default_oos_trades)):
        setattr(res, attr_m, compute_metrics(df) if len(df) else {"trades": 0})
        setattr(res, attr_b, bootstrap_expectancy(df["r"].to_numpy() if len(df) else np.array([]),
                                                  cfg.bootstrap_n, cfg.seed, cfg.alpha))
    for k in keys:
        counts: dict[Any, int] = {}
        for w in res.windows:
            counts[w.chosen[k]] = counts.get(w.chosen[k], 0) + 1
        res.param_stability[k] = counts
    res.verdict = _verdict(res, app)
    return res


def _verdict(res: WalkForwardResult, app: AppConfig) -> str:
    m, b = res.oos_metrics, res.oos_boot
    n = m.get("trades", 0)
    if n < app.research.min_trades:
        return f"INSUFFICIENT DATA (stitched OOS n={n} < {app.research.min_trades})"
    if m["expectancy_r"] > 0 and m["profit_factor"] > 1 and b["lo"] > 0 and b["p_value"] < app.research.alpha:
        beats = res.oos_boot["mean"] > res.default_boot["mean"]
        return "WF EDGE SUPPORTED" + (" (re-optimisation beats fixed defaults OOS)" if beats else " (but NOT better than fixed defaults - re-optimisation adds nothing)")
    if m["expectancy_r"] > 0:
        return "POSITIVE BUT NOT STATISTICALLY SIGNIFICANT"
    return "NO EDGE (stitched OOS expectancy <= 0)"


def render_markdown(r: WalkForwardResult, data_label: str, synthetic: bool) -> str:
    f = lambda x, p=3: "n/a" if x != x else f"{x:+.{p}f}"
    L = [f"# Walk-forward re-optimisation: {r.model} / {r.style}", ""]
    if synthetic:
        L += ["> **SYNTHETIC DATA** - pipeline demonstration only, not evidence about real XAUUSD.", ""]
    L += [f"- Data: {data_label}", f"- Grid ({r.n_combos} combinations): `{r.grid}`",
          "- Per window: parameters chosen on TRAIN trades only (score = mean R - 1 SE, min-trade floor, ties -> defaults); "
          "evaluated on the next unseen TEST span; trades straddling span borders are purged.", "",
          "| # | Test span | Chosen params | Train n / exp R | OOS n / exp R | Defaults OOS n / exp R |", "|---|---|---|---|---|---|"]
    for i, w in enumerate(r.windows, 1):
        fb = " (fallback: defaults)" if w.fell_back_to_default else ""
        L.append(f"| {i} | {w.test[0]:%Y-%m-%d}..{w.test[1]:%Y-%m-%d} | {w.chosen}{fb} | {w.train_n} / {f(w.train_exp_r)} | "
                 f"{w.test_n} / {f(w.test_exp_r)} | {w.default_test_n} / {f(w.default_test_exp_r)} |")
    om, dm = r.oos_metrics, r.default_metrics
    L += ["", "## Stitched out-of-sample result", "", "| Variant | Trades | Win% | PF | Mean R | 95% CI | p (H0 <= 0) |", "|---|---|---|---|---|---|---|"]
    for name, m, b in (("Re-optimised", om, r.oos_boot), ("Fixed defaults", dm, r.default_boot)):
        if m.get("trades", 0) == 0:
            L.append(f"| {name} | 0 | - | - | - | - | - |")
        else:
            L.append(f"| {name} | {m['trades']} | {m['win_rate']:.0%} | {m['profit_factor']:.2f} | {f(b['mean'])} | [{f(b['lo'])}, {f(b['hi'])}] | {b['p_value']:.3f} |")
    L += ["", f"**Verdict:** {r.verdict}", "", "## Parameter stability (how often each value was chosen)", ""]
    for k, c in r.param_stability.items():
        L.append(f"- `{k}`: " + ", ".join(f"{v}: {n}x" for v, n in sorted(c.items(), key=lambda x: -x[1])))
    L += ["", "Unstable choices (no value dominating) suggest the optimiser is fitting noise.", "",
          "## Caveats", "- Searching many combinations per window can still pick lucky parameters; only the stitched OOS result above is an honest estimate.",
          "- Risk-gate state (daily caps) is simulated continuously over the full history, not reset per window.",
          "- Report only: no parameter is applied automatically. Any change needs the promotion gate plus owner approval."]
    return "\n".join(L)
