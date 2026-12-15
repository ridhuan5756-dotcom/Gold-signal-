import datetime as dt

import pandas as pd
import pytest

from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.reports.summary import build_report, export_csv, send_due_reports, trading_day
from gbi.telegram.notifier import TelegramNotifier

KL = "Asia/Kuala_Lumpur"
T = pd.Timestamp("2026-12-15 14:00", tz="UTC")  # Tuesday


def add(db, side, created, result=None, r=None, fill=None, exit_price=None, model="C_SMC"):
    s = Signal(model, "XAUUSD", Style.SCALPING, side, "X", Timeframe.M5, "x", "x", "x", 4300.0, 4295.0, 4305.0, 4310.0,
               2.0, 60, grade_for(60), created, created)
    db.insert_signal(s)
    if result:
        db.add_event(s.signal_id, result, exit_price, "x", created)
        db.record_outcome(s.signal_id, result, r, created, False, fill, exit_price)


def journal_db():
    db = Database()
    add(db, Direction.BUY, T, "TP2", 2.0, 4300.0, 4310.0)
    add(db, Direction.SELL, T + pd.Timedelta(minutes=5), "SL", -1.0, 4300.0, 4305.0, model="D_ASIA")
    add(db, Direction.BUY, T + pd.Timedelta(minutes=10))  # still open
    return db


def test_trading_day_rolls_at_new_york_close():
    assert str(trading_day(pd.Timestamp("2026-12-15 21:59", tz="UTC"))) == "2026-12-15"
    assert str(trading_day(pd.Timestamp("2026-12-15 22:00", tz="UTC"))) == "2026-12-16"


def test_daily_report_shows_sides_wins_and_money():
    d = trading_day(T)
    text = build_report(journal_db(), d, d, KL)
    for part in ("LAPORAN HARIAN Selasa 15/12/2026", "Signal: 3 (BUY 2, SELL 1)", "Menang 1 / Rugi 1",
                 "+1.00R (+$5.00)", "22:00 BUY C_SMC", "Masih terbuka: 1"):
        assert part in text, part


def test_reports_are_sent_once_after_day_and_week_end():
    db, sent = journal_db(), []
    n = TelegramNotifier("t", "c", sender=lambda chat, text, mode: sent.append(text))
    assert send_due_reports(db, n, T, KL) == [] and not sent  # first run sends nothing old
    after_tuesday = pd.Timestamp("2026-12-15 22:05", tz="UTC")
    send_due_reports(db, n, after_tuesday, KL)
    send_due_reports(db, n, after_tuesday, KL)
    assert len(sent) == 1 and "HARIAN Selasa" in sent[0]
    send_due_reports(db, n, pd.Timestamp("2026-12-18 22:05", tz="UTC"), KL)  # Friday close
    assert len(sent) == 3 and "MINGGUAN 14/12 - 18/12" in sent[2] and "+1.00R" in sent[2]


def test_failed_delivery_is_retried():
    db, ok = journal_db(), []

    def sender(*_):
        if not ok:
            raise RuntimeError("offline")

    n = TelegramNotifier("t", "c", sender=sender)
    send_due_reports(db, n, T, KL)
    assert send_due_reports(db, n, T + pd.Timedelta(days=1), KL) == []
    ok.append(True)
    assert len(send_due_reports(db, n, T + pd.Timedelta(days=1), KL)) == 1


def test_csv_lists_every_signal(tmp_path):
    out = pd.read_csv(export_csv(journal_db(), tmp_path / "trades.csv", KL))
    assert list(out["status"]) == ["TP2", "SL", "OPEN"]
    assert out["usd"].iloc[0] == pytest.approx(10.0) and out["usd"].iloc[1] == pytest.approx(-5.0)


def test_report_with_no_signals_at_all():
    text = build_report(Database(":memory:"), dt.date(2026, 12, 14), dt.date(2026, 12, 14), KL)
    assert "Signal: 0 (BUY 0, SELL 0)" in text and "Tiada trade selesai" in text
