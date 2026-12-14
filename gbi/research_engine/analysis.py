"""Learning-from-outcomes: finds recurring weaknesses. Produces recommendations only."""
from __future__ import annotations

import pandas as pd

from gbi.backtesting.metrics import breakdown


def weaknesses(trades: pd.DataFrame, min_n: int = 20) -> list[str]:
    out: list[str] = []
    if trades.empty:
        return ["No trades to analyse."]
    t = trades.copy()
    t["hour"] = pd.to_datetime(t["entry_time"]).dt.hour
    for col in ("setup", "regime", "direction", "grade", "hour", "exit_reason"):
        b = breakdown(t, col)
        for _, r in b.iterrows():
            if r["trades"] >= min_n and r["expectancy_r"] < -0.2:
                out.append(f"{col}={r[col]}: n={int(r['trades'])}, expectancy {r['expectancy_r']:+.2f}R "
                           f"- candidate for exclusion/tightening (hypothesis only; re-validate out-of-sample)")
    return out or ["No recurring weakness above the evidence threshold."]
