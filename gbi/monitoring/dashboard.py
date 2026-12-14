"""Basic text performance dashboard from the signal database."""
from __future__ import annotations

from gbi.backtesting.metrics import compute_metrics
from gbi.database.db import Database


def render_dashboard(db: Database) -> str:
    out = ["GOLD BBMA INTELLIGENCE - live signal performance (from recorded outcomes)", "=" * 64]
    n_open = len(db.open_signals())
    total = db.con.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
    n_cancel = db.con.execute("SELECT COUNT(*) FROM signal_events WHERE event='CANCELLED'").fetchone()[0]
    out.append(f"Signals recorded: {total}   Open: {n_open}   Cancelled: {n_cancel} (cancelled signals are excluded from performance stats)")
    df = db.outcomes_df()
    if df.empty:
        out.append("No closed signals yet - nothing to evaluate. (Small samples prove nothing.)")
        return "\n".join(out)
    df = df.rename(columns={"r_multiple": "r"})
    df["bars_held"], df["rr_planned"], df["tp1_hit"] = 0, 0, False
    for key in ("model", "style"):
        out.append(f"\nBy {key}:")
        for k, g in df.groupby(key):
            m = compute_metrics(g)
            out.append(f"  {k:<10} n={m['trades']:<4} win={m['win_rate']:.0%} PF={m['profit_factor']:.2f} exp={m['expectancy_r']:+.2f}R maxDD={m['max_drawdown_r']:.1f}R")
    return "\n".join(out)
