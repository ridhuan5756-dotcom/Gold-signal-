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
from gbi.signal_engine.lifecycle import open_trade, step, time_exit, trade_rules, with_bar_spread
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames
from gbi.telegram.notifier import TelegramNotifier

log = logging.getLogger("gbi.scanner")


class Scanner:
    def __init__(self, app: AppConfig, source: DataSource, db: Database, notifier: TelegramNotifier,
                 news: NewsFilter, analyst=None, bars: int = 1500,
                 stale_after_bars: int | None = None, record_only: tuple[str, ...] = ()):
        self.app, self.source, self.db, self.notifier, self.news = app, source, db, notifier, news
        self.analyst = analyst or RuleBasedAnalyst()
        self.bars = bars
        self.stale_after_bars = stale_after_bars  # live only: no new signals from old candles
        # record-only models are stored and tracked like any other, but nothing is ever sent for them
        self.record_only = frozenset(record_only)
        self._quiet = False
        self.strategies: dict[str, Strategy] = {
            m: build_strategy(m, app) for m in dict.fromkeys([*app.enabled_models, *record_only])}
        self._last_bar: dict[Style, pd.Timestamp] = {}
        self.last_close: pd.Timestamp | None = None  # for the health monitor

    def run_once(self) -> list[str]:
        """One scan cycle. Returns human-readable log lines (signals and NO TRADE reasons)."""
        lines: list[str] = []
        for style_name in self.app.enabled_styles:
            style = resolve_style(self.app, Style(style_name))
            raw = {tf: self.source.candles(tf, self.bars) for tf in style.required_tfs}
            frames = prepare_frames(raw, self.app)
            base = frames[style.base_tf]
            last_open = base.df.index[-1]
            now = self.last_close = last_open + style.base_tf.delta
            self._track_open(frames, now)
            if self._last_bar.get(style.style) == last_open:
                continue  # already evaluated this closed bar
            self._last_bar[style.style] = last_open
            if self.stale_after_bars and pd.Timestamp.now(tz="UTC") - now > style.base_tf.delta * self.stale_after_bars:
                lines.append(f"{style_name}: last candle closed {now:%Y-%m-%d %H:%M} UTC - market closed or data stale")
                continue
            ctx = MarketContext(frames, now, self.source.spread(), self.app.instrument)
            news = self.news.check(now)
            row = ctx.at(style.base_tf)
            for m, strat in self.strategies.items():
                running = [s for s in self.db.open_signals() if s["model"] == m and s["style"] == style_name]
                if running:  # same rule as the backtester: one open trade per model x style
                    lines.append(f"NO TRADE {m}/{style_name}: signal {running[0]['signal_id']} still open")
                    continue
                sig = strat.evaluate(ctx, style)
                if sig is None:
                    lines.append(f"NO TRADE {m}/{style_name}: {strat.last_reject or 'no setup'}")
                    continue
                sig = dataclasses.replace(sig, news_status=news.message)
                rm = self._risk_state(m, style_name, now)
                dec = rm.check(sig, now, ctx.spread, row["atr"], row["atr_ratio"], trade_rules(sig.setup, self.app)[1])
                reasons = list(dec.reasons) + ([f"news {news.message}"] if news.blocked else [])
                if reasons:
                    lines.append(f"NO TRADE {m}/{style_name}: " + "; ".join(reasons))
                    continue
                if not self.db.insert_signal(sig):
                    continue
                text = self.analyst.analyze(sig)
                self.db.log_ai(sig.signal_id, getattr(self.analyst, "name", "rule_based"), build_prompt(sig), text)
                sig = dataclasses.replace(sig, reasons=sig.reasons + (f"Analyst: {text}",))
                if m not in self.record_only:
                    self.notifier.signal(sig)
                lines.append(f"SIGNAL {m}/{style_name} {sig.direction.value} {sig.setup} @ {sig.entry:.2f} id={sig.signal_id}")
        return lines

    def _risk_state(self, model: str, style: str, now: pd.Timestamp) -> RiskManager:
        """Rebuild today's limits from the database (restart-safe)."""
        rm = RiskManager(self.app.risk)
        issued, results = self.db.day_activity(model, style, now)
        for _ in range(issued):
            rm.on_signal(now)
        for r in results:
            rm.on_outcome(now, r)
        return rm

    def _event(self, signal_id: str, event: str, price: float | None, note: str, ts: pd.Timestamp) -> None:
        self.db.add_event(signal_id, event, price, note, ts)
        if not self._quiet:
            self.notifier.event(signal_id, event, price, note, ts)

    def _track_open(self, frames, now: pd.Timestamp) -> None:
        """Resolve open signals with the backtester's rules: next-bar fill with costs, SL/TP, time exit."""
        for s in self.db.open_signals():
            self._quiet = s["model"] in self.record_only
            tf = Timeframe(s["timeframe"])
            f = frames.get(tf)
            if f is None:
                continue
            sid, created = s["signal_id"], pd.Timestamp(s["created_at"])
            if f.df.index[0] > created:
                self._event(sid, "CANCELLED", None, "price history no longer covers this signal; outcome unknown", now)
                continue
            bars = f.df[f.df.index >= created]
            if bars.empty:
                continue
            costs = ([with_bar_spread(self.app.costs, x) for x in bars["spread"]] if "spread" in bars.columns
                     else [self.app.costs] * len(bars))
            rule, min_rr = trade_rules(s["setup"], self.app)
            st = open_trade(Direction(s["direction"]), bars["open"].iloc[0], s["stop_loss"], s["tp1"], s["tp2"],
                            costs[0], min_rr)
            if st is None:
                self._event(sid, "CANCELLED", None, "entry missed: price moved too far before the next bar", now)
                continue
            if now >= pd.Timestamp(s["expires_at"]) and not any(
                    e["event"] == "UPDATED" and "entry window" in (e["note"] or "") for e in self.db.events(sid)):
                self._event(sid, "UPDATED", None, "entry window closed (signal still tracked for statistics)", now)
            st.tp1_hit = self.db.has_event(sid, "TP1")
            risk0 = st.risk  # 1R stays the ORIGINAL fill-to-stop distance, so a moved stop is scored honestly
            pending = [(pd.Timestamp(r["ts"]), r["field"], r["new_value"]) for r in self.db.revisions(sid)]
            max_hold = resolve_style(self.app, Style(s["style"])).max_hold_bars
            for held, (t, b) in enumerate(bars.iloc[:max_hold].iterrows(), start=1):
                ts = t + tf.delta
                while pending and pending[0][0] <= t:  # a revision governs bars that OPEN at/after it, never earlier
                    _, field, value = pending.pop(0)
                    setattr(st, "sl" if field == "stop_loss" else field, value)
                prev = f.df.iloc[max(f.df.index.get_loc(t) - 1, 0)] if rule else None
                for ev in step(st, rule, b, prev, costs[held - 1]):
                    price = {"TP1": st.tp1, "TP2": st.tp2, "SL": st.sl}[ev]
                    if rule and ev != "SL":  # the target moved with its line
                        price = float(st.tp1 if ev == "TP1" else st.exit_price)
                    self._event(sid, ev, price, f"{ev} reached", ts)
                if not st.closed and held == max_hold:
                    time_exit(st, b["close"], costs[held - 1])
                    self._event(sid, "TIME", float(st.exit_price), "maximum holding time reached", ts)
                if st.closed:
                    r = (st.exit_price - st.entry) * st.direction.sign / risk0
                    self.db.record_outcome(sid, st.exit_reason, float(r), ts, st.tp1_hit,
                                           float(st.entry), float(st.exit_price))
                    break
