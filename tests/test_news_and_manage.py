import dataclasses
from pathlib import Path

import pandas as pd
import pytest

import main

from gbi.config.settings import CostConfig, NewsConfig, load_config
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.news_filter import provider
from gbi.news_filter.calendar import NewsFilter
from tests.test_scanner_e2e import Replay
from gbi.signal_engine import manage
from gbi.signal_engine.lifecycle import with_bar_spread
from gbi.telegram.notifier import TelegramNotifier

T = pd.Timestamp("2026-12-16 19:00", tz="UTC")
FEED = [{"title": "FOMC Statement", "country": "USD", "date": "2026-12-16T14:00:00-05:00", "impact": "High"},
        {"title": "German CPI m/m", "country": "EUR", "date": "2026-12-16T02:00:00-05:00", "impact": "High"},
        {"title": "FOMC Member Speaks", "country": "USD", "date": "2026-12-15T10:00:00-05:00", "impact": "Low"}]


def test_download_is_cached_and_blocks_only_us_news(tmp_path):
    cache = tmp_path / "calendar.csv"
    assert provider.refresh(cache, lambda: FEED)
    f = NewsFilter(NewsConfig(calendar_path=str(cache)))
    assert f.check(T).blocked and "FOMC Statement" in f.check(T).message
    assert not f.check(pd.Timestamp("2026-12-16 07:00", tz="UTC")).blocked  # EUR news
    assert not f.check(pd.Timestamp("2026-12-15 15:00", tz="UTC")).blocked  # low impact


def test_failed_download_keeps_old_cache_and_old_cache_reports_inactive(tmp_path):
    cache = tmp_path / "calendar.csv"
    provider.refresh(cache, lambda: FEED)
    before = cache.read_text()

    def boom():
        raise OSError("offline")

    assert not provider.refresh(cache, boom) and cache.read_text() == before
    assert not NewsFilter(NewsConfig(calendar_path=str(cache))).check(T + pd.Timedelta(days=30)).active


def test_provider_off_never_downloads(monkeypatch, tmp_path):
    monkeypatch.setattr(provider, "refresh", lambda *a: (_ for _ in ()).throw(AssertionError("downloaded")))
    assert not NewsFilter(NewsConfig(calendar_path=str(tmp_path / "x.csv"))).refresh_if_due(T)


def test_owner_can_cancel_and_note_but_history_stays():
    db, sent = Database(), []
    n = TelegramNotifier("t", "c", sender=lambda chat, text, mode: sent.append(text))
    s = Signal("C_SMC", "XAUUSD", Style.SCALPING, Direction.BUY, "X", Timeframe.M5, "x", "x", "x", 100, 99, 101, 102, 2.0,
               60, grade_for(60), T, T)
    db.insert_signal(s)
    assert s.signal_id in manage.list_open(db, "Asia/Kuala_Lumpur")
    assert manage.add_owner_event(db, n, s.signal_id[:6], "UPDATED", "watching", T)[0]
    assert manage.add_owner_event(db, n, s.signal_id[:6], "CANCELLED", "news", T)[0]
    assert not manage.add_owner_event(db, n, s.signal_id[:6], "CANCELLED", "again", T)[0]
    assert [e["event"] for e in db.events(s.signal_id)] == ["CREATED", "UPDATED", "CANCELLED"] and len(sent) == 2


def test_recorded_spread_can_only_make_costs_worse():
    c = CostConfig(spread=0.3)
    assert with_bar_spread(c, 0.1).spread == 0.3 and with_bar_spread(c, 1.2).spread == 1.2
    assert with_bar_spread(c, float("nan")) is c and with_bar_spread(c, None) is c
    assert with_bar_spread(CostConfig(spread=0.0, bar_spread_mult=0.0), 1.2).spread == 0.0


def test_recorder_reads_the_scanners_calendar_and_never_writes_it(tmp_path, monkeypatch):
    shared = tmp_path / "calendar.csv"
    own = load_config("config/default.toml").news
    monkeypatch.setenv("GBI_SHARED_CALENDAR", str(shared))
    cfg = load_config("config/default.toml").news
    assert (cfg.provider, cfg.calendar_path) == ("file", str(shared))
    assert dataclasses.replace(cfg, provider=own.provider, calendar_path=own.calendar_path) == own  # same settings
    monkeypatch.setattr(provider, "refresh", lambda *a, **k: pytest.fail("the recorder must not download or write"))

    f = NewsFilter(cfg)
    at = pd.Timestamp("2026-12-16 13:20", tz="UTC")
    assert not f.refresh_if_due(at) and not f.check(at).active  # nothing downloaded yet: says so

    shared.write_text("time_utc,title,currency,impact\n2026-12-16 13:30:00+00:00,CPI m/m,USD,high\n")
    assert f.refresh_if_due(at) and f.check(at).blocked
    assert not f.refresh_if_due(at)  # unchanged file is not read again

    shared.write_text("time_u")  # caught mid-write: the loaded events stay
    assert not f.refresh_if_due(at) and f.check(at).blocked


def test_scan_downloads_a_missing_calendar_before_calling_the_filter_inactive(tmp_path, monkeypatch, capsys, m5):
    config = str(Path("config/default.toml").resolve())
    monkeypatch.chdir(tmp_path)  # a fresh folder: no data/calendar.csv
    monkeypatch.setenv("GBI_DB_PATH", str(tmp_path / "gbi.db"))
    monkeypatch.delenv("GBI_SHARED_CALENDAR", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setattr(main, "_mt5_source", lambda cfg: Replay(m5))
    download, today = provider.refresh, pd.Timestamp.now(tz="UTC").isoformat()
    event = {"date": today, "title": "Bank Holiday", "country": "EUR", "impact": "Low"}
    monkeypatch.setattr(provider, "refresh", lambda cache: download(cache, fetch=lambda: [event]))

    assert main.main(["--config", config, "scan", "--models", "A_BBMA"]) == 0
    assert "news filter INACTIVE" not in capsys.readouterr().err
