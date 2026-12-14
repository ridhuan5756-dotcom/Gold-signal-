# Economic news filter

## Live provider: FairEconomy "this week" feed
`https://nfs.faireconomy.media/ff_calendar_thisweek.json` - free, no API key (the ForexFactory-style weekly calendar).
Selected because it is the only no-key source that worked from the dev environment; it is **unofficial**.

| Property | Consequence in code |
|---|---|
| No SLA, format may change | strict payload validation (`ValueError`), failure => fall back to cache, never crash the scanner |
| Throttles heavy polling | refresh at most every `refresh_minutes` (120) |
| Current week only | coverage = 7 days from the first event's day; outside it => INACTIVE |
| Times carry a UTC offset | converted to UTC (tested: 08:30 ET = 13:30 UTC in winter) |
| Impact High/Medium/Low/Holiday | ranked; Holiday ignored |

Only a generic User-Agent is sent. The feed is read-only and nothing about you or your account is transmitted.
Cache: `data/news_calendar.json` (git-ignored), written atomically.

## When the filter says what (every signal and Telegram message carries the status text)
| State | active | blocked | Message starts with |
|---|---|---|---|
| Valid calendar, event in window | yes | **yes** | `BLACKOUT: <event>` |
| Valid calendar, nothing in window | yes | no | `News checked (<source>)` |
| No provider / download failed with no cache | **no** | no | `NEWS FILTER INACTIVE - no economic calendar loaded ...` |
| Cache older than `stale_after_hours` (48) | **no** | no | `... calendar is stale ...` |
| Now outside the calendar coverage | **no** | no | `... does not cover current time ...` |
| `enabled = false` | no | no | `NEWS FILTER DISABLED ...` |
INACTIVE never blocks (it cannot know) but is always displayed - the system does not pretend news was checked.

## What blocks
USD events with impact >= `min_impact` (default high) inside `[event - 30 min, event + 30 min]` (`blackout_before_min` /
`blackout_after_min`). Medium-impact USD events block only if the title contains a configured keyword (CPI, PCE, NFP,
FOMC, Federal Funds, Powell, Unemployment Rate, GDP). Weekly *Unemployment Claims* (medium) deliberately does **not**
block - the first draft's broad "Unemployment" keyword would have frozen trading every Thursday. Other currencies are
ignored unless listed in `extra_currencies`.

## Limits (be aware)
- **No history**: the feed cannot supply past weeks, so backtests are news-blind unless you pass a historical calendar:
  `python main.py compare --csv xauusd.csv --news-csv history.csv` (`time_utc,title,currency,impact`). Reports state
  whether news was applied and warn that decisions outside the calendar's coverage were not checked.
- Central-bank *speeches* and surprise events may be missing or late in an unofficial feed.
- Provider swap: implement `CalendarProvider.fetch() -> Calendar` (e.g. a paid/official API) and add it to
  `build_news_filter`; nothing else changes.
