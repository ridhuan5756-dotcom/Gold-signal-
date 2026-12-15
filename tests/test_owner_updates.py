"""Owner actions on open signals (cancel, update), ported from main and adapted to the live tracker."""
import sqlite3

import pandas as pd
import pytest

import main
from gbi.config.settings import load_config
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.monitoring.dashboard import render_dashboard
from gbi.news_filter.calendar import NewsFilter
from gbi.signal_engine import manage
from gbi.signal_engine.context import PreparedFrame
from gbi.signal_engine.scanner import Scanner
from gbi.telegram.notifier import TelegramNotifier

T = pd.Timestamp("2026-03-02 12:00", tz="UTC")


def mk(direction=Direction.BUY):
    buy = direction is Direction.BUY
    return Signal("A_BBMA", "XAUUSD", Style.INTRADAY, direction, "MHV", Timeframe.M15, "H1", "ok", "n/a", 2000.0,
                  1997.0 if buy else 2003.0, 2003.0 if buy else 1997.0, 2009.0 if buy else 1991.0, 3.0, 72,
                  grade_for(72), T, T + pd.Timedelta(days=1), ("r",), ("i",))


SID = mk().signal_id


@pytest.fixture
def db():
    d = Database()
    d.insert_signal(mk())
    return d


def update(db, reason="x", now=T, notify=False, **levels):
    return manage.update_levels(db, TelegramNotifier(sender=None), SID[:6], reason, now, notify=notify, **levels)


def test_update_appends_revision_and_event_never_edits_signal(db):
    before = dict(db.con.execute("SELECT * FROM signals").fetchone())
    ok, message = update(db, "protect capital", sl=2000.0)
    assert ok and "SL 1997.00 -> 2000.00" in message
    assert dict(db.con.execute("SELECT * FROM signals").fetchone()) == before
    assert db.effective_levels(SID)["stop_loss"] == 2000.0
    assert [e["event"] for e in db.events(SID)] == ["CREATED", "UPDATED"] and "protect capital" in db.events(SID)[1]["note"]
    assert "(revised)" in manage.list_open(db, "UTC") and "SL 2000.00" in manage.list_open(db, "UTC")
    for sql in ("UPDATE signal_revisions SET new_value=1", "DELETE FROM signal_revisions"):
        with pytest.raises(sqlite3.DatabaseError):
            db.con.execute(sql)


@pytest.mark.parametrize("kw", [
    dict(reason=" "), dict(sl=1997.0), dict(sl=1990.0), dict(sl=2001.0),       # no reason / no change / widen / in profit
    dict(tp1=1999.0), dict(tp2=1990.0), dict(tp2=2002.0),                      # wrong side / nearer than TP1
    dict(sl=-5.0), dict(sl=float("nan"))])
def test_update_refusals_change_nothing(db, kw):
    ok, message = update(db, **kw)
    assert not ok and message
    assert [e["event"] for e in db.events(SID)] == ["CREATED"] and db.revisions(SID) == []


def test_widen_needs_the_flag_and_tp1_unlocks_a_profit_stop(db):
    assert update(db, sl=1995.0, allow_widen=True)[0] and "STOP WIDENED" in db.events(SID)[-1]["note"]
    db.add_event(SID, "TP1", 2003.0, "tp1", T)
    assert update(db, sl=2001.5)[0]
    assert not update(db, tp1=2004.0)[0]
    assert update(db, tp2=2012.0)[0] and db.effective_levels(SID)["tp2"] == 2012.0


def test_sell_rules_mirror_buy():
    d = Database()
    s = mk(Direction.SELL)
    d.insert_signal(s)
    n = TelegramNotifier(sender=None)
    assert manage.update_levels(d, n, s.signal_id, "be", T, sl=2000.0)[0]
    assert not manage.update_levels(d, n, s.signal_id, "x", T, sl=1999.0)[0]   # profit side before TP1
    assert not manage.update_levels(d, n, s.signal_id, "x", T, tp2=2001.0)[0]  # wrong side for a sell


def test_cancel_flags_tp1_counts_on_dashboard_and_can_stay_quiet(db):
    n = TelegramNotifier(sender=None)
    db.add_event(SID, "TP1", 2003.0, "tp1", T)
    assert manage.add_owner_event(db, n, SID[:6], "CANCELLED", "news risk", T, notify=False)[0]
    assert "TP1 had already been reached" in db.events(SID)[-1]["note"] and n.outbox == []
    assert "Cancelled: 1" in render_dashboard(db)
    assert not manage.update_levels(db, n, SID, "late", T, sl=1998.0)[0]  # closed signals cannot be changed


def track(db, bars):
    """Run the live tracker over (open, high, low) bars starting when the signal was issued."""
    cfg = load_config("config/default.toml")
    scanner = Scanner(cfg, None, db, TelegramNotifier(sender=None), NewsFilter(cfg.news))
    idx = pd.date_range(T, periods=len(bars), freq="15min", tz="UTC")
    df = pd.DataFrame({"open": [b[0] for b in bars], "high": [b[1] for b in bars], "low": [b[2] for b in bars],
                       "close": [b[0] for b in bars], "volume": 1.0}, index=idx)
    scanner._track_open({Timeframe.M15: PreparedFrame(Timeframe.M15, df)}, idx[-1] + pd.Timedelta(minutes=15))


def outcome(db):
    return db.con.execute("SELECT result, r_multiple, closed_at FROM signal_outcomes").fetchone()


FILL = 2000.0 + 0.30 + 0.05  # next-bar open plus spread and slippage


def test_revision_governs_only_later_bars_and_r_uses_the_original_risk(db):
    update(db, "breakeven", sl=2000.0, now=T + pd.Timedelta(minutes=30))
    track(db, [(2000, 2001, 1998.5), (2000, 2001, 1999.0), (2000, 2000.5, 1999.5)])
    o = outcome(db)
    assert o["result"] == "SL" and o["closed_at"].startswith("2026-03-02T12:45")  # not hit retroactively
    assert o["r_multiple"] == pytest.approx((1999.95 - FILL) / (FILL - 1997.0))  # costs only, not -1R
    assert [e["price"] for e in db.events(SID) if e["event"] == "SL"] == [2000.0]


def test_without_revision_the_issued_levels_apply(db):
    track(db, [(2000, 2001, 1998.5), (2000, 2001, 1999.0), (2000, 2000.5, 1996.5)])
    assert outcome(db)["r_multiple"] == pytest.approx((1996.95 - FILL) / (FILL - 1997.0))


def test_revised_target_is_scored_against_the_original_risk(db):
    update(db, "extend", tp2=2012.0)
    track(db, [(2000, 2004, 1999), (2004, 2013, 2003)])
    o = outcome(db)
    assert o["result"] == "TP2" and o["r_multiple"] == pytest.approx((2012.0 - FILL) / (FILL - 1997.0))


def test_cli_update_and_cancel(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.db"
    d = Database(path)
    d.insert_signal(mk())
    d.close()
    monkeypatch.setenv("GBI_DB_PATH", str(path))
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(key, raising=False)
    assert main.main(["update", SID[:8], "--reason", "BE", "--sl", "2000"]) == 0
    assert "SL 1997.00 -> 2000.00" in capsys.readouterr().out
    assert main.main(["update", SID[:8], "--reason", "bad", "--sl", "1990"]) == 1
    assert "widens the stop" in capsys.readouterr().out
    assert main.main(["cancel", SID[:8], "--no-notify"]) == 0
    assert main.main(["signals"]) == 0 and "no open signals" in capsys.readouterr().out
