"""Economic-news blackout filter. Never claims a check it did not perform.

Status rules (all reported verbatim in every signal):
  * no calendar loaded / cache stale / now outside the calendar's coverage  -> INACTIVE (NOT checked)
  * calendar valid and no relevant event in the window                      -> active, not blocked
  * relevant USD event inside [now - after, now + before]                    -> active, BLOCKED
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from gbi.config.settings import NewsConfig

log = logging.getLogger("gbi.news")

INACTIVE_MSG = "NEWS FILTER INACTIVE - no economic calendar loaded; news risk was NOT checked"
IMPACT_RANK = {"holiday": -1, "low": 0, "medium": 1, "high": 2}


@dataclass(frozen=True)
class NewsStatus:
    active: bool  # was a real, current calendar consulted?
    blocked: bool
    message: str


@dataclass
class Calendar:
    events: pd.DataFrame  # columns: time_utc (UTC), title, currency, impact
    coverage: tuple[pd.Timestamp, pd.Timestamp] | None
    fetched_at: pd.Timestamp | None  # None => static/historical (no staleness check)
    source: str


class CalendarProvider:
    name = "base"

    def fetch(self) -> Calendar:  # pragma: no cover - interface
        raise NotImplementedError


def calendar_from_csv(path: str | Path) -> Calendar:
    """CSV columns: time_utc,title,currency,impact (impact high|medium|low). Coverage = event span +/- 1 day."""
    df = pd.read_csv(path)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    df = df.sort_values("time_utc").reset_index(drop=True)
    return _static_calendar(df, f"csv:{Path(path).name}")


def _static_calendar(df: pd.DataFrame, source: str) -> Calendar:
    cov = (df["time_utc"].min() - pd.Timedelta(days=1), df["time_utc"].max() + pd.Timedelta(days=1)) if len(df) else None
    return Calendar(df, cov, None, source)


class CSVProvider(CalendarProvider):
    name = "csv"

    def __init__(self, path: str | Path):
        self.path = path

    def fetch(self) -> Calendar:
        return calendar_from_csv(self.path)


class NewsFilter:
    def __init__(self, cfg: NewsConfig, events: pd.DataFrame | None = None, calendar: Calendar | None = None,
                 provider: CalendarProvider | None = None):
        self.cfg = cfg
        self.provider = provider
        self.calendar = calendar
        if calendar is None and events is not None:  # backwards-compatible: static events (tests / historical)
            self.calendar = _static_calendar(events, "static")
        self.last_error = ""

    @property
    def events(self) -> pd.DataFrame | None:
        return self.calendar.events if self.calendar else None

    def refresh(self, now: pd.Timestamp | None = None) -> bool:
        """Re-fetch when the calendar is missing or older than `refresh_minutes`. Never raises."""
        if not self.cfg.enabled or self.provider is None:
            return False
        now = now or pd.Timestamp.now(tz="UTC")
        cal = self.calendar
        if cal is not None and cal.fetched_at is not None and now - cal.fetched_at < pd.Timedelta(minutes=self.cfg.refresh_minutes):
            return False
        try:
            self.calendar = self.provider.fetch()
            self.last_error = ""
            return True
        except Exception as exc:  # network down, throttled, bad payload: keep whatever we had
            self.last_error = f"{type(exc).__name__}"
            log.warning("news calendar refresh failed: %s", self.last_error)
            return False

    def _blocks(self, title: str, currency: str, impact: str) -> bool:
        cfg = self.cfg
        rank = IMPACT_RANK.get(str(impact).lower(), 0)
        cur = str(currency).upper()
        if cur != "USD" and cur not in {c.upper() for c in cfg.extra_currencies}:
            return False
        if rank >= IMPACT_RANK[cfg.min_impact.lower()]:
            return True
        return rank >= IMPACT_RANK["medium"] and any(k.lower() in title.lower() for k in cfg.keywords)

    def check(self, now: pd.Timestamp) -> NewsStatus:
        cfg = self.cfg
        if not cfg.enabled:
            return NewsStatus(False, False, "NEWS FILTER DISABLED by configuration; news NOT checked")
        cal = self.calendar
        if cal is None or cal.events.empty:
            why = f" (last fetch error: {self.last_error})" if self.last_error else ""
            return NewsStatus(False, False, INACTIVE_MSG + why)
        if cal.fetched_at is not None and now - cal.fetched_at > pd.Timedelta(hours=cfg.stale_after_hours):
            return NewsStatus(False, False, f"NEWS FILTER INACTIVE - calendar is stale (fetched {cal.fetched_at:%Y-%m-%d %H:%M} UTC); news NOT checked")
        if cal.coverage and not (cal.coverage[0] <= now <= cal.coverage[1]):
            return NewsStatus(False, False, "NEWS FILTER INACTIVE - calendar does not cover current time; news NOT checked")
        lo, hi = now - pd.Timedelta(minutes=cfg.blackout_after_min), now + pd.Timedelta(minutes=cfg.blackout_before_min)
        ev = cal.events
        for _, e in ev[(ev["time_utc"] >= lo) & (ev["time_utc"] <= hi)].iterrows():
            if self._blocks(str(e["title"]), str(e.get("currency", "USD")), str(e.get("impact", "high"))):
                return NewsStatus(True, True, f"BLACKOUT: {e['title']} ({e.get('currency', 'USD')}) at {e['time_utc']:%H:%M} UTC")
        return NewsStatus(True, False, f"News checked ({cal.source}): no relevant event in blackout window")

    @staticmethod
    def load_csv(path: str | Path) -> pd.DataFrame:
        return calendar_from_csv(path).events


def build_news_filter(cfg: NewsConfig) -> NewsFilter:
    """Factory from config. Performs the first refresh immediately (live use); network errors never raise."""
    from gbi.news_filter.providers import FairEconomyProvider

    prov: CalendarProvider | None
    if cfg.provider == "faireconomy":
        prov = FairEconomyProvider(cfg.cache_path)
    elif cfg.provider == "csv" and cfg.calendar_path:
        prov = CSVProvider(cfg.calendar_path)
    elif cfg.provider in ("none", "csv", ""):
        prov = None
    else:
        raise ValueError(f"Unknown news provider {cfg.provider!r}")
    nf = NewsFilter(cfg, provider=prov)
    nf.refresh()
    return nf
