"""Research features ported from main: walk-forward checks, regime choice, research job, spread and news in backtests."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import main
from gbi.backtesting.engine import run_backtest
from gbi.config.settings import load_config
from gbi.core import Direction, Grade, Signal, Style, Timeframe
from gbi.data.sources import CSVSource, resample_ohlcv
from gbi.database.db import Database
from gbi.monitoring.drift import grade_lines
from gbi.news_filter import provider
from gbi.news_filter.calendar import NewsFilter
from gbi.research_engine.regime_wf import REGIMES, drop_overlaps, regime_walk_forward, render
from gbi.research_engine.walkforward import evidence, walk_forward_optimise
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.models import build_strategy

GRID = {("bbma", "mhv_window"): [6, 10], ("levels", "sl_lookback"): [3, 5]}
DAYS = dict(train=pd.Timedelta(days=12), test=pd.Timedelta(days=6))
T = pd.Timestamp("2026-03-02 12:00", tz="UTC")


def upto(raw, cut):
    return {tf: d[d.index + tf.delta <= cut] for tf, d in raw.items()}


def test_walk_forward_choices_never_depend_on_later_data(raw, cfg):
    """Deleting everything after window 2 must not change windows 1-2."""
    cut = raw[Timeframe.M15].index[0] + DAYS["train"] + 2 * DAYS["test"]
    full = walk_forward_optimise(raw, cfg, "A_BBMA", Style.INTRADAY, GRID, min_train=1, **DAYS)
    part = walk_forward_optimise(upto(raw, cut), cfg, "A_BBMA", Style.INTRADAY, GRID, min_train=1, **DAYS)
    assert len(part.windows) == 2 < len(full.windows)
    for a, b in zip(full.windows[:2], part.windows):
        assert (a["params"], a["n"]) == (b["params"], b["n"])
    assert full.verdict.startswith(("INSUFFICIENT", "NO EDGE", "POSITIVE"))


def test_evidence_needs_a_sample(cfg):
    assert evidence(np.ones(3), cfg).startswith("INSUFFICIENT DATA")
    assert evidence(np.tile([-1.0, 0.5], 50), cfg).startswith("NO EDGE")


def test_drop_overlaps_keeps_one_trade_at_a_time():
    h = pd.Timedelta(hours=1)
    df = pd.DataFrame({"entry_time": [T, T + h, T + 3 * h, T + 2 * h],
                       "exit_time": [T + 2 * h, T + 4 * h, T + 5 * h, T + 3 * h], "r": [1, 2, 3, 4]})
    assert list(drop_overlaps(df)["r"]) == [1, 4, 3]
    assert drop_overlaps(pd.DataFrame()).empty


def test_regime_walk_forward_no_lookahead_and_reports(raw, cfg):
    kw = dict(grid=GRID, min_train=2, min_regime=2, **DAYS)
    cut = raw[Timeframe.M15].index[0] + DAYS["train"] + 2 * DAYS["test"]
    full = regime_walk_forward(raw, cfg, "A_BBMA", Style.INTRADAY, **kw)
    part = regime_walk_forward(upto(raw, cut), cfg, "A_BBMA", Style.INTRADAY, **kw)
    assert len(part.windows) == 2 < len(full.windows)
    for a, b in zip(full.windows[:2], part.windows):
        assert set(a["by_regime"]) == set(REGIMES)
        assert a["by_regime"] == b["by_regime"]
    text = render(full)
    assert "Regime-conditional" in text and "Nothing is applied" in text


def with_grade(db, grade, rs, start):
    for i, r in enumerate(rs):
        t = T + pd.Timedelta(minutes=15 * (start + i))
        s = Signal("A_BBMA", "XAUUSD", Style.INTRADAY, Direction.BUY, "MHV", Timeframe.M15, "H1", "x", "y", 2000 + i,
                   1997 + i, 2003 + i, 2009 + i, 3.0, 70, Grade(grade), t, t)
        db.insert_signal(s)
        db.record_outcome(s.signal_id, "TP2" if r > 0 else "SL", r, t, False)


def test_grade_calibration():
    assert grade_lines(Database()) == []
    good, bad = [2, 2, -1] * 4, [-1] * 9 + [2] * 3
    ordered, inverted, thin = Database(), Database(), Database()
    with_grade(ordered, "A+", good, 0), with_grade(ordered, "B", bad, 100)
    with_grade(inverted, "A+", bad, 0), with_grade(inverted, "B", good, 100)
    with_grade(thin, "A", [1, -1], 0)
    assert "susunan gred betul" in grade_lines(ordered)[0]
    assert "tidak membezakan" in grade_lines(inverted)[0]
    assert "belum cukup" in grade_lines(thin)[0]


def test_research_job_writes_dated_report_and_stores_the_settings(tmp_path, monkeypatch, m5):
    csv = tmp_path / "m5.csv"
    m5.iloc[:6000].rename_axis("time").to_csv(csv)
    monkeypatch.setenv("GBI_DB_PATH", str(tmp_path / "r.db"))
    assert main.main(["research", "--csv", str(csv), "--out-dir", str(tmp_path)]) == 0
    text = next(tmp_path.glob("research_*.md")).read_text()
    assert "Live results against this research" in text and "News filter in backtest: NOT APPLIED" in text
    db = Database(tmp_path / "r.db")
    assert db.con.execute("SELECT COUNT(*) FROM strategy_params").fetchone()[0] == 1
    assert "params_version" in db.con.execute("SELECT params_json FROM backtest_runs").fetchone()[0]


def test_csv_spread_units_and_resampling(tmp_path):
    idx = pd.date_range("2024-01-01", periods=24, freq="5min", tz="UTC")
    df = pd.DataFrame({"time": idx, "open": 2000.0, "high": 2001.0, "low": 1999.0, "close": 2000.5, "volume": 1,
                       "spread": 30.0})
    df.loc[:2, "spread"] = np.nan  # a whole M15 bar without a spread must survive resampling
    path = tmp_path / "x.csv"
    df.to_csv(path, index=False)
    points = CSVSource(path, Timeframe.M5, spread_point=0.01).candles(Timeframe.M15)
    assert len(points) == 8 and points["spread"].iloc[-1] == pytest.approx(0.30)
    assert CSVSource(path, Timeframe.M5).candles(Timeframe.M5)["spread"].iloc[-1] == 30.0  # already a price
    assert "spread" not in resample_ohlcv(CSVSource(path, Timeframe.M5).df.drop(columns="spread"), Timeframe.M15)


def test_backtest_respects_a_historical_blackout(frames, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    base = frames[style.base_tf].df.index
    events = pd.DataFrame({"time_utc": pd.date_range(base[0], base[-1] + pd.Timedelta(hours=1), freq="30min"),
                           "title": "CPI m/m", "currency": "USD", "impact": "high"})
    assert run_backtest(build_strategy("A_BBMA", cfg), style, frames, cfg)  # control: there are trades
    assert run_backtest(build_strategy("A_BBMA", cfg), style, frames, cfg, news=NewsFilter(cfg.news, events=events)) == []


def test_real_feed_snapshot_parses_and_the_cache_is_written_whole(tmp_path):
    items = json.loads(Path("tests/fixtures/ff_thisweek_sample.json").read_text())
    events = provider.parse_forexfactory(items)
    assert events[events["title"] == "Core PPI m/m"].iloc[0]["time_utc"] == pd.Timestamp("2026-12-15 13:30", tz="UTC")
    cache = tmp_path / "calendar.csv"
    assert provider.refresh(cache, fetch=lambda: items) and list(tmp_path.iterdir()) == [cache]
    f = NewsFilter(load_config("config/default.toml").news, events=NewsFilter.load_csv(cache))
    assert f.check(pd.Timestamp("2026-12-15 13:20", tz="UTC")).blocked
    assert not f.check(pd.Timestamp("2026-12-15 11:00", tz="UTC")).blocked
