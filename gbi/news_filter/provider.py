"""Optional economic-calendar download (ForexFactory weekly JSON). Off unless enabled in the config.

The cache is merged, never replaced, so a calendar history builds up for later research.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from pathlib import Path
from typing import Callable

import pandas as pd

log = logging.getLogger("gbi.news")
URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
COLUMNS = ["time_utc", "title", "currency", "impact"]


def parse_forexfactory(items: list[dict]) -> pd.DataFrame:
    rows = [{"time_utc": pd.Timestamp(i["date"]).tz_convert("UTC"), "title": str(i["title"]),
             "currency": str(i["country"]).upper(), "impact": str(i["impact"]).lower()}
            for i in items if i.get("date") and i.get("title")]
    return pd.DataFrame(rows, columns=COLUMNS)


def _download() -> list[dict]:
    req = urllib.request.Request(URL, headers={"User-Agent": "gold-signal-scanner"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read(2_000_000))


def refresh(cache: str | Path, fetch: Callable[[], list[dict]] = _download) -> bool:
    """Download and merge into the cache. False (and the old cache stays) if anything goes wrong."""
    path = Path(cache)
    try:
        new = parse_forexfactory(fetch())
        if new.empty:
            raise ValueError("calendar is empty")
        if path.exists():
            old = pd.read_csv(path)
            old["time_utc"] = pd.to_datetime(old["time_utc"], utc=True)
            # this week's download supersedes what was cached for the same span (events get rescheduled)
            new = pd.concat([old[old["time_utc"] < new["time_utc"].min()], new])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        new.sort_values("time_utc").to_csv(tmp, index=False)
        os.replace(tmp, path)  # a reader never sees half a file
        return True
    except Exception as exc:  # the scanner must keep running; a stale cache reports itself INACTIVE
        log.warning("calendar refresh failed: %s", type(exc).__name__)
        return False
