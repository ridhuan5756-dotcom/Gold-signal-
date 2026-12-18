"""Weekly forward report: numbers, small-sample warning, read-only access and delivery."""
import pandas as pd
import pytest

import main
from gbi.core import Direction, Grade, Signal, Style, Timeframe
from gbi.database.db import Database
from gbi.monitoring import forward
from gbi.telegram.notifier import TelegramNotifier

T = pd.Timestamp("2026-12-01 03:00", tz="UTC")


def add(db, model, i, r=None, cancelled=False, style=Style.SCALPING):
    t = T + pd.Timedelta(minutes=5 * i)
    s = Signal(model, "XAUUSD", style, Direction.BUY, "MHV", Timeframe.M5, "H1", "x", "y", 2000.0 + i, 1997.0 + i,
               2003.0 + i, 2009.0 + i, 3.0, 70, Grade.A, t, t)
    db.insert_signal(s)
    if cancelled:
        db.add_event(s.signal_id, "CANCELLED", None, "entry missed", t)
    if r is not None:
        db.record_outcome(s.signal_id, "TP2" if r > 0 else "SL", r, t, False)


@pytest.fixture
def path(tmp_path):
    p = tmp_path / "gbi.db"
    db = Database(p)
    for i, r in enumerate([2.0, -1.0, -1.0, 2.0]):
        add(db, "A_BBMA", i, r)
    add(db, "A_BBMA", 10, cancelled=True)
    for i, r in enumerate([1.0] * 30):
        add(db, "A_BBMA_OA", 100 + i, r)
    add(db, "C_SMC", 200, -5.0)  # not part of the comparison
    db.close()
    (tmp_path / "heartbeat.txt").write_text(T.isoformat())
    return p


def section(text, style):
    return text.split(f"== {style} ==")[1].split("==")[0]


def test_numbers_per_model_and_style(path):
    text = forward.build_report(path, T + pd.Timedelta(minutes=1), "Asia/Kuala_Lumpur")
    assert text.splitlines()[0] == forward.LABEL and "Perakam: aktif" in text
    scalp = section(text, "SCALPING")
    a, rest = scalp.split("A_BBMA_OA:")
    oa = rest.split("H_DONCHIAN:")[0]
    assert "signal 5 (1 batal) | ditutup 4" in a and "win 50% | purata +0.50R | max drawdown 2.0R" in a
    assert "SAMPEL KECIL: 4 trade" in a
    assert "ditutup 30" in oa and "purata +1.00R" in oa and "SAMPEL" not in oa
    for model in ("H_DONCHIAN", "I_LDN_NY", "J_MOMENTUM", "K_PYRAMID"):
        assert f"{model}: signal 0 | ditutup 0" in scalp
    assert section(text, "INTRADAY").count("SAMPEL KECIL: 0 trade") == 6 and "C_SMC" not in text


def test_reading_changes_nothing_and_a_silent_recorder_is_flagged(path):
    before = path.read_bytes()
    text = forward.build_report(path, T + pd.Timedelta(hours=5), "Asia/Kuala_Lumpur")
    assert "perakam senyap sejak 5.0 jam" in text and path.read_bytes() == before


def test_send_is_escaped_and_failures_are_reported(path, tmp_path, capsys):
    sent = []
    n = TelegramNotifier(token="t", chat_id="1", sender=lambda chat, text, mode: sent.append(text))
    assert forward.run(path, "Asia/Kuala_Lumpur", True, n) == 0
    assert sent[0].startswith("PAPER TEST") and "<" not in sent[0]
    assert forward.run(tmp_path / "none.db", "Asia/Kuala_Lumpur", True, n) == 1
    assert "GAGAL" in sent[1] and not (tmp_path / "none.db").exists()
    assert forward.run(path, "Asia/Kuala_Lumpur", True, TelegramNotifier(token="", chat_id="")) == 1
    assert "NOT sent" in capsys.readouterr().out


def test_cli_prints_without_sending(path, capsys, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert main.main(["forward-report", "--db", str(path)]) == 0
    out = capsys.readouterr().out
    assert "A_BBMA_OA" in out and "sent to Telegram" not in out
