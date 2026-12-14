"""Live economic-calendar provider.

FairEconomy "this week" JSON (https://nfs.faireconomy.media/ff_calendar_thisweek.json): free, no API key, the same
data many traders know from ForexFactory. IMPORTANT properties (also in docs/NEWS_FILTER.md):
  * UNOFFICIAL feed - no SLA, may change format, throttles aggressive polling (we cache and refresh every 2h).
  * Covers the CURRENT week only. Outside that week, or when the cache is stale, the filter reports INACTIVE.
  * Event times carry a UTC offset and are converted to UTC. Impact: High / Medium / Low / Holiday.
Only a generic User-Agent is sent; no account or user data leaves the machine.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
import urllib.request
from pathlib import Path

import pandas as pd

from gbi.news_filter.calendar import Calendar, CalendarProvider

log = logging.getLogger("gbi.news")
URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
REQUIRED = {"title", "country", "date", "impact"}


class FairEconomyProvider(CalendarProvider):
    name = "faireconomy"

    def __init__(self, cache_path: str | Path = "data/news_calendar.json", url: str = URL, timeout: float = 15.0):
        self.cache_path, self.url, self.timeout = Path(cache_path), url, timeout

    # -- parsing (pure, offline-testable)
    @staticmethod
    def parse(payload: list[dict], fetched_at: pd.Timestamp, source: str = "faireconomy") -> Calendar:
        if not isinstance(payload, list) or not payload:
            raise ValueError("calendar payload is empty or not a list")
        rows = []
        for e in payload:
            if not REQUIRED <= set(e):
                raise ValueError("calendar payload missing required fields")
            rows.append({"time_utc": pd.Timestamp(e["date"]).tz_convert("UTC"), "title": str(e["title"]),
                         "currency": str(e["country"]).upper(), "impact": str(e["impact"]).lower()})
        df = pd.DataFrame(rows).sort_values("time_utc").reset_index(drop=True)
        start = df["time_utc"].min().floor("D")
        return Calendar(df, (start, start + pd.Timedelta(days=7)), fetched_at, source)

    # -- cache
    def _write_cache(self, payload: list[dict], fetched_at: pd.Timestamp) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.cache_path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump({"fetched_at": fetched_at.isoformat(), "events": payload}, f)
        os.replace(tmp, self.cache_path)

    def _read_cache(self) -> Calendar | None:
        if not self.cache_path.exists():
            return None
        try:
            d = json.loads(self.cache_path.read_text())
            return self.parse(d["events"], pd.Timestamp(d["fetched_at"]), "faireconomy (cache)")
        except Exception:
            log.warning("ignoring unreadable calendar cache")
            return None

    def _download(self) -> list[dict]:
        req = urllib.request.Request(self.url, headers={"User-Agent": "gold-signal-research/1.0"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:  # noqa: S310 - fixed https URL
            return json.loads(r.read())

    def fetch(self) -> Calendar:
        """Live download -> cache. On any failure fall back to the cache (its original fetched_at is kept, so
        NewsFilter's staleness rule still applies). Raises only if neither works."""
        now = pd.Timestamp.now(tz="UTC")
        try:
            payload = self._download()
            cal = self.parse(payload, now)
            self._write_cache(payload, now)
            return cal
        except Exception as exc:
            cached = self._read_cache()
            if cached is None:
                raise
            log.warning("calendar download failed (%s); using cache from %s", type(exc).__name__, cached.fetched_at)
            return cached
