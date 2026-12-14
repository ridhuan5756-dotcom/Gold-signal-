import json
from pathlib import Path

import pandas as pd
import pytest

from gbi.backtesting.engine import run_backtest
from gbi.config.settings import NewsConfig
from gbi.core import Style
from gbi.news_filter.calendar import INACTIVE_MSG, Calendar, NewsFilter, build_news_filter
from gbi.news_filter.providers import FairEconomyProvider
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.models import build_strategy

FIX = Path("tests/fixtures/ff_thisweek_sample.json")
FETCHED = pd.Timestamp("2026-12-14 15:00", tz="UTC")
T = lambda s: pd.Timestamp(s, tz="UTC")


@pytest.fixture
def real_cal():
    return FairEconomyProvider.parse(json.loads(FIX.read_text()), FETCHED)


def test_parse_real_snapshot(real_cal):
    ev = real_cal.events
    assert str(ev["time_utc"].dt.tz) == "UTC" and ev["time_utc"].is_monotonic_increasing
    assert set(ev["impact"]) <= {"high", "medium", "low", "holiday"} and "USD" in set(ev["currency"])
    assert real_cal.coverage[1] - real_cal.coverage[0] == pd.Timedelta(days=7)
    # 08:30 US/Eastern in December == 13:30 UTC (offset conversion is correct)
    ppi = ev[ev["title"] == "Core PPI m/m"].iloc[0]["time_utc"]
    assert ppi == T("2026-12-15 13:30")


def test_usd_high_impact_blocks_inside_window_only(real_cal):
    f = NewsFilter(NewsConfig(provider="faireconomy"), calendar=real_cal)
    assert f.check(T("2026-12-15 13:20")).blocked and f.check(T("2026-12-15 13:20")).active
    assert f.check(T("2026-12-15 13:55")).blocked  # 30 min after
    assert not f.check(T("2026-12-15 14:10")).blocked
    st = f.check(T("2026-12-15 11:00"))
    assert st.active and not st.blocked and "faireconomy" in st.message


def _cal(rows):
    df = pd.DataFrame(rows, columns=["time_utc", "title", "currency", "impact"])
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    return Calendar(df, (T("2026-01-01"), T("2026-01-08")), None, "unit")


def test_relevance_rules():
    ev = [("2026-01-02 13:30", "Unemployment Rate", "USD", "medium"), ("2026-01-02 15:00", "Unemployment Claims", "USD", "medium"),
          ("2026-01-02 17:00", "German Ifo", "EUR", "high"), ("2026-01-02 19:00", "Bank Holiday", "USD", "holiday")]
    f = NewsFilter(NewsConfig(), calendar=_cal(ev))
    assert f.check(T("2026-01-02 13:30")).blocked            # medium + keyword
    assert not f.check(T("2026-01-02 15:00")).blocked        # weekly claims must NOT freeze the system
    assert not f.check(T("2026-01-02 17:00")).blocked        # non-USD ignored by default
    assert NewsFilter(NewsConfig(extra_currencies=["EUR"]), calendar=_cal(ev)).check(T("2026-01-02 17:00")).blocked
    assert not f.check(T("2026-01-02 19:00")).blocked


def test_stale_or_out_of_coverage_is_inactive_never_pretends(real_cal):
    f = NewsFilter(NewsConfig(), calendar=real_cal)
    stale = f.check(T("2026-12-17 10:00"))  # 67h after fetch
    assert not stale.active and "stale" in stale.message and "NOT" in stale.message
    far = Calendar(real_cal.events, real_cal.coverage, T("2026-12-30"), "x")
    out = NewsFilter(NewsConfig(), calendar=far).check(T("2026-12-30 12:00"))
    assert not out.active and "does not cover" in out.message
    assert NewsFilter(NewsConfig()).check(T("2026-12-15")).message == INACTIVE_MSG
    assert "DISABLED" in NewsFilter(NewsConfig(enabled=False), calendar=real_cal).check(T("2026-12-15 13:30")).message


def test_provider_download_cache_and_fallback(tmp_path, monkeypatch):
    payload = json.loads(FIX.read_text())
    prov = FairEconomyProvider(tmp_path / "cal.json")
    monkeypatch.setattr(prov, "_download", lambda: payload)
    cal = prov.fetch()
    assert cal.source == "faireconomy" and (tmp_path / "cal.json").exists()
    # network now fails -> served from cache with the ORIGINAL fetch time (so staleness still applies)
    def boom(): raise TimeoutError("down")
    monkeypatch.setattr(prov, "_download", boom)
    cached = prov.fetch()
    assert cached.source.endswith("(cache)") and abs((cached.fetched_at - cal.fetched_at).total_seconds()) < 1
    # no cache + network down -> raises, but NewsFilter.refresh() swallows it and reports INACTIVE with the reason
    p2 = FairEconomyProvider(tmp_path / "none.json")
    monkeypatch.setattr(p2, "_download", boom)
    with pytest.raises(TimeoutError):
        p2.fetch()
    f = NewsFilter(NewsConfig(), provider=p2)
    assert f.refresh() is False
    st = f.check(T("2026-12-15 13:30"))
    assert not st.active and "TimeoutError" in st.message


def test_refresh_respects_interval(tmp_path, monkeypatch, real_cal):
    calls = []
    class P:
        name = "p"
        def fetch(self):
            calls.append(1)
            return Calendar(real_cal.events, real_cal.coverage, pd.Timestamp.now(tz="UTC"), "p")
    f = NewsFilter(NewsConfig(refresh_minutes=120), provider=P())
    assert f.refresh() and not f.refresh() and not f.refresh() and len(calls) == 1
    assert f.refresh(pd.Timestamp.now(tz="UTC") + pd.Timedelta(hours=3)) and len(calls) == 2


def test_malformed_payload_rejected():
    with pytest.raises(ValueError):
        FairEconomyProvider.parse([], FETCHED)
    with pytest.raises(ValueError):
        FairEconomyProvider.parse([{"title": "x"}], FETCHED)


def test_factory_without_provider_is_inactive_and_unknown_provider_errors():
    assert not build_news_filter(NewsConfig(provider="none")).check(T("2026-12-15")).active
    with pytest.raises(ValueError):
        build_news_filter(NewsConfig(provider="bogus"))


def test_backtest_respects_blackout(frames, cfg):
    style = resolve_style(cfg, Style.SCALPING)
    base = frames[style.base_tf].df.index
    all_blocked = pd.DataFrame({"time_utc": pd.date_range(base[0], base[-1], freq="30min"), "title": "US CPI", "currency": "USD", "impact": "high"})
    nf = NewsFilter(cfg.news, events=all_blocked)
    assert run_backtest(build_strategy("A_BBMA", cfg), style, frames, cfg)  # control: trades exist
    assert run_backtest(build_strategy("A_BBMA", cfg), style, frames, cfg, news=nf) == []
