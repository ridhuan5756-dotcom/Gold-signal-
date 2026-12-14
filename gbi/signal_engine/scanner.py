"""Live scanner: evaluate on each newly closed bar, gate, persist, analyse, notify, track outcomes.

SIGNAL ONLY. Nothing here can place an order.
"""
from __future__ import annotations

import dataclasses
import logging

import pandas as pd

from gbi.ai_analyst.analyst import RuleBasedAnalyst, build_prompt
from gbi.config.settings import AppConfig
from gbi.core import Direction, Style, Timeframe
from gbi.data.sources import DataSource
from gbi.database.db import Database
from gbi.news_filter.calendar import NewsFilter
from gbi.risk_management.manager import RiskManager
from gbi.signal_engine.base import Strategy, resolve_style
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.lifecycle import TradeState, advance
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames
from gbi.telegram.notifier import TelegramNotifier

log = logging.getLogger("gbi.scanner")


class Scanner:
    def __init__(self, app: AppConfig, source: DataSource, db: Database, notifier: TelegramNotifier,
                 news: NewsFilter, analyst=None, bars: int = 1500):
        self.app, self.source, self.db, self.notifier, self.news = app, source, db, notifier, news
        self.analyst = analyst or RuleBasedAnalyst()
        self.bars = bars
        self.strategies: dict[str, Strategy] = {m: build_strategy(m, app) for m in app.enabled_models}
        self.risk = {(m, s): RiskManager(app.risk) for m in app.enabled_models for s in app.enabled_styles}
        self._last_bar: dict[Style, pd.Timestamp] = {}

    def run_once(self) -> list[str]:
        """One scan cycle. Returns human-readable log lines (signals and NO TRADE reasons)."""
        lines: list[str] = []
        for style_name in self.app.enabled_styles:
            style = resolve_style(self.app, Style(style_name))
            raw = {tf: self.source.candles(tf, self.bars) for tf in style.required_tfs}
            frames = prepare_frames(raw, self.app)
            base = frames[style.base_tf]
            last_open = base.df.index[-1]
            now = last_open + style.base_tf.delta
            self._track_open(frames, now)
            if self._last_bar.get(style.style) == last_open:
                continue  # already evaluated this closed bar
            self._last_bar[style.style] = last_open
            ctx = MarketContext(frames, now, self.source.spread(), self.app.instrument)
            self.news.refresh(now)
            news = self.news.check(now)
            row = ctx.at(style.base_tf)
            for m, strat in self.strategies.items():
                sig = strat.evaluate(ctx, style)
                if sig is None:
                    lines.append(f"NO TRADE {m}/{style_name}: {strat.last_reject or 'no setup'}")
                    continue
                sig = dataclasses.replace(sig, news_status=news.message)
                rm = self.risk[(m, style_name)]
                dec = rm.check(sig, now, ctx.spread, row["atr"], row["atr_ratio"])
                reasons = list(dec.reasons) + ([f"news {news.message}"] if news.blocked else [])
                if reasons:
                    lines.append(f"NO TRADE {m}/{style_name}: " + "; ".join(reasons))
                    continue
                if not self.db.insert_signal(sig):
                    continue
                rm.on_signal(now)
                text = self.analyst.analyze(sig)
                self.db.log_ai(sig.signal_id, getattr(self.analyst, "name", "rule_based"), build_prompt(sig), text)
                sig = dataclasses.replace(sig, reasons=sig.reasons + (f"Analyst: {text}",))
                self.notifier.signal(sig)
                lines.append(f"SIGNAL {m}/{style_name} {sig.direction.value} {sig.setup} @ {sig.entry:.2f} id={sig.signal_id}")
        return lines

    def _track_open(self, frames, now: pd.Timestamp) -> None:
        for s in self.db.open_signals():
            tf = Timeframe(s["timeframe"])
            f = frames.get(tf)
            if f is None:
                continue
            if now >= pd.Timestamp(s["expires_at"]) and not any(
                    e["event"] == "UPDATED" and "entry window" in (e["note"] or "") for e in self.db.events(s["signal_id"])):
                note = "entry window closed (signal still tracked for statistics)"
                self.db.add_event(s["signal_id"], "UPDATED", None, note, now)
                self.notifier.event(s["signal_id"], "UPDATED", None, note, now)
            st = TradeState(Direction(s["direction"]), s["entry"], s["stop_loss"], s["tp1"], s["tp2"],
                            tp1_hit=self.db.has_event(s["signal_id"], "TP1"))
            risk0 = abs(s["entry"] - s["stop_loss"])  # 1R is always the ORIGINAL risk, so moved stops are scored honestly
            pending = [(pd.Timestamp(r["ts"]), r["field"], r["new_value"]) for r in self.db.revisions(s["signal_id"])]
            bars = f.df[f.df.index >= pd.Timestamp(s["created_at"])]
            for t, b in bars.iterrows():
                while pending and pending[0][0] <= t:  # a revision governs bars that OPEN at/after it (never retroactive)
                    _, fld, val = pending.pop(0)
                    setattr(st, {"stop_loss": "sl", "tp1": "tp1", "tp2": "tp2"}[fld], val)
                for ev in advance(st, b["high"], b["low"], self.app.costs):
                    if ev == "TP1" and self.db.has_event(s["signal_id"], "TP1"):
                        continue
                    price = {"TP1": st.tp1, "TP2": st.tp2, "SL": st.sl}[ev]
                    ts = t + tf.delta
                    self.db.add_event(s["signal_id"], ev, price, f"{ev} reached", ts)
                    self.notifier.event(s["signal_id"], ev, price, f"{ev} reached", ts)
                    if st.closed:
                        level = st.sl if st.exit_reason == "SL" else st.tp2
                        r = (level - st.entry) * st.direction.sign / risk0
                        self.db.record_outcome(s["signal_id"], st.exit_reason, r, ts, st.tp1_hit)
                if st.closed:
                    break
