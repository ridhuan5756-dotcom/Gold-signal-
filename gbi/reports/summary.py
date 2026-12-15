"""Daily / weekly Telegram reports and a CSV of every signal, built from the signal database.

A trading day ends at 17:00 New York (gold's daily break); a week ends at Friday's close.
"""
from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

import pandas as pd

from gbi.database.db import Database
from gbi.monitoring.drift import drift_lines

DAYS = ["Isnin", "Selasa", "Rabu", "Khamis", "Jumaat", "Sabtu", "Ahad"]
MAX_LINES = 25  # keeps a message under Telegram's size limit
ONE_DAY = dt.timedelta(days=1)


def trading_day(ts: pd.Timestamp) -> dt.date:
    return (ts.tz_convert("America/New_York") + pd.Timedelta(hours=7)).date()


def journal(db: Database, tz: str) -> pd.DataFrame:
    """One row per signal. `usd` is the estimated result for 0.01 lot (1 oz), after assumed costs."""
    rows = []
    for s in db.journal_rows():
        created = pd.Timestamp(s["created_at"])
        closed = pd.Timestamp(s["closed_at"]) if s["closed_at"] else None
        usd = None
        if s["fill_price"] is not None:
            usd = (s["exit_price"] - s["fill_price"]) * (1 if s["direction"] == "BUY" else -1)
        status = s["result"] or ("CANCELLED" if s["cancelled"] else "OPEN")
        rows.append({
            "time": created.tz_convert(tz).strftime("%Y-%m-%d %H:%M"), "model": s["model"], "side": s["direction"],
            "entry": s["entry"], "sl": s["stop_loss"], "tp": s["tp2"], "fill": s["fill_price"], "exit": s["exit_price"],
            "status": status, "r": s["r_multiple"], "usd": usd, "day": trading_day(created),
            "closed_day": trading_day(closed) if closed is not None else None,
        })
    columns = ["time", "model", "side", "entry", "sl", "tp", "fill", "exit", "status", "r", "usd", "day", "closed_day"]
    return pd.DataFrame(rows, columns=columns)


def export_csv(db: Database, path: str | Path, tz: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    journal(db, tz).drop(columns=["day", "closed_day"]).round(3).to_csv(p, index=False)
    return p


def _money(r: float, usd: float) -> str:
    return f"{r:+.2f}R" + (f" ({'+' if usd >= 0 else '-'}${abs(usd):.2f})" if usd == usd else "")


def _totals(t: pd.DataFrame) -> str:
    r = t["r"].astype(float)
    wins, losses = int((r > 0).sum()), int((r < 0).sum())
    rate = f"{wins / len(r):.0%}" if len(r) else "-"
    usd = t["usd"].astype(float).sum(min_count=1)
    return f"Menang {wins} / Rugi {losses} (win rate {rate})\nUntung/rugi: <b>{_money(r.sum(), usd)}</b>"


def build_report(db: Database, first: dt.date, last: dt.date, tz: str) -> str:
    j = journal(db, tz)
    weekly = first != last
    title = (f"LAPORAN MINGGUAN {first:%d/%m} - {last:%d/%m}" if weekly
             else f"LAPORAN HARIAN {DAYS[first.weekday()]} {first:%d/%m/%Y}")
    # astype(bool): with no signals at all, an empty object mask would select zero columns instead of zero rows
    issued = j[j["day"].map(lambda d: first <= d <= last).astype(bool)]
    closed = j[j["closed_day"].map(lambda d: d is not None and d == d and first <= d <= last).astype(bool)]
    out = [f"<b>{title}</b>", "Mod ujian - bukan duit sebenar", "",
           f"Signal: {len(issued)} (BUY {int((issued['side'] == 'BUY').sum())}, SELL {int((issued['side'] == 'SELL').sum())})",
           f"Trade selesai: {len(closed)}  |  Masih terbuka: {int((j['status'] == 'OPEN').sum())}  |  "
           f"Dibatalkan: {int((issued['status'] == 'CANCELLED').sum())}"]
    if closed.empty:
        out.append("Tiada trade selesai dalam tempoh ini.")
        return "\n".join(out)
    out += [_totals(closed), "", "<b>Ikut model</b>"]
    for model, g in closed.groupby("model"):
        out.append(f"{html.escape(model)}: {len(g)} trade, {_money(g['r'].sum(), g['usd'].sum(min_count=1))}")
    if weekly:
        out += ["", "<b>Ikut hari</b>"]
        for day, g in closed.groupby("closed_day"):
            out.append(f"{DAYS[day.weekday()]} {day:%d/%m}: {len(g)} trade, {_money(g['r'].sum(), g['usd'].sum(min_count=1))}")
        drift = drift_lines(db)
        if drift:
            out += ["", "<b>Live lawan backtest</b>", *(html.escape(x) for x in drift)]
    else:
        out += ["", "<b>Senarai trade</b> (masa signal)"]
        for _, t in closed.head(MAX_LINES).iterrows():
            out.append(f"{t['time'][11:]} {t['side']} {html.escape(t['model'])} @{t['entry']:.2f} - {t['status']} "
                       f"{_money(t['r'], t['usd'])}")
        if len(closed) > MAX_LINES:
            out.append(f"+{len(closed) - MAX_LINES} lagi dalam data/trades.csv")
    out += ["", "<i>$ = anggaran untuk 0.01 lot. Sampel kecil bukan bukti strategi untung.</i>"]
    return "\n".join(out)


def current_period(period: str, now: pd.Timestamp) -> tuple[dt.date, dt.date]:
    """(first, last) trading day of today's daily or weekly report."""
    today = trading_day(now)
    if period == "daily":
        return today, today
    monday = today - ONE_DAY * today.weekday()
    return monday, monday + ONE_DAY * 4


def send_due_reports(db: Database, notifier, now: pd.Timestamp, tz: str) -> list[str]:
    """Send the report of each day / week that has ended and was not sent yet. Retries until delivered."""
    today = trading_day(now)
    day = today - ONE_DAY
    while day.weekday() >= 5:
        day -= ONE_DAY
    monday = today - ONE_DAY * today.weekday()
    if today.weekday() < 5:
        monday -= ONE_DAY * 7
    sent = []
    for kind, first, last in (("daily", day, day), ("weekly", monday, monday + ONE_DAY * 4)):
        done = db.last_report(kind)
        if done is None:  # first run: there is nothing to report from before the bot existed
            db.mark_report(kind, first.isoformat())
        elif done < first.isoformat() and notifier.send(build_report(db, first, last, tz)):
            db.mark_report(kind, first.isoformat())
            sent.append(f"{kind} report {first} sent")
    return sent
