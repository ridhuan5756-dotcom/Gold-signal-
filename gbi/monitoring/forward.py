"""Weekly forward report: A_BBMA, A_BBMA_OA and the record-only candidates H, I, from the recorder's database
(opened read-only).

Paper test only. The numbers are cumulative since recording began; R already includes spread and slippage.
"""
from __future__ import annotations

import html
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from gbi.backtesting.metrics import compute_metrics
from gbi.core import Style

MODELS = ("A_BBMA", "A_BBMA_OA", "H_DONCHIAN", "I_LDN_NY", "J_MOMENTUM", "K_PYRAMID")  # BBMA profiles first, then the candidates
MIN_TRADES = 30  # below this a comparison says nothing
SILENT_AFTER = pd.Timedelta(minutes=15)
LABEL = "PAPER TEST - signal sahaja, tiada order. Bukan bukti untung."


def _read(db_path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(signals with a cancelled flag, closed trades in closing order). Never writes."""
    uri = db_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as con:
        signals = pd.read_sql_query(
            """SELECT s.signal_id, s.model, s.style, s.created_at, EXISTS(
                 SELECT 1 FROM signal_events e WHERE e.signal_id=s.signal_id AND e.event='CANCELLED') AS cancelled
               FROM signals s""", con)
        trades = pd.read_sql_query(
            """SELECT s.model, s.style, o.r_multiple AS r FROM signal_outcomes o
               JOIN signals s USING(signal_id) ORDER BY o.closed_at""", con)
    return signals, trades


def _recorder_line(db_path: Path, now: pd.Timestamp) -> str:
    try:
        last = pd.Timestamp(db_path.with_name("heartbeat.txt").read_text().strip())
    except (OSError, ValueError):
        return "AMARAN: tiada heartbeat - perakam mungkin tidak berjalan"
    age = now - last
    if age > SILENT_AFTER:
        return f"AMARAN: perakam senyap sejak {age.total_seconds() / 3600:.1f} jam lalu"
    return "Perakam: aktif"


def _block(model: str, style: str, signals: pd.DataFrame, trades: pd.DataFrame) -> list[str]:
    s = signals[(signals["model"] == model) & (signals["style"] == style)]
    t = trades[(trades["model"] == model) & (trades["style"] == style)].dropna(subset=["r"])
    n, cancelled = len(t), int(s["cancelled"].sum())
    head = f"{model}: signal {len(s)}" + (f" ({cancelled} batal)" if cancelled else "") + f" | ditutup {n}"
    if n:
        m = compute_metrics(t[["r"]])
        stats = f"  win {m['win_rate']:.0%} | purata {m['expectancy_r']:+.2f}R | max drawdown {m['max_drawdown_r']:.1f}R"
    else:
        stats = "  win - | purata - | max drawdown -"
    out = [head, stats]
    if n < MIN_TRADES:
        out.append(f"  SAMPEL KECIL: {n} trade, kurang daripada {MIN_TRADES} - belum boleh buat kesimpulan")
    return out


def build_report(db_path: str | Path, now: pd.Timestamp, tz: str) -> str:
    db_path = Path(db_path)
    if not db_path.is_file():
        raise FileNotFoundError(f"recorder database not found: {db_path}")
    signals, trades = _read(db_path)
    since = "belum ada signal direkod"
    if len(signals):
        since = f"signal pertama {pd.to_datetime(signals['created_at'], utc=True).min().tz_convert(tz):%d/%m/%Y}"
    out = [LABEL, "Laporan forward mingguan: " + " | ".join(MODELS),
           f"{now.tz_convert(tz):%d/%m/%Y %H:%M} | {since}", _recorder_line(db_path, now)]
    for style in (Style.SCALPING.value, Style.INTRADAY.value):
        out += ["", f"== {style} =="]
        for model in MODELS:
            out += _block(model, style, signals, trades)
    out += ["", "R selepas spread dan slippage. Kumulatif sejak mula rakam."]
    return "\n".join(out)


def run(db_path: str | Path, tz: str, send: bool, notifier=None, now: pd.Timestamp | None = None) -> int:
    """Print the report and, with `send`, deliver it. Non-zero exit if it could not be built or delivered."""
    try:
        text = build_report(db_path, now or pd.Timestamp.now(tz="UTC"), tz)
    except (OSError, sqlite3.Error, pd.errors.DatabaseError) as exc:
        text = f"{LABEL}\nLaporan forward GAGAL: {type(exc).__name__}: {exc}"
        print(text)
        if send and notifier is not None:
            notifier.send(html.escape(f"{LABEL}\nLaporan forward GAGAL: pangkalan data perakam tidak dapat dibaca."))
        return 1
    print(text)
    if not send:
        return 0
    if notifier is None or not notifier.send(html.escape(text)):
        print("NOT sent: Telegram is not configured or rejected the message")
        return 1
    print("sent to Telegram")
    return 0
