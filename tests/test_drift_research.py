import json

import numpy as np
import pandas as pd
import pytest

from main import main
from gbi.core import Direction, Signal, Style, Timeframe, Grade, grade_for
from gbi.database.db import Database
from gbi.monitoring.drift import evaluate_drift, grade_calibration, render_drift
from gbi.research_engine.persist import params_version, save_comparison

T = pd.Timestamp("2026-03-02 12:00", tz="UTC")


def add_live(db, model, style, rs, grade="A", start=0):
    for i, r in enumerate(rs):
        t = T + pd.Timedelta(minutes=15 * (start + i))
        s = Signal(model, "XAUUSD", Style(style), Direction.BUY, "MHV", Timeframe.M15, "H1", "x", "y", 2000 + i, 1997 + i, 2003 + i, 2006 + i,
                   2.0, 70, Grade(grade), t, t + pd.Timedelta(hours=1))
        db.insert_signal(s)
        db.add_event(s.signal_id, "TP2" if r > 0 else "SL", None, "x", t)
        db.record_outcome(s.signal_id, "TP2" if r > 0 else "SL", r, t + pd.Timedelta(minutes=5), False)


def baseline(db, model, style, mean, synthetic=False):
    db.save_backtest(model, style, "real", {}, {"synthetic": synthetic, "oos": {"trades": 40}, "boot": {"mean": mean, "lo": 0.0, "hi": 1.0},
                                                "verdict": "EDGE SUPPORTED"}, [])


def test_collecting_until_enough_live_signals():
    db = Database(); baseline(db, "A_BBMA", "INTRADAY", 0.4); add_live(db, "A_BBMA", "INTRADAY", [1, -1] * 5)
    s = evaluate_drift(db, 20)[0]
    assert s.status == "COLLECTING" and s.live_n == 10


def test_ok_vs_drift_and_synthetic_and_no_baseline():
    rng = np.random.default_rng(1)
    good = list(np.where(rng.random(60) < 0.55, 2.0, -1.0))   # mean ~ +0.65
    bad = list(np.where(rng.random(60) < 0.15, 2.0, -1.0))    # mean ~ -0.55
    db = Database()
    baseline(db, "A_BBMA", "INTRADAY", 0.6); add_live(db, "A_BBMA", "INTRADAY", good)
    baseline(db, "B_HYBRID", "INTRADAY", 0.6); add_live(db, "B_HYBRID", "INTRADAY", bad, start=100)
    baseline(db, "C_SMC", "INTRADAY", 0.6, synthetic=True); add_live(db, "C_SMC", "INTRADAY", good, start=200)
    add_live(db, "D_NONE", "SCALPING", good, start=300)
    st = {s.model: s.status for s in evaluate_drift(db, 20)}
    assert st == {"A_BBMA": "OK", "B_HYBRID": "DRIFT", "C_SMC": "SYNTHETIC BASELINE", "D_NONE": "NO BASELINE"}
    assert "never" in render_drift(db) or "review" in render_drift(db)


def test_latest_baseline_wins():
    db = Database(); baseline(db, "A_BBMA", "INTRADAY", 0.9); baseline(db, "A_BBMA", "INTRADAY", -0.2)
    add_live(db, "A_BBMA", "INTRADAY", [1, -1] * 15)  # mean 0
    s = evaluate_drift(db, 20)[0]
    assert s.baseline_mean == pytest.approx(-0.2)


def test_grade_calibration_detects_inversion_and_order():
    db = Database()
    add_live(db, "A_BBMA", "INTRADAY", [2, 2, -1, 2, 2, -1, 2, 2, -1, 2, 2, 2], "A+", 0)
    add_live(db, "A_BBMA", "INTRADAY", [-1] * 8 + [2] * 4, "B", 100)
    g, msg = grade_calibration(db)
    assert "ordered as intended" in msg
    db2 = Database()
    add_live(db2, "A_BBMA", "INTRADAY", [-1] * 9 + [2] * 3, "A+", 0)
    add_live(db2, "A_BBMA", "INTRADAY", [2, 2, -1, 2, 2, -1, 2, 2, -1, 2, 2, 2], "B", 100)
    assert "do NOT separate" in grade_calibration(db2)[1]
    assert "no closed live" in grade_calibration(Database())[1]


def test_save_comparison_persists_oos_and_params(raw, cfg):
    from gbi.research_engine.compare import run_comparison
    small = {tf: d for tf, d in raw.items()}
    c = run_comparison(small, cfg, "synthetic test", cost_multipliers=(1.0,))
    db = Database()
    ver = save_comparison(db, c, cfg, synthetic=True)
    assert ver == params_version(cfg) and len(ver) == 12
    rows = db.con.execute("SELECT model, style, metrics_json FROM backtest_runs").fetchall()
    assert len(rows) == 6 and all(json.loads(r["metrics_json"])["synthetic"] is True for r in rows)
    assert db.con.execute("SELECT COUNT(*) FROM strategy_params").fetchone()[0] == 1
    save_comparison(db, c, cfg, synthetic=True)  # idempotent params row
    assert db.con.execute("SELECT COUNT(*) FROM strategy_params").fetchone()[0] == 1


def test_cli_drift_and_research(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GBI_DB_PATH", str(tmp_path / "d.db"))
    assert main(["drift"]) == 0 and "nothing to compare" in capsys.readouterr().out
    assert main(["research", "--bars", "6000", "--out-dir", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "nothing applied to production" in out
    rep = next(tmp_path.glob("research_*.md")).read_text()
    assert "SYNTHETIC" in rep and "Live monitoring snapshot" in rep
    assert main(["drift"]) == 0
    assert "SYNTHETIC BASELINE" not in capsys.readouterr().out  # no live signals => nothing to compare (baselines alone are not judged)
