import pandas as pd

from gbi.config.settings import CostConfig, NewsConfig
from gbi.core import Direction, Signal, Style, Timeframe, grade_for
from gbi.database.db import Database
from gbi.news_filter import provider
from gbi.news_filter.calendar import NewsFilter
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
