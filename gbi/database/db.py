"""SQLite persistence. Signals and their events are append-only (enforced by triggers)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd

from gbi.core import Signal

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS candles(
  symbol TEXT, tf TEXT, time TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL,
  PRIMARY KEY(symbol, tf, time));
CREATE TABLE IF NOT EXISTS indicator_values(
  symbol TEXT, tf TEXT, time TEXT, values_json TEXT, PRIMARY KEY(symbol, tf, time));
CREATE TABLE IF NOT EXISTS bbma_setups(
  id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, tf TEXT, bar_time TEXT, kind TEXT, side TEXT,
  detected_at TEXT, UNIQUE(symbol, tf, bar_time, kind, side));
CREATE TABLE IF NOT EXISTS signals(
  signal_id TEXT PRIMARY KEY, model TEXT NOT NULL, instrument TEXT NOT NULL, style TEXT NOT NULL,
  direction TEXT NOT NULL, setup TEXT NOT NULL, timeframe TEXT NOT NULL, htf_bias TEXT, bbma_confirmation TEXT,
  structure_confirmation TEXT, entry REAL NOT NULL, stop_loss REAL NOT NULL, tp1 REAL NOT NULL, tp2 REAL NOT NULL,
  rr REAL NOT NULL, confidence REAL NOT NULL, grade TEXT NOT NULL, created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
  reasons_json TEXT, invalidations_json TEXT, news_status TEXT, regime TEXT, params_version TEXT);
CREATE TABLE IF NOT EXISTS signal_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id TEXT NOT NULL REFERENCES signals(signal_id),
  event TEXT NOT NULL CHECK(event IN ('CREATED','UPDATED','CANCELLED','TP1','TP2','SL','EXPIRED','TIME')),
  price REAL, note TEXT, ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS signal_revisions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id TEXT NOT NULL REFERENCES signals(signal_id),
  field TEXT NOT NULL CHECK(field IN ('stop_loss','tp1','tp2')), old_value REAL NOT NULL, new_value REAL NOT NULL,
  reason TEXT NOT NULL, ts TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS signal_outcomes(
  signal_id TEXT PRIMARY KEY REFERENCES signals(signal_id), result TEXT NOT NULL, r_multiple REAL,
  closed_at TEXT NOT NULL, tp1_hit INTEGER);
CREATE TABLE IF NOT EXISTS strategy_params(
  version TEXT PRIMARY KEY, params_json TEXT NOT NULL, created_at TEXT NOT NULL, approved_by TEXT);
CREATE TABLE IF NOT EXISTS backtest_runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, model TEXT, style TEXT, data_label TEXT, params_json TEXT,
  metrics_json TEXT);
CREATE TABLE IF NOT EXISTS backtest_trades(run_id INTEGER REFERENCES backtest_runs(id), trade_json TEXT);
CREATE TABLE IF NOT EXISTS ai_analysis_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, signal_id TEXT, provider TEXT, prompt TEXT, response TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS news_events(time_utc TEXT, title TEXT, currency TEXT, impact TEXT);
CREATE TRIGGER IF NOT EXISTS signals_no_update BEFORE UPDATE ON signals
  BEGIN SELECT RAISE(ABORT, 'signals are immutable; append a signal_event instead'); END;
CREATE TRIGGER IF NOT EXISTS signals_no_delete BEFORE DELETE ON signals
  BEGIN SELECT RAISE(ABORT, 'signals are immutable'); END;
CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON signal_events
  BEGIN SELECT RAISE(ABORT, 'signal_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON signal_events
  BEGIN SELECT RAISE(ABORT, 'signal_events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS revisions_no_update BEFORE UPDATE ON signal_revisions
  BEGIN SELECT RAISE(ABORT, 'signal_revisions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS revisions_no_delete BEFORE DELETE ON signal_revisions
  BEGIN SELECT RAISE(ABORT, 'signal_revisions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON signal_outcomes
  BEGIN SELECT RAISE(ABORT, 'signal_outcomes are write-once'); END;
"""

TERMINAL = ("TP2", "SL", "CANCELLED", "EXPIRED", "TIME")


class Database:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(path))
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        self.con.execute("INSERT OR IGNORE INTO schema_meta VALUES('version','1')")
        self.con.commit()

    def close(self) -> None:
        self.con.close()

    # ---- market data
    def save_candles(self, symbol: str, tf: str, df: pd.DataFrame) -> None:
        rows = [(symbol, tf, t.isoformat(), r.open, r.high, r.low, r.close, r.volume) for t, r in df.iterrows()]
        self.con.executemany("INSERT OR IGNORE INTO candles VALUES(?,?,?,?,?,?,?,?)", rows)
        self.con.commit()

    def save_setup(self, symbol: str, tf: str, bar_time: pd.Timestamp, kind: str, side: str) -> None:
        self.con.execute("INSERT OR IGNORE INTO bbma_setups(symbol,tf,bar_time,kind,side,detected_at) VALUES(?,?,?,?,?,?)",
                         (symbol, tf, bar_time.isoformat(), kind, side, pd.Timestamp.now(tz="UTC").isoformat()))
        self.con.commit()

    # ---- signals
    def insert_signal(self, s: Signal, params_version: str = "default") -> bool:
        """Returns False if this signal id already exists (dedupe)."""
        try:
            self.con.execute(
                "INSERT INTO signals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (s.signal_id, s.model, s.instrument, s.style.value, s.direction.value, s.setup, s.timeframe.value,
                 s.htf_bias, s.bbma_confirmation, s.structure_confirmation, s.entry, s.stop_loss, s.tp1, s.tp2, s.rr,
                 s.confidence, s.grade.value, s.created_at.isoformat(), s.expires_at.isoformat(),
                 json.dumps(list(s.reasons)), json.dumps(list(s.invalidations)), s.news_status, s.regime, params_version))
        except sqlite3.IntegrityError:
            return False
        self.add_event(s.signal_id, "CREATED", s.entry, "signal created", s.created_at, commit=False)
        self.con.commit()
        return True

    def add_event(self, signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp, commit: bool = True) -> None:
        self.con.execute("INSERT INTO signal_events(signal_id,event,price,note,ts) VALUES(?,?,?,?,?)",
                         (signal_id, event, price, note, ts.isoformat()))
        if commit:
            self.con.commit()

    def add_revision(self, signal_id: str, field: str, old: float, new: float, reason: str, ts: pd.Timestamp) -> None:
        self.con.execute("INSERT INTO signal_revisions(signal_id,field,old_value,new_value,reason,ts) VALUES(?,?,?,?,?,?)",
                         (signal_id, field, old, new, reason, ts.isoformat()))

    def revisions(self, signal_id: str) -> list[sqlite3.Row]:
        return self.con.execute("SELECT * FROM signal_revisions WHERE signal_id=? ORDER BY id", (signal_id,)).fetchall()

    def effective_levels(self, signal_id: str) -> dict[str, float]:
        """Original levels with every revision applied (latest wins). `risk0` is the ORIGINAL 1R distance."""
        s = self.con.execute("SELECT entry,stop_loss,tp1,tp2 FROM signals WHERE signal_id=?", (signal_id,)).fetchone()
        lv = {"entry": s["entry"], "stop_loss": s["stop_loss"], "tp1": s["tp1"], "tp2": s["tp2"], "risk0": abs(s["entry"] - s["stop_loss"])}
        for r in self.revisions(signal_id):
            lv[r["field"]] = r["new_value"]
        return lv

    def record_outcome(self, signal_id: str, result: str, r: float, closed_at: pd.Timestamp, tp1_hit: bool) -> None:
        self.con.execute("INSERT OR IGNORE INTO signal_outcomes VALUES(?,?,?,?,?)",
                         (signal_id, result, r, closed_at.isoformat(), int(tp1_hit)))
        self.con.commit()

    def open_signals(self) -> list[sqlite3.Row]:
        q = f"""SELECT s.* FROM signals s WHERE NOT EXISTS (
                  SELECT 1 FROM signal_events e WHERE e.signal_id=s.signal_id
                  AND e.event IN ({','.join('?' * len(TERMINAL))}))"""
        return self.con.execute(q, TERMINAL).fetchall()

    def events(self, signal_id: str) -> list[sqlite3.Row]:
        return self.con.execute("SELECT * FROM signal_events WHERE signal_id=? ORDER BY id", (signal_id,)).fetchall()

    def has_event(self, signal_id: str, event: str) -> bool:
        return self.con.execute("SELECT 1 FROM signal_events WHERE signal_id=? AND event=?", (signal_id, event)).fetchone() is not None

    # ---- misc logs
    def log_ai(self, signal_id: str, provider: str, prompt: str, response: str) -> None:
        self.con.execute("INSERT INTO ai_analysis_logs(signal_id,provider,prompt,response,created_at) VALUES(?,?,?,?,?)",
                         (signal_id, provider, prompt, response, pd.Timestamp.now(tz="UTC").isoformat()))
        self.con.commit()

    def save_backtest(self, model: str, style: str, label: str, params: Any, metrics: dict, trades: list[dict]) -> int:
        cur = self.con.execute("INSERT INTO backtest_runs(created_at,model,style,data_label,params_json,metrics_json) VALUES(?,?,?,?,?,?)",
                               (pd.Timestamp.now(tz="UTC").isoformat(), model, style, label, json.dumps(params, default=str),
                                json.dumps(metrics, default=str)))
        rid = cur.lastrowid
        self.con.executemany("INSERT INTO backtest_trades VALUES(?,?)", [(rid, json.dumps(t, default=str)) for t in trades])
        self.con.commit()
        return int(rid)

    def save_params(self, version: str, params: Any, approved_by: str | None = None) -> None:
        self.con.execute("INSERT OR IGNORE INTO strategy_params VALUES(?,?,?,?)",
                         (version, json.dumps(params, default=str), pd.Timestamp.now(tz="UTC").isoformat(), approved_by))
        self.con.commit()

    # ---- performance
    def outcomes_df(self, since: pd.Timestamp | None = None) -> pd.DataFrame:
        q = "SELECT s.model,s.style,s.timeframe,s.setup,s.grade,s.direction,o.result,o.r_multiple,o.closed_at FROM signal_outcomes o JOIN signals s USING(signal_id)"
        df = pd.read_sql_query(q, self.con)
        if since is not None and not df.empty:
            df = df[pd.to_datetime(df["closed_at"]) >= since]
        return df
