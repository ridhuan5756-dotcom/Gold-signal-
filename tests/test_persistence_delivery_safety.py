import dataclasses
import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from gbi.ai_analyst.analyst import LLMAnalyst, RuleBasedAnalyst
from gbi.config.settings import load_config
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.telegram.notifier import TelegramNotifier, format_signal, format_summary

T = pd.Timestamp("2024-03-01 12:00", tz="UTC")
SIG = Signal("A_BBMA", "XAUUSD", Style.INTRADAY, Direction.SELL, "MHV", Timeframe.M15, "H1:BEAR", "ok", "n/a", 2000.0, 2003.0,
             1997.0, 1992.0, 2.67, 72, grade_for(72), T, T + pd.Timedelta(hours=1), ("because <b>",), ("close > SL",),
             news_status="NEWS FILTER INACTIVE - x")


def test_signal_is_immutable_in_db_and_history_preserved():
    db = Database()
    assert db.insert_signal(SIG) and not db.insert_signal(SIG)  # dedupe
    with pytest.raises(sqlite3.DatabaseError):
        db.con.execute("UPDATE signals SET stop_loss=1 WHERE signal_id=?", (SIG.signal_id,))
    with pytest.raises(sqlite3.DatabaseError):
        db.con.execute("DELETE FROM signal_events")
    db.add_event(SIG.signal_id, "TP1", 1997.0, "tp1", T)
    assert [e["event"] for e in db.events(SIG.signal_id)] == ["CREATED", "TP1"]
    assert len(db.open_signals()) == 1
    db.add_event(SIG.signal_id, "SL", 2003.0, "sl", T)
    assert db.open_signals() == []


def test_telegram_format_has_all_fields_and_escapes():
    t = format_signal(SIG)
    for k in ("SELL XAUUSD", "Entry  2000.00", "SL     2003.00", "TP1    1997.00", "TP2    1992.00", "RR     1 : 2.67", "M15",
              "Gred", "72/100", "Kenapa", "Batal jika", "Sah sehingga", "NEWS FILTER INACTIVE", "Signal sahaja, tiada order"):
        assert k in t
    assert len(t) < 1000 and SIG.signal_id[:8] in t
    assert "13:00 UTC" in t and "21:00 MYT" in format_signal(SIG, "Asia/Kuala_Lumpur")
    assert "because <b>" not in t and "because &lt;b&gt;" in t


def test_notifier_dry_run_and_failure_isolation(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    n = TelegramNotifier()
    assert not n.live and n.signal(SIG) is False and n.outbox
    def boom(*a): raise RuntimeError("secret-token-123")
    assert TelegramNotifier("t", "c", sender=boom).send("x") is False


def test_summary_text():
    assert "No closed signals" in format_summary("Daily", pd.DataFrame())


def test_ai_cannot_alter_signal_and_failures_fall_back():
    class Bad:
        name = "bad"
        def complete(self, p): raise TimeoutError
    out = LLMAnalyst(Bad()).analyze(SIG)
    assert isinstance(out, str) and "unavailable" in out
    assert isinstance(RuleBasedAnalyst().analyze(SIG), str)
    with pytest.raises(dataclasses.FrozenInstanceError):
        SIG.stop_loss = 0  # type: ignore[misc]


def test_config_rejects_unknown_keys():
    with pytest.raises(ValueError):
        load_config(None, {"risk": {"nonexistent": 1}})


def test_signal_only_no_trading_code_anywhere():
    """Safety: no order/trade API may be referenced anywhere in the package."""
    banned = ["order" + "_send", "order" + "_check", "TRADE_ACTION", "positions_" + "close", "mt5.buy", "mt5.sell"]
    for f in list(Path("gbi").rglob("*.py")) + [Path("main.py")]:
        text = f.read_text(encoding="utf-8")
        for b in banned:
            assert b not in text, f"{b} found in {f}"
    assert not re.search(r"(?i)password|passwd", "".join(f.read_text(encoding="utf-8") for f in Path("gbi").rglob("*.py")).replace("no password", ""))
