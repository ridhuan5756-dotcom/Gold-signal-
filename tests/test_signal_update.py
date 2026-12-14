import pandas as pd
import pytest

from main import main
from gbi.config.settings import load_config
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.data.sources import DataSource
from gbi.database.db import Database
from gbi.news_filter.calendar import NewsFilter
from gbi.signal_engine.admin import SignalAdminError, cancel_signal, update_signal
from gbi.signal_engine.context import PreparedFrame
from gbi.signal_engine.scanner import Scanner
from gbi.telegram.notifier import TelegramNotifier
import sqlite3

T = pd.Timestamp("2026-03-02 12:00", tz="UTC")


def mk(direction=Direction.BUY, minutes=0):
    t = T + pd.Timedelta(minutes=minutes)
    buy = direction is Direction.BUY
    return Signal("A_BBMA", "XAUUSD", Style.INTRADAY, direction, "MHV", Timeframe.M15, "H1", "ok", "n/a", 2000.0,
                  1997.0 if buy else 2003.0, 2003.0 if buy else 1997.0, 2006.0 if buy else 1994.0, 2.0, 72, grade_for(72),
                  t, t + pd.Timedelta(hours=1), ("r",), ("i",))


@pytest.fixture
def db():
    d = Database(); d.insert_signal(mk()); return d


SID = mk().signal_id


def test_update_appends_revision_and_event_never_edits_signal(db):
    before = dict(db.con.execute("SELECT * FROM signals").fetchone())
    n = TelegramNotifier(sender=None)
    res = update_signal(db, n, SID[:6], "protect capital", sl=2000.0, now=T + pd.Timedelta(minutes=20))
    assert res.changes == ("SL 1997.00 -> 2000.00",) and res.rr_now == pytest.approx(2.0)
    assert dict(db.con.execute("SELECT * FROM signals").fetchone()) == before
    assert db.effective_levels(SID)["stop_loss"] == 2000.0 and db.effective_levels(SID)["risk0"] == 3.0
    ev = db.events(SID)
    assert [e["event"] for e in ev] == ["CREATED", "UPDATED"] and "1997.00 -> 2000.00" in ev[1]["note"] and "protect capital" in ev[1]["note"]
    assert "SIGNAL UPDATE" in n.outbox[0] and "2000.00" in n.outbox[0]
    assert len(db.open_signals()) == 1  # still open
    with pytest.raises(sqlite3.DatabaseError):
        db.con.execute("UPDATE signal_revisions SET new_value=1")
    with pytest.raises(sqlite3.DatabaseError):
        db.con.execute("DELETE FROM signal_revisions")


def test_validation_refusals(db):
    bad = [dict(reason=" "), dict(reason="x", sl=1997.0),  # empty reason / no change
           dict(reason="x", sl=1990.0),                                        # widening
           dict(reason="x", sl=2001.0),                                        # beyond entry before TP1
           dict(reason="x", tp1=1999.0), dict(reason="x", tp2=1990.0),         # wrong side
           dict(reason="x", tp2=2002.0), dict(reason="x", sl=-5.0), dict(reason="x", sl=float("nan"))]  # tp2 not beyond tp1 / invalid
    for kw in bad:
        with pytest.raises(SignalAdminError):
            update_signal(db, None, SID, **kw)
    assert [e["event"] for e in db.events(SID)] == ["CREATED"] and db.revisions(SID) == []


def test_widen_needs_explicit_flag_and_is_recorded(db):
    res = update_signal(db, None, SID, "wider for volatility", sl=1995.0, allow_widen=True)
    assert "STOP WIDENED" in db.events(SID)[-1]["note"] and db.effective_levels(SID)["stop_loss"] == 1995.0


def test_stop_in_profit_only_after_tp1_and_tp1_frozen_after_hit(db):
    db.add_event(SID, "TP1", 2003.0, "tp1", T)
    update_signal(db, None, SID, "lock profit", sl=2001.5)
    with pytest.raises(SignalAdminError, match="already reached"):
        update_signal(db, None, SID, "x", tp1=2004.0)
    update_signal(db, None, SID, "extend", tp2=2010.0)
    assert db.effective_levels(SID)["tp2"] == 2010.0 and len(db.revisions(SID)) == 2


def test_comment_only_update_and_closed_signals_refuse(db):
    assert update_signal(db, None, SID, "watch the DXY").changes == ()
    cancel_signal(db, None, SID, "done")
    with pytest.raises(SignalAdminError, match="already closed"):
        update_signal(db, None, SID, "late", sl=1998.0)


def test_sell_direction_rules():
    db = Database(); s = mk(Direction.SELL); db.insert_signal(s)
    update_signal(db, None, s.signal_id, "be", sl=2000.0)  # 2003 -> 2000 = breakeven, allowed
    with pytest.raises(SignalAdminError):
        update_signal(db, None, s.signal_id, "x", sl=1999.0)  # profit side before TP1
    with pytest.raises(SignalAdminError):
        update_signal(db, None, s.signal_id, "x", tp2=2001.0)  # wrong side for a sell


class _Src(DataSource):
    def candles(self, tf, count): raise AssertionError
    def spread(self): return 0.3


def _tracker(db, bars):
    cfg = load_config("config/default.toml")
    sc = Scanner(cfg, _Src(), db, TelegramNotifier(sender=None), NewsFilter(cfg.news))
    idx = pd.date_range(T, periods=len(bars), freq="15min", tz="UTC")
    df = pd.DataFrame({"open": [b[0] for b in bars], "high": [b[1] for b in bars], "low": [b[2] for b in bars],
                       "close": [b[0] for b in bars], "volume": 1.0}, index=idx)
    sc._track_open({Timeframe.M15: PreparedFrame(Timeframe.M15, df)}, idx[-1] + pd.Timedelta(minutes=15))


def test_revision_governs_only_bars_after_it_and_r_uses_original_risk():
    db = Database(); db.insert_signal(mk())
    # bar0 12:00, bar1 12:15 (low 1999: would hit a BE stop if applied retroactively), bar2 12:30 (low 1999.5 hits BE)
    update_signal(db, None, SID, "breakeven", sl=2000.0, now=T + pd.Timedelta(minutes=30))
    _tracker(db, [(2000, 2001, 1998.5), (2000, 2001, 1999.0), (2000, 2000.5, 1999.5)])
    ev = [e["event"] for e in db.events(SID)]
    assert ev.count("SL") == 1 and ev[-1] == "SL"
    o = db.con.execute("SELECT result, r_multiple FROM signal_outcomes").fetchone()
    assert o["result"] == "SL" and o["r_multiple"] == pytest.approx(0.0)  # breakeven stop: 0R, not -1R
    assert db.con.execute("SELECT closed_at FROM signal_outcomes").fetchone()[0].startswith("2026-03-02T12:45")


def test_without_revision_original_levels_apply():
    db = Database(); db.insert_signal(mk())
    _tracker(db, [(2000, 2001, 1998.5), (2000, 2001, 1999.0), (2000, 2000.5, 1996.5)])
    o = db.con.execute("SELECT r_multiple FROM signal_outcomes").fetchone()
    assert o["r_multiple"] == pytest.approx(-1.0)


def test_revised_target_is_scored_against_original_risk():
    db = Database(); db.insert_signal(mk())
    update_signal(db, None, SID, "extend", tp2=2009.0, now=T)
    _tracker(db, [(2000, 2004, 1999), (2004, 2010, 2003)])
    o = db.con.execute("SELECT result, r_multiple FROM signal_outcomes").fetchone()
    assert o["result"] == "TP2" and o["r_multiple"] == pytest.approx(3.0)  # (2009-2000)/3


def test_cli_update(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.db"
    d = Database(path); d.insert_signal(mk()); d.close()
    monkeypatch.setenv("GBI_DB_PATH", str(path))
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(k, raising=False)
    assert main(["update", SID[:8], "--reason", "BE", "--sl", "2000"]) == 0
    out = capsys.readouterr().out
    assert "SL 1997.00 -> 2000.00" in out and "notice not sent" in out
    assert main(["update", SID[:8], "--reason", "bad", "--sl", "1990"]) == 2
    assert "widens the stop" in capsys.readouterr().err
