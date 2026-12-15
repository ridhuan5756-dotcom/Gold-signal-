import pandas as pd

from gbi.monitoring.health import HealthMonitor, market_open, single_instance, start_message

T = pd.Timestamp("2026-12-15 10:00", tz="UTC")  # Tuesday, market open
MIN = pd.Timedelta(minutes=1)


def test_market_hours():
    assert market_open(T)
    assert not market_open(pd.Timestamp("2026-12-15 22:30", tz="UTC"))  # daily break
    assert not market_open(pd.Timestamp("2026-12-19 12:00", tz="UTC"))  # Saturday
    assert market_open(pd.Timestamp("2026-12-20 23:30", tz="UTC"))      # Sunday evening New York


def test_alerts_after_three_failures_then_says_recovered():
    sent = []
    m = HealthMonitor(lambda text: sent.append(text) or True)
    for i in range(10):
        m.failed(T + i * MIN, "KeyError: 'side'")
    assert len(sent) == 1 and "rosak" in sent[0]
    m.failed(T + pd.Timedelta(hours=7), "KeyError: 'side'")
    assert len(sent) == 2
    m.ok(T + pd.Timedelta(hours=7), T + pd.Timedelta(hours=7))
    m.ok(T + pd.Timedelta(hours=7), T + pd.Timedelta(hours=7))
    assert len(sent) == 3 and "pulih" in sent[2]


def test_occasional_failure_is_silent():
    sent = []
    m = HealthMonitor(lambda text: sent.append(text) or True)
    for _ in range(5):
        m.failed(T, "x")
        m.failed(T, "x")
        m.ok(T, T)
    assert not sent


def test_stale_data_alerts_only_while_the_market_is_open():
    sent = []
    m = HealthMonitor(lambda text: sent.append(text) or True)
    saturday = pd.Timestamp("2026-12-19 12:00", tz="UTC")
    m.ok(saturday, saturday - pd.Timedelta(hours=14))
    reopen = pd.Timestamp("2026-12-15 23:05", tz="UTC")  # just after the daily break
    m.ok(reopen, reopen - 65 * MIN)
    assert not sent
    m.ok(T, T - 45 * MIN)
    assert len(sent) == 1 and "data harga" in sent[0]


def test_undelivered_alert_is_retried():
    attempts = []
    m = HealthMonitor(lambda text: bool(attempts.append(text)))
    for i in range(5):
        m.failed(T + i * MIN, "x")
    assert len(attempts) == 3


def test_start_message_reports_time_away(tmp_path):
    hb = tmp_path / "heartbeat.txt"
    assert "Tiada rekod" in start_message(hb, T)
    hb.write_text((T - 90 * MIN).isoformat())
    assert "90 minit" in start_message(hb, T)


def test_only_one_scanner_at_a_time(tmp_path):
    first = single_instance(tmp_path / "scanner.lock")
    assert first is not None and single_instance(tmp_path / "scanner.lock") is None
    first.close()
    again = single_instance(tmp_path / "scanner.lock")
    assert again is not None
    again.close()
