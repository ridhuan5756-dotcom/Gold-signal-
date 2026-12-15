"""Telegram delivery (stdlib only). The token is read from the environment and never logged."""
from __future__ import annotations

import html
import json
import logging
import os
import re
import urllib.parse
import urllib.request
from typing import Callable

import pandas as pd

from gbi.core import Signal

log = logging.getLogger("gbi.telegram")
Sender = Callable[[str, str, str], None]


_TZ_NAMES = {"UTC": "UTC", "Asia/Kuala_Lumpur": "MYT"}
_STRIP_SCORE = re.compile(r"\s*\+\d+(\.\d+)?$")  # "...aligned +15" -> "...aligned"
_RISKS = re.compile(r"Risks?:\s*(.+)$", re.S)


def _clock(ts: pd.Timestamp, tz: str) -> str:
    ts = pd.Timestamp(ts)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts
    return f"{ts.tz_convert(tz):%H:%M} {_TZ_NAMES.get(tz, tz)}"


def _bullets(items, limit: int) -> str:
    return "\n".join(f"• {html.escape(x)}" for x in list(items)[:limit])


def format_signal(s: Signal, tz: str = "UTC") -> str:
    """Short, scannable signal card: direction and levels first, a few reasons, then when it expires."""
    e = html.escape
    buy = s.direction.value == "BUY"
    sign = 1 if buy else -1
    risk, to1, to2 = abs(s.entry - s.stop_loss), (s.tp1 - s.entry) * sign, (s.tp2 - s.entry) * sign
    levels = (f"Entry  {s.entry:.2f}\nSL     {s.stop_loss:.2f}   -{risk:.2f}\n"
              f"TP1    {s.tp1:.2f}   {to1:+.2f}\nTP2    {s.tp2:.2f}   {to2:+.2f}\nRR     1 : {s.rr:.2f}")
    analyst = next((r for r in s.reasons if r.startswith("Analyst:")), "")
    caution = _RISKS.search(analyst)
    why = [x for x in [s.structure_confirmation, *s.reasons] if x and not x.startswith("Analyst:")]
    why = list(dict.fromkeys(_STRIP_SCORE.sub("", x) for x in why))
    news = s.news_status
    news_line = ("📰 Berita: selamat" if "no high-impact" in news.lower() and "inactive" not in news.lower()
                 else f"⚠️ {e(news)}")
    parts = [
        f"{'🟢' if buy else '🔴'} <b>{s.direction.value} {e(s.instrument)}</b>  ·  {s.timeframe.value} {s.style.value.title()}\n"
        f"<i>{e(s.model)}  ·  Gred {s.grade.value}  ·  {s.confidence:.0f}/100</i>",
        f"<pre>{levels}</pre>",
        f"<b>Kenapa</b>  <i>({e(s.setup)}, HTF {e(s.htf_bias)})</i>\n{_bullets(why, 4)}",
    ]
    if caution:
        parts.append(f"⚠️ {e(caution.group(1).strip())}")
    parts += [
        f"<b>Batal jika</b>\n{_bullets(s.invalidations, 3)}",
        f"⏳ Sah sehingga <b>{_clock(s.expires_at, tz)}</b>   ·   signal {_clock(s.created_at, tz)}\n{news_line}",
        f"<code>{s.signal_id[:8]}</code>   <i>Signal sahaja, tiada order dibuat.</i>",
    ]
    return "\n\n".join(parts)


_EVENT_TITLES = {"TP1": "🎯 TP1 kena", "TP2": "✅ TP2 kena - tutup", "SL": "🛑 Stop loss kena - tutup",
                 "CANCELLED": "🚫 Signal dibatalkan", "UPDATED": "✏️ Kemas kini", "EXPIRED": "⌛ Signal tamat tempoh",
                 "TIME": "⏱ Keluar ikut masa"}


def format_event(signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp,
                 tz: str = "UTC") -> str:
    price_line = f"  ·  <b>{price:.2f}</b>" if price is not None else ""
    return (f"<b>{_EVENT_TITLES.get(event, event)}</b>{price_line}\n{html.escape(note)}\n"
            f"<code>{signal_id[:8]}</code>  ·  {_clock(ts, tz)}")


def format_summary(title: str, df: pd.DataFrame) -> str:
    if df.empty:
        return f"<b>{html.escape(title)}</b>\nNo closed signals in this period."
    r = df["r_multiple"].astype(float)
    wins = int((r > 0).sum())
    lines = [f"<b>{html.escape(title)}</b>", f"Closed: {len(r)}  Wins: {wins}  Win rate: {wins / len(r):.0%}",
             f"Net: {r.sum():+.2f}R  Expectancy: {r.mean():+.2f}R"]
    for m, g in df.groupby("model"):
        lines.append(f"- {m}: {len(g)} sig, {g['r_multiple'].sum():+.2f}R")
    lines.append("<i>Small samples are not evidence of an edge.</i>")
    return "\n".join(lines)


def _http_sender(token: str) -> Sender:
    def send(chat_id: str, text: str, parse_mode: str) -> None:
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": text, "parse_mode": parse_mode,
                                       "disable_web_page_preview": "true"}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
            if not body.get("ok"):
                raise RuntimeError("Telegram API rejected the message")
    return send


def recent_chats(token: str) -> list[tuple[int, str]]:
    """(chat id, name) of chats that recently wrote to the bot - to fill in TELEGRAM_CHAT_ID."""
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=15) as resp:
        updates = json.loads(resp.read()).get("result", [])
    chats = {}
    for u in updates:
        chat = (u.get("message") or u.get("channel_post") or {}).get("chat")
        if chat:
            chats[chat["id"]] = chat.get("title") or chat.get("first_name") or chat.get("username") or "?"
    return list(chats.items())


class TelegramNotifier:
    def __init__(self, token: str | None = None, chat_id: str | None = None, sender: Sender | None = None,
                 banner: str = "", tz: str = "UTC"):
        self.tz = tz  # clock shown in messages (signals themselves are timed in UTC)
        self.banner = banner  # shown above every signal, e.g. a paper-test warning
        token = token or os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", "")
        self.sender = sender or (_http_sender(token) if token and self.chat_id else None)
        self.outbox: list[str] = []  # also useful for dry-run inspection/tests

    @property
    def live(self) -> bool:
        return self.sender is not None

    def send(self, text: str) -> bool:
        self.outbox.append(text)
        if not self.sender:
            log.info("telegram dry-run (no token/chat configured)")
            return False
        try:
            self.sender(self.chat_id, text, "HTML")
            return True
        except Exception as exc:  # never crash the scanner on delivery errors; never log the token
            log.error("telegram send failed: %s", type(exc).__name__)
            return False

    def signal(self, s: Signal) -> bool:
        head = f"<b>{html.escape(self.banner)}</b>\n\n" if self.banner else ""
        return self.send(head + format_signal(s, self.tz))

    def event(self, signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp) -> bool:
        return self.send(format_event(signal_id, event, price, note, ts, self.tz))
