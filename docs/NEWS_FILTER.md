# Economic news filter

## Live: ForexFactory weekly calendar
`[news] provider = "forexfactory"` downloads `https://nfs.faireconomy.media/ff_calendar_thisweek.json` (free, no key,
**unofficial**, current week only) every `refresh_hours` and merges it into `data/calendar.csv`. The file is written
whole (temporary file, then rename). Only a generic User-Agent is sent. A failed download keeps the old cache.
`python main.py news-update` downloads it now and lists the coming US events.

## What the filter says
| State | checked | blocked |
|---|---|---|
| Calendar loaded, relevant event in the window | yes | **yes** (`BLACKOUT: <event>`) |
| Calendar loaded, nothing in the window | yes | no |
| No calendar file / empty | **no** (`NEWS FILTER INACTIVE`) | no |
| Now more than 1 day outside the calendar | **no** (does not cover current time) | no |
| `enabled = false` | no (`DISABLED`) | no |

"Not checked" never blocks, but it is always shown on the signal.

## What blocks
USD events rated high, or not rated low and matching a configured keyword, inside the blackout window
(`blackout_before_min` / `blackout_after_min`).

## Backtests
The feed has no history, so backtests are news-blind unless you pass your own calendar:

```
python main.py compare --csv xauusd.csv --news-csv history.csv     # also: research, optimise
```

Columns: `time_utc,title,currency,impact`. The report says whether news was applied. Decisions on dates outside the
file were not checked.

## Limits
- Speeches and surprise events may be missing or late in an unofficial feed.
- There is no age limit on the cache: known events keep blocking for as long as the calendar covers the time.
