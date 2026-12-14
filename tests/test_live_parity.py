"""The live scanner must resolve and gate signals the same way the backtester does."""
import os
import sys
import types

import pandas as pd
import pytest

from gbi.config.settings import load_config, load_env_file
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.data.sources import DataSource, MT5Source, resample_ohlcv, server_to_utc
from gbi.database.db import Database
from gbi.news_filter.calendar import NewsFilter
from gbi.signal_engine.context import PreparedFrame
from gbi.signal_engine.scanner import Scanner
from gbi.telegram.notifier import TelegramNotifier

T = pd.Timestamp("2024-03-01 12:00", tz="UTC")


def make_signal(created=T, setup="MHV", sl=1995.0, tp2=2015.0):
    return Signal("A_BBMA", "XAUUSD", Style.INTRADAY, Direction.BUY, setup, Timeframe.M15, "H1:BULL", "ok", "n/a",
                  2000.0, sl, 2005.0, tp2, 3.0, 70, grade_for(70), created, created + pd.Timedelta(hours=1))


def make_scanner(db, src=None, **risk):
    cfg = load_config("config/default.toml", {"enabled_models": ["A_BBMA"], "enabled_styles": ["INTRADAY"],
                                               "risk": risk, "intraday": {"base_tf": "M15", "max_hold_bars": 4}})
    return Scanner(cfg, src, db, TelegramNotifier(sender=None), NewsFilter(cfg.news), bars=900)


def frames_of(rows, start=T - pd.Timedelta(minutes=15)):
    """rows = (open, high, low, close); the first row is the signal bar itself."""
    idx = pd.date_range(start, periods=len(rows), freq="15min")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=idx)
    return {Timeframe.M15: PreparedFrame(Timeframe.M15, df)}


def track(rows, sig=None, **kw):
    db, sig = Database(), sig or make_signal()
    db.insert_signal(sig)
    frames = frames_of(rows, **kw)
    now = frames[Timeframe.M15].df.index[-1] + Timeframe.M15.delta
    make_scanner(db)._track_open(frames, now)
    outcome = db.con.execute("SELECT * FROM signal_outcomes").fetchone()
    return db, sig, outcome


FLAT = (2000.0, 2001.0, 1999.0, 2000.0)


def test_live_outcome_includes_spread_and_slippage():
    _, _, o = track([FLAT, (2000.0, 2001.0, 1994.0, 1996.0)])
    assert o["result"] == "SL"
    assert o["r_multiple"] == pytest.approx((1994.95 - 2000.35) / (2000.35 - 1995.0))


def test_live_signal_times_out_like_backtest():
    db, _, o = track([FLAT, FLAT, FLAT, FLAT, (2000.0, 2003.0, 1999.0, 2002.0)])
    assert o["result"] == "TIME"
    assert o["r_multiple"] == pytest.approx((2002.0 - 2000.35) / (2000.35 - 1995.0))
    assert db.open_signals() == []


def test_live_missed_entry_is_cancelled_not_scored():
    db, sig, o = track([FLAT, (2008.0, 2016.0, 2007.0, 2015.0)])  # gapped: fill leaves RR < 2
    assert o is None
    assert [e["event"] for e in db.events(sig.signal_id)] == ["CREATED", "CANCELLED"]


def test_live_does_not_invent_outcome_when_history_is_gone():
    db, sig, o = track([FLAT, (2000.0, 2001.0, 1990.0, 1991.0)], start=T + pd.Timedelta(days=3))
    assert o is None and db.events(sig.signal_id)[-1]["event"] == "CANCELLED"


class AlwaysSignal:
    last_reject = ""

    def evaluate(self, ctx, style):
        row = ctx.at(style.base_tf)
        c = float(row["close"])
        return Signal("A_BBMA", "XAUUSD", style.style, Direction.BUY, "MHV", style.base_tf, "x", "x", "x",
                      c, c - 500, c + 500, c + 1500, 3.0, 70, grade_for(70), row.close_time, row.close_time)


class Replay(DataSource):
    def __init__(self, m5, upto):
        self.m5, self.upto = m5, upto

    def candles(self, tf, count):
        d = self.m5.iloc[: self.upto]
        return (d if tf == Timeframe.M5 else resample_ohlcv(d, tf)).iloc[-count:]

    def spread(self):
        return 0.3


OPEN_GATE = {"min_atr_ratio": 0.0, "max_atr_ratio": 99.0, "max_spread_atr_frac": 99.0}


def scan(db, m5):
    sc = make_scanner(db, Replay(m5, 3000), **OPEN_GATE)  # fresh instance = scanner restart
    sc.strategies = {"A_BBMA": AlwaysSignal()}
    return sc.run_once()


def seed_today(db, m5, results):
    now = m5.index[2999] + Timeframe.M5.delta
    day = now.normalize()
    for i, r in enumerate(results):
        s = make_signal(created=day + pd.Timedelta(minutes=i), setup=f"S{i}")
        db.insert_signal(s)
        db.add_event(s.signal_id, "SL", s.stop_loss, "x", s.created_at)
        db.record_outcome(s.signal_id, "SL", r, s.created_at, False)


def test_live_loss_breaker_survives_restart(m5):
    db = Database()
    seed_today(db, m5, [-1.0, -1.0, -1.0])
    lines = scan(db, m5)
    assert any("consecutive losing" in l and "daily loss" in l for l in lines), lines


def test_live_daily_signal_cap_survives_restart(m5):
    db = Database()
    seed_today(db, m5, [1.0, 1.0, 1.0, 1.0, 1.0])
    assert any("daily signal cap" in l for l in scan(db, m5))


def test_live_one_open_signal_per_model_and_style(m5):
    db = Database()
    assert any(l.startswith("SIGNAL") for l in scan(db, m5))
    m5_later = m5.iloc[:]
    sc = make_scanner(db, Replay(m5_later, 3006), **OPEN_GATE)
    sc.strategies = {"A_BBMA": AlwaysSignal()}
    lines = sc.run_once()
    assert not any(l.startswith("SIGNAL") for l in lines), lines
    assert any("still open" in l for l in lines)


def test_mt5_server_time_is_converted_to_utc(monkeypatch):
    epoch = int(pd.Timestamp("2024-03-01 15:00").timestamp())  # broker clock, UTC+3
    rates = [{"time": epoch + 900 * i, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "tick_volume": 1}
             for i in range(3)]
    fake = types.SimpleNamespace(initialize=lambda: True, symbol_select=lambda *a: True,
                                 copy_rates_from_pos=lambda *a: rates,
                                 **{f"TIMEFRAME_{t}": i for i, t in enumerate(("M1", "M5", "M15", "M30", "H1", "H4"))})
    monkeypatch.setitem(sys.modules, "MetaTrader5", fake)
    df = MT5Source("XAUUSD", server_clock="UTC+3").candles(Timeframe.M15, 2)
    assert df.index[0] == pd.Timestamp("2024-03-01 12:00", tz="UTC")


def test_ny_plus_7_server_clock_follows_us_daylight_saving():
    utc = server_to_utc(pd.DatetimeIndex(["2024-01-15 01:00", "2024-07-15 01:00"]), "NY+7")
    assert list(utc.strftime("%H:%M")) == ["23:00", "22:00"]


def test_resample_keeps_mid_series_bars_with_a_market_break():
    idx = pd.date_range("2024-03-04 00:00", "2024-03-04 11:55", freq="5min", tz="UTC")
    idx = idx[(idx.hour != 5)]  # one-hour break inside the 04:00 H4 bucket
    df = pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 1}, index=idx)
    h4 = resample_ohlcv(df.iloc[1:], Timeframe.H4)  # data starts mid-bucket
    assert list(h4.index.hour) == [4, 8]
    assert list(resample_ohlcv(df.iloc[:-1], Timeframe.H4).index.hour) == [0, 4]  # last one still forming


def test_stale_candles_produce_no_new_signal_live(m5):
    db = Database()
    sc = make_scanner(db, Replay(m5, 3000), **OPEN_GATE)
    sc.stale_after_bars, sc.strategies = 3, {"A_BBMA": AlwaysSignal()}
    assert any("stale" in l for l in sc.run_once())
    assert db.con.execute("SELECT COUNT(*) FROM signals").fetchone()[0] == 0


def test_paper_banner_is_shown_on_signals():
    n = TelegramNotifier(sender=None, banner="TEST <ONLY>")
    n.signal(make_signal())
    assert n.outbox[0].startswith("<b>TEST &lt;ONLY&gt;</b>")


def test_env_value_filled_in_later_is_picked_up(tmp_path, monkeypatch):
    monkeypatch.delenv("GBI_X", raising=False)
    env = tmp_path / ".env"
    env.write_text("GBI_X=\n")
    load_env_file(env)
    env.write_text("GBI_X=later\n")
    load_env_file(env)
    assert os.environ.pop("GBI_X") == "later"
