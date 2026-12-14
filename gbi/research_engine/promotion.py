"""Promotion gate. It only REPORTS whether a candidate passed; it never edits production config."""
from __future__ import annotations

from dataclasses import dataclass

from gbi.research_engine.compare import CellResult


@dataclass(frozen=True)
class GateResult:
    passed: bool
    reasons: tuple[str, ...]
    requires_human_approval: bool = True  # always: promotion is a manual owner action


def promotion_gate(candidate: CellResult, incumbent: CellResult | None, min_trades: int = 30) -> GateResult:
    why = []
    t = candidate.seg["test"]
    if t.get("trades", 0) < min_trades:
        why.append(f"OOS trades {t.get('trades', 0)} < {min_trades}")
    if candidate.test_boot.get("lo", -1) <= 0:
        why.append("OOS expectancy 95% CI includes <= 0")
    if t.get("trades", 0) and t["profit_factor"] <= 1:
        why.append("OOS profit factor <= 1")
    if candidate.cost_sens.get("x2", -1) is not None and not candidate.cost_sens.get("x2", -1) > 0:
        why.append("expectancy not positive at 2x transaction costs")
    if incumbent is not None and candidate.test_boot["mean"] <= incumbent.test_boot["mean"]:
        why.append("does not beat incumbent OOS")
    return GateResult(not why, tuple(why) or ("all gates passed",))
