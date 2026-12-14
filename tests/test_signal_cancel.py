import dataclasses

import pandas as pd
import pytest

from main import main
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.monitoring.dashboard import render_dashboard
from gbi.signal_engine.admin import SignalAdminError, cancel_signal, list_open, resolve_signal
from gbi.telegram.notifier import TelegramNotifier

T = pd.Timestamp("2026-03-02 12:00", tz="UTC")


def mk(setup="MHV", minutes=0):
    t = T + pd.Timedelta(minutes=minutes)
    return Signal("A_BBMA", "XAUUSD", Style.INTRADAY, Direction.SELL, setup, Timeframe.M15, "H1:BEAR", "ok", "n/a", 2000.0, 2003.0,
                  1997.0, 1992.0, 2.67, 72, grade_for(72), t, t + pd.Timedelta(hours=1), ("r",), ("i",))


@pytest.fixture
def db():
    d = Database()
    d.insert_signal(mk())
    return d


def test_cancel_appends_event_and_never_edits_signal(db):
    s = mk()
    before = dict(db.con.execute("SELECT * FROM signals").fetchone())
    n = TelegramNotifier(sender=None)
    res = cancel_signal(db, n, s.signal_id[:6], "news risk", now=T + pd.Timedelta(minutes=5))
    assert res.signal_id == s.signal_id and not res.notified  # dry-run: nothing configured to send
    assert dict(db.con.execute("SELECT * FROM signals").fetchone()) == before
    ev = db.events(s.signal_id)
    assert [e["event"] for e in ev] == ["CREATED", "CANCELLED"] and "news risk" in ev[1]["note"]
    assert db.open_signals() == [] and list_open(db) == []
    assert db.con.execute("SELECT COUNT(*) FROM signal_outcomes").fetchone()[0] == 0  # cancelled != win/loss
    assert "SIGNAL CANCELLED" in n.outbox[0] and "news risk" in n.outbox[0] and s.signal_id in n.outbox[0]


def test_notice_actually_sent_when_telegram_configured(db):
    sent = []
    n = TelegramNotifier("t", "c", sender=lambda chat, text, mode: sent.append(text))
    assert cancel_signal(db, n, mk().signal_id, "setup invalidated").notified and len(sent) == 1
    db2 = Database(); db2.insert_signal(mk())
    n2 = TelegramNotifier("t", "c", sender=lambda *a: sent.append("x"))
    assert not cancel_signal(db2, n2, mk().signal_id, "quiet cancel", notify=False).notified and len(sent) == 1


def test_refusals(db):
    s = mk()
    with pytest.raises(SignalAdminError, match="reason"):
        cancel_signal(db, None, s.signal_id, "  ")
    with pytest.raises(SignalAdminError, match="no signal"):
        cancel_signal(db, None, "deadbeef", "x")
    with pytest.raises(SignalAdminError, match="hex"):
        cancel_signal(db, None, "ab", "x")
    with pytest.raises(SignalAdminError, match="hex"):
        resolve_signal(db, "%%%%")  # LIKE wildcards rejected
    cancel_signal(db, None, s.signal_id, "first")
    with pytest.raises(SignalAdminError, match="already closed"):
        cancel_signal(db, None, s.signal_id, "again")
    assert [e["event"] for e in db.events(s.signal_id)].count("CANCELLED") == 1


def test_cannot_cancel_after_sl_or_tp2_and_ambiguous_prefix():
    db = Database()
    a = mk("MHV", 0); db.insert_signal(a)
    db.add_event(a.signal_id, "SL", 2003.0, "sl", T)
    with pytest.raises(SignalAdminError, match="already closed"):
        cancel_signal(db, None, a.signal_id, "x")


def test_ambiguous_prefix_is_refused():
    db = Database()
    old = []
    for m in (1, 2):
        sig = mk(minutes=m); db.insert_signal(sig); old.append(sig.signal_id)
    # test-only: rewrite ids to force a shared prefix (production code can never do this - triggers forbid it)
    for trig in ("signals_no_update", "events_no_update"):
        db.con.execute(f"DROP TRIGGER {trig}")
    db.con.execute("PRAGMA foreign_keys=OFF")
    for new, o in zip(("abcd0001deadbeef", "abcd0002deadbeef"), old):
        db.con.execute("UPDATE signals SET signal_id=? WHERE signal_id=?", (new, o))
        db.con.execute("UPDATE signal_events SET signal_id=? WHERE signal_id=?", (new, o))
    with pytest.raises(SignalAdminError, match="ambiguous"):
        resolve_signal(db, "abcd")
    assert resolve_signal(db, "abcd0001")["signal_id"] == "abcd0001deadbeef"


def test_cancel_after_tp1_is_allowed_but_flagged(db):
    s = mk()
    db.add_event(s.signal_id, "TP1", 1997.0, "tp1", T)
    res = cancel_signal(db, None, s.signal_id, "taking profit manually")
    assert res.tp1_was_hit and "TP1 had already been reached" in db.events(s.signal_id)[-1]["note"]


def test_dashboard_counts_cancelled(db):
    cancel_signal(db, None, mk().signal_id, "x")
    assert "Cancelled: 1" in render_dashboard(db)


def test_cli_cancel_and_list(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.db"
    d = Database(path); d.insert_signal(mk()); d.close()
    monkeypatch.setenv("GBI_DB_PATH", str(path))
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(k, raising=False)
    assert main(["signals"]) == 0 and mk().signal_id in capsys.readouterr().out
    assert main(["cancel", mk().signal_id[:8], "--reason", "market closed early"]) == 0
    assert "notice not sent" in capsys.readouterr().out
    assert main(["signals"]) == 0 and "no open signals" in capsys.readouterr().out
    assert main(["cancel", mk().signal_id[:8], "--reason", "again"]) == 2
    assert "already closed" in capsys.readouterr().err
