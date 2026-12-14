"""Telegram delivery (stdlib only). The token is read from the environment and never logged."""
from __future__ import annotations

import html
import json
import logging
import os
import urllib.parse
import urllib.request
from typing import Callable

import pandas as pd

from gbi.core import Signal

log = logging.getLogger("gbi.telegram")
Sender = Callable[[str, str, str], None]


def format_signal(s: Signal) -> str:
    e = html.escape
    nz = "\n".join(f"- {e(x)}" for x in s.reasons)
    inv = "\n".join(f"- {e(x)}" for x in s.invalidations)
    return (
        "<b>GOLD BBMA INTELLIGENCE</b>\n\n"
        f"Instrument: {e(s.instrument)}\nStyle: {s.style.value}\nDirection: <b>{s.direction.value}</b>\n"
        f"Model: {e(s.model)}  |  Grade: {s.grade.value}\n\n"
        f"Entry: {s.entry:.2f}\nStop Loss: {s.stop_loss:.2f}\nTP1: {s.tp1:.2f}\nTP2: {s.tp2:.2f}\nRR: 1:{s.rr:.2f}\n\n"
        f"Timeframe: {s.timeframe.value}\nBBMA Setup: {e(s.setup)}\nHTF Bias: {e(s.htf_bias)}\n"
        f"Market Structure: {e(s.structure_confirmation)}\nConfidence: {s.confidence:.0f}/100\n\n"
        f"Analysis:\n{nz}\n\nInvalidation:\n{inv}\n\n"
        f"News: {e(s.news_status)}\nExpires: {s.expires_at:%Y-%m-%d %H:%M} UTC\n"
        f"Signal timestamp: {s.created_at:%Y-%m-%d %H:%M} UTC\nID: <code>{s.signal_id}</code>\n\n"
        "<i>Signal only - no order is placed. You decide and execute manually.</i>")


def format_event(signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp) -> str:
    icon = {"TP1": "TP1 HIT", "TP2": "TP2 HIT - CLOSED", "SL": "STOP LOSS HIT - CLOSED", "CANCELLED": "SIGNAL CANCELLED",
            "UPDATED": "SIGNAL UPDATE", "EXPIRED": "SIGNAL EXPIRED", "TIME": "TIME EXIT"}.get(event, event)
    p = f"\nPrice: {price:.2f}" if price is not None else ""
    return f"<b>{icon}</b>\nID: <code>{signal_id}</code>{p}\n{html.escape(note)}\n{ts:%Y-%m-%d %H:%M} UTC"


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
                 banner: str = ""):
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
        return self.send(head + format_signal(s))

    def event(self, signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp) -> bool:
        return self.send(format_event(signal_id, event, price, note, ts))
