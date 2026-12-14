"""Economic-news blackout filter. Never claims a check it did not perform."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from gbi.config.settings import NewsConfig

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
        if events is None and cfg.enabled and cfg.calendar_path and Path(cfg.calendar_path).exists():
            self.events = self.load_csv(cfg.calendar_path)

    @staticmethod
    def load_csv(path: str | Path) -> pd.DataFrame:
        df = pd.read_csv(path)
        df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
        return df.sort_values("time_utc").reset_index(drop=True)

    def _relevant(self, title: str, currency: str, impact: str) -> bool:
        if str(impact).lower() != "high" and not any(k.lower() in title.lower() for k in self.cfg.keywords):
            return False
        return str(currency).upper() == "USD" or any(k.lower() in title.lower() for k in self.cfg.keywords)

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
