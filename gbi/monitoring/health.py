"""Tell the owner when the scanner is broken or blind, and keep it to one running copy."""
from __future__ import annotations

import html
import os
from pathlib import Path
from typing import IO, Callable

import pandas as pd

FAIL_AFTER = 3  # consecutive failed cycles (~90 s at the default interval)
STALE_AFTER = pd.Timedelta(minutes=30)
REPEAT_EVERY = pd.Timedelta(hours=6)


def market_open(now: pd.Timestamp) -> bool:
    """Gold: Sunday 18:00 to Friday 17:00 New York, with a daily break 17:00-18:00. Holidays are not known."""
    ny = now.tz_convert("America/New_York")
    if ny.weekday() == 5:
        return False
    if ny.weekday() == 6:
        return ny.hour >= 18
    if ny.weekday() == 4 and ny.hour >= 17:
        return False
    return ny.hour != 17


class HealthMonitor:
    """One alert per problem (repeated every 6 h while it lasts) and one message when it is over."""

    def __init__(self, send: Callable[[str], bool]):
        self.send = send
        self.fails = 0
        self._alerted: pd.Timestamp | None = None  # None = no open alert

    def failed(self, now: pd.Timestamp, error: str) -> None:
        self.fails += 1
        if self.fails >= FAIL_AFTER:
            self._alert(now, f"<b>AMARAN: scanner rosak</b>\n{self.fails} kali gagal berturut-turut.\n"
                             f"<code>{html.escape(error[:200])}</code>")

    def ok(self, now: pd.Timestamp, last_close: pd.Timestamp | None) -> None:
        self.fails = 0
        if last_close is None:
            return
        if now - last_close <= STALE_AFTER:
            if self._alerted is not None and self.send("<b>Scanner pulih</b>\nData harga masuk semula."):
                self._alerted = None
        elif market_open(now) and market_open(now - STALE_AFTER):
            self._alert(now, "<b>AMARAN: data harga tak masuk</b>\n"
                             f"Candle terakhir {last_close:%d/%m %H:%M} UTC. Semak MT5 (atau market cuti).")

    def _alert(self, now: pd.Timestamp, text: str) -> None:
        if self._alerted is not None and now - self._alerted < REPEAT_EVERY:
            return
        if self.send(text):  # undelivered (offline) is retried on the next cycle
            self._alerted = now


def start_message(heartbeat: str | Path, now: pd.Timestamp) -> str:
    """Startup notice. How long the scanner was away is the only trace a crash or VPS restart leaves."""
    try:
        last = pd.Timestamp(Path(heartbeat).read_text().strip())
        away = f"Kali terakhir aktif {int((now - last).total_seconds() // 60)} minit lalu."
    except (OSError, ValueError):
        away = "Tiada rekod aktif sebelum ini."
    return f"<b>Scanner dihidupkan</b>\n{away}"


def single_instance(path: str | Path) -> IO | None:
    """Exclusive lock held for the life of the process; None if another scanner already holds it."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    handle = p.open("a+")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle
