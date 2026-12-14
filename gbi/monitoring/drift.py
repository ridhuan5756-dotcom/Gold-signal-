"""Live-vs-research monitoring: is real signal performance consistent with the out-of-sample research baseline?

Purely diagnostic. It never changes parameters; a DRIFT flag means "re-run research and review", nothing more.
"""
from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np
import pandas as pd

from gbi.database.db import Database


@dataclass(frozen=True)
class DriftStatus:
    model: str
    style: str
    live_n: int
    live_mean: float
    baseline_mean: float | None
    status: str  # COLLECTING | NO BASELINE | SYNTHETIC BASELINE | OK | DRIFT
    message: str


def latest_baselines(db: Database) -> dict[tuple[str, str], dict]:
    rows = db.con.execute("SELECT model, style, metrics_json FROM backtest_runs ORDER BY id").fetchall()
    out: dict[tuple[str, str], dict] = {}
    for r in rows:  # later rows overwrite earlier ones => latest per (model, style)
        try:
            m = json.loads(r["metrics_json"])
        except Exception:
            continue
        if "oos" in m and "boot" in m:
            out[(r["model"], r["style"])] = m
    return out


def evaluate_drift(db: Database, min_live: int = 20, z_flag: float = 2.0) -> list[DriftStatus]:
    live = db.outcomes_df()
    base = latest_baselines(db)
    keys = sorted(set(base) | (set(map(tuple, live[["model", "style"]].drop_duplicates().to_numpy())) if len(live) else set()))
    out: list[DriftStatus] = []
    for model, style in keys:
        g = live[(live["model"] == model) & (live["style"] == style)] if len(live) else live
        r = g["r_multiple"].astype(float).to_numpy() if len(g) else np.array([])
        n, mean = len(r), float(r.mean()) if len(r) else float("nan")
        b = base.get((model, style))
        if n < min_live:
            out.append(DriftStatus(model, style, n, mean, None, "COLLECTING", f"{n}/{min_live} closed live signals - too few to judge"))
            continue
        if b is None:
            out.append(DriftStatus(model, style, n, mean, None, "NO BASELINE", "no stored research baseline; run `main.py research` on real data"))
            continue
        bm = float(b["boot"]["mean"])
        if b.get("synthetic"):
            out.append(DriftStatus(model, style, n, mean, bm, "SYNTHETIC BASELINE", "baseline came from synthetic data - not comparable to live results"))
            continue
        se = r.std(ddof=1) / np.sqrt(n) if n > 1 else float("nan")
        z = (mean - bm) / se if se and se == se and se > 0 else 0.0
        edge = "baseline verdict: " + str(b.get("verdict", "?"))
        if z <= -z_flag:
            out.append(DriftStatus(model, style, n, mean, bm, "DRIFT", f"live mean {mean:+.2f}R is {abs(z):.1f} SE below research OOS {bm:+.2f}R ({edge}) - review, do not auto-change"))
        else:
            out.append(DriftStatus(model, style, n, mean, bm, "OK", f"live {mean:+.2f}R vs research OOS {bm:+.2f}R (z={z:+.1f}); {edge}"))
    return out


def grade_calibration(db: Database, min_n: int = 10) -> tuple[pd.DataFrame, str]:
    """Do higher grades actually perform better live? (A+ should beat A should beat B.)"""
    df = db.outcomes_df()
    if df.empty:
        return pd.DataFrame(), "no closed live signals yet"
    g = df.groupby("grade")["r_multiple"].agg(["count", "mean"]).rename(columns={"count": "n", "mean": "mean_r"})
    order = [x for x in ("A+", "A", "B") if x in g.index and g.loc[x, "n"] >= min_n]
    if len(order) < 2:
        return g, f"need >= {min_n} closed signals in at least two grades to judge calibration"
    means = [g.loc[x, "mean_r"] for x in order]
    ok = all(a >= b for a, b in zip(means, means[1:]))
    return g, ("grades are ordered as intended (higher grade => higher mean R)" if ok
               else "WARNING: grades do NOT separate outcomes - the confidence score is not predictive; do not size by grade")


def render_drift(db: Database, min_live: int = 20) -> str:
    L = ["LIVE vs RESEARCH MONITOR (diagnostic only; never changes settings)", "=" * 64]
    st = evaluate_drift(db, min_live)
    if not st:
        L.append("nothing to compare yet (no baselines and no closed live signals)")
    for s in st:
        L.append(f"{s.model:<9} {s.style:<8} [{s.status}] n={s.live_n}  {s.message}")
    g, msg = grade_calibration(db)
    L += ["", "Grade calibration: " + msg]
    if len(g):
        L.append(g.round(3).to_string())
    return "\n".join(L)
