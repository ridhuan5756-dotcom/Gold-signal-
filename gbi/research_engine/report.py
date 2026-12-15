from __future__ import annotations

from pathlib import Path

import pandas as pd

from gbi.backtesting.metrics import breakdown
from gbi.research_engine.analysis import weaknesses
from gbi.research_engine.compare import Comparison


def _f(x, p=2):
    return "n/a" if x != x else f"{x:+.{p}f}"


def render_markdown(c: Comparison, synthetic: bool) -> str:
    L = ["# Comparative Research Report: " + " vs ".join(dict.fromkeys(x.model for x in c.cells)), ""]
    if synthetic:
        L += ["> **SYNTHETIC DATA.** This run exercises the pipeline only. Nothing here is evidence about real XAUUSD.", ""]
    L += [f"- Data: {c.data_label}",
          f"- Spread model: {c.spread_label}",
          f"- News filter in backtest: {c.news_label}",
          "- Identical data, spread/slippage, risk rules and split for every model. Trades straddling segment borders are purged.",
          "- Statistics in R (1R = initial risk). Verdicts use the OOS segment only, Bonferroni-adjusted across all model x style cells.", ""]
    for style in dict.fromkeys(x.style for x in c.cells):
        (r0, r1), seg = c.ranges[style], c.segments[style]
        L += [f"## {style}", "",
              f"Range {r0:%Y-%m-%d} -> {r1:%Y-%m-%d}. Train ..{seg.train[1]:%Y-%m-%d}; validation ..{seg.val[1]:%Y-%m-%d}; "
              f"**out-of-sample test** ..{seg.test[1]:%Y-%m-%d}", "",
              "| Model | Segment | Trades | Win% | PF | Expectancy R | Max DD R |", "|---|---|---|---|---|---|---|"]
        for x in [y for y in c.cells if y.style == style]:
            for s in ("train", "val", "test"):
                m = x.seg[s]
                if m.get("trades", 0) == 0:
                    L.append(f"| {x.model} | {s} | 0 | - | - | - | - |")
                else:
                    L.append(f"| {x.model} | {s} | {m['trades']} | {m['win_rate']:.0%} | {m['profit_factor']:.2f} | {_f(m['expectancy_r'],3)} | {m['max_drawdown_r']:.1f} |")
        L += ["", "| Model | OOS mean R | 95% CI | p (H0: <=0) | Verdict |", "|---|---|---|---|---|"]
        for x in [y for y in c.cells if y.style == style]:
            b = x.test_boot
            L.append(f"| {x.model} | {_f(b['mean'],3)} | [{_f(b['lo'],3)}, {_f(b['hi'],3)}] | {b['p_value']:.3f} | {x.verdict} |")
        L += ["", "**Transaction-cost sensitivity (OOS expectancy R at cost multiple):**", "", "| Model | " + " | ".join(next(y for y in c.cells if y.style == style).cost_sens) + " |",
              "|---|" + "---|" * len(next(y for y in c.cells if y.style == style).cost_sens)]
        for x in [y for y in c.cells if y.style == style]:
            L.append(f"| {x.model} | " + " | ".join(_f(v, 3) for v in x.cost_sens.values()) + " |")
        L += ["", "**Walk-forward windows (fixed rules, expectancy R per consecutive window):**", ""]
        for x in [y for y in c.cells if y.style == style]:
            L.append(f"- {x.model}: " + ", ".join(f"{w['window']}: n={w['trades']} {_f(w['expectancy_r'])}" for w in x.walk_forward))
        L += ["", f"**Recommendation ({style}):** {c.recommendation[style]}", ""]
    L += ["## Breakdown by setup / regime (all segments pooled; diagnostic, not evidence)", ""]
    for x in c.cells:
        if len(x.trades_all):
            for col in ("setup", "regime"):
                b = breakdown(x.trades_all, col)
                L.append(f"**{x.model} / {x.style} by {col}**\n\n" + b.round(3).to_markdown(index=False) + "\n" if _has_tabulate() else f"**{x.model}/{x.style} by {col}**\n\n```\n{b.round(3).to_string(index=False)}\n```\n")
    L += ["## Recurring weaknesses (hypotheses to re-test, never auto-applied)", ""]
    for x in c.cells:
        for w in weaknesses(x.trades_all):
            L.append(f"- {x.model}/{x.style}: {w}")
    L += ["", "## Caveats", "", "- Candle-based simulation: intrabar order of SL/TP is unknown; SL is assumed first (conservative).",
          "- BBMA rule variants are assumptions (docs/BBMA_RULES.md); a different variant is a different strategy and must be re-tested.",
          "- News filter is not applied in backtests unless a historical calendar is supplied.",
          "- Spread per bar is the recorded one where it exceeds the configured floor; real fills can still be worse.",
          "- Past performance on any dataset does not guarantee future results. The owner makes the final strategy decision."]
    return "\n".join(L)


def _has_tabulate() -> bool:
    try:
        import tabulate  # noqa: F401
        return True
    except ImportError:
        return False


def write_report(c: Comparison, path: str | Path, synthetic: bool) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render_markdown(c, synthetic))
    return p
