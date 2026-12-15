"""Economic-news blackout filter. Never claims a check it did not perform."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from gbi.config.settings import NewsConfig
from gbi.news_filter import provider

INACTIVE_MSG = "NEWS FILTER INACTIVE - no economic calendar loaded; news risk was NOT checked"


@dataclass(frozen=True)
class NewsStatus:
    active: bool  # was a real calendar consulted?
    blocked: bool
    message: str


class NewsFilter:
    """Calendar CSV columns: time_utc,title,currency,impact (impact: high|medium|low).

    No calendar provider is bundled: supply a CSV exported from a source you trust. Without
    one the filter reports itself INACTIVE (it does not silently pass).
    """

    def __init__(self, cfg: NewsConfig, events: pd.DataFrame | None = None):
        self.cfg = cfg
        self.events = events
        self._fetched: pd.Timestamp | None = None
        self._signature: tuple[int, int] | None = None  # of the shared file last read (provider "file")
        if events is None:
            if cfg.provider == "file":
                self._reload_shared()
            else:
                self._load()

    def _load(self) -> None:
        if self.cfg.enabled and self.cfg.calendar_path and Path(self.cfg.calendar_path).exists():
            self.events = self.load_csv(self.cfg.calendar_path)

    def _reload_shared(self) -> bool:
        """Read a calendar that another process downloads; never writes it. True if it was (re)read.

        A missing, half-written or broken file keeps the events already loaded and is tried again.
        """
        if not (self.cfg.enabled and self.cfg.calendar_path):
            return False
        try:
            st = Path(self.cfg.calendar_path).stat()
            signature = (st.st_mtime_ns, st.st_size)  # taken before reading: a write in progress is read again
            if signature == self._signature:
                return False
            events = self.load_csv(self.cfg.calendar_path)
        except (OSError, ValueError, KeyError):
            return False
        self.events, self._signature = events, signature
        return True

    def refresh_if_due(self, now: pd.Timestamp) -> bool:
        """Live use: re-download every `refresh_hours` (provider "forexfactory"), or re-read the shared file
        whenever it changes (provider "file"). True if the calendar was updated."""
        c = self.cfg
        if c.provider == "file":
            return self._reload_shared()
        if not c.enabled or c.provider != "forexfactory" or not c.calendar_path:
            return False
        if self._fetched is not None and now - self._fetched < pd.Timedelta(hours=c.refresh_hours):
            return False
        self._fetched = now  # also after a failure, so the source is not hammered
        ok = provider.refresh(c.calendar_path)
        self._load()
        return ok

    @staticmethod
    def load_csv(path: str | Path) -> pd.DataFrame:
        df = pd.read_csv(path)
        df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
        return df.sort_values("time_utc").reset_index(drop=True)

    def _relevant(self, title: str, currency: str, impact: str) -> bool:
        """Gold reacts to US news: high impact, or a listed keyword that is not rated low."""
        if str(currency).upper() != "USD":
            return False
        impact = str(impact).lower()
        return impact == "high" or (impact != "low" and any(k.lower() in title.lower() for k in self.cfg.keywords))

    def check(self, now: pd.Timestamp) -> NewsStatus:
        if not self.cfg.enabled:
            return NewsStatus(False, False, "NEWS FILTER DISABLED by configuration; news NOT checked")
        if self.events is None or self.events.empty:
            return NewsStatus(False, False, INACTIVE_MSG)
        lo = now - pd.Timedelta(minutes=self.cfg.blackout_after_min)
        hi = now + pd.Timedelta(minutes=self.cfg.blackout_before_min)
        win = self.events[(self.events["time_utc"] >= lo) & (self.events["time_utc"] <= hi)]
        for _, e in win.iterrows():
            if self._relevant(str(e["title"]), str(e.get("currency", "USD")), str(e.get("impact", "high"))):
                return NewsStatus(True, True, f"BLACKOUT: {e['title']} at {e['time_utc']:%H:%M} UTC")
        cov = self.events["time_utc"]
        if now < cov.min() - pd.Timedelta(days=1) or now > cov.max() + pd.Timedelta(days=1):
            return NewsStatus(False, False, "NEWS FILTER INACTIVE - calendar does not cover current time; news NOT checked")
        return NewsStatus(True, False, "News checked: no high-impact USD event in blackout window")
