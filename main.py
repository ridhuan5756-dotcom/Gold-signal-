#!/usr/bin/env python
"""Gold BBMA Intelligence - SIGNAL-ONLY CLI. No command can place an order."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

from gbi.config.settings import load_config, load_env_file
from gbi.core import Timeframe
from gbi.data.sources import CSVSource, resample_ohlcv, synthetic_xauusd
from gbi.monitoring.logging_setup import setup_logging


def _raw_frames(args, cfg):
    tfs = {Timeframe.parse(t) for t in [cfg.scalping.base_tf, cfg.intraday.base_tf, *cfg.scalping.bias_tfs, *cfg.intraday.bias_tfs]}
    if args.csv:
        src = CSVSource(args.csv, Timeframe.parse(args.csv_tf), cfg.costs.spread_point)
        return {tf: src.candles(tf) for tf in tfs}, f"CSV {Path(args.csv).name}", False
    base = synthetic_xauusd(args.bars, args.seed)
    raw = {tf: (base if tf == Timeframe.M5 else resample_ohlcv(base, tf)) for tf in tfs if tf.minutes >= 5}
    return raw, f"SYNTHETIC seed={args.seed} bars={args.bars}", True


def _hist_news(args, cfg):
    if not getattr(args, "news_csv", None):
        return None
    from gbi.news_filter.calendar import NewsFilter, calendar_from_csv
    return NewsFilter(cfg.news, calendar=calendar_from_csv(args.news_csv))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gbi", description=__doc__)
    p.add_argument("--config", default="config/default.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("compare", "backtest"):
        s = sub.add_parser(name)
        s.add_argument("--csv"); s.add_argument("--csv-tf", default="M5")
        s.add_argument("--bars", type=int, default=40000); s.add_argument("--seed", type=int, default=7)
        s.add_argument("--out", default="reports/comparison_report.md")
        s.add_argument("--news-csv", help="historical calendar CSV (time_utc,title,currency,impact) for blackout in backtests")
    wf = sub.add_parser("walkforward", help="walk-forward re-optimisation (research report only; never changes config)")
    wf.add_argument("--csv"); wf.add_argument("--csv-tf", default="M5")
    wf.add_argument("--bars", type=int, default=40000); wf.add_argument("--seed", type=int, default=7)
    wf.add_argument("--model", default="A_BBMA"); wf.add_argument("--style", default="INTRADAY")
    wf.add_argument("--grid", help='JSON, e.g. {"bbma.mhv_window":[6,10],"levels.sl_atr_buffer":[0.15,0.25]}')
    wf.add_argument("--by-regime", action="store_true", help="choose parameters per market regime inside each window")
    wf.add_argument("--train-days", type=float); wf.add_argument("--test-days", type=float)
    wf.add_argument("--out", default="reports/walkforward_report.md")
    wf.add_argument("--news-csv", help="historical calendar CSV for blackout in backtests")
    sc = sub.add_parser("scan", help="live scan (MT5 read-only market data)")
    sc.add_argument("--loop", action="store_true"); sc.add_argument("--interval", type=int, default=30)
    sc.add_argument("--csv", help="replay mode: use a CSV instead of MT5"); sc.add_argument("--csv-tf", default="M5")
    sub.add_parser("dashboard"); sub.add_parser("init-db")
    rs = sub.add_parser("research", help="repeatable research job: compare models, write dated report, store baselines")
    rs.add_argument("--csv"); rs.add_argument("--csv-tf", default="M5"); rs.add_argument("--bars", type=int, default=40000)
    rs.add_argument("--seed", type=int, default=7); rs.add_argument("--news-csv"); rs.add_argument("--out-dir", default="reports")
    dr = sub.add_parser("drift", help="compare live signal results with the stored research baseline")
    dr.add_argument("--min-live", type=int, default=20)
    sub.add_parser("signals", help="list open (not yet closed) signals")
    up = sub.add_parser("update", help="revise stop/targets of an open signal (appends revisions; history never edited)")
    up.add_argument("signal_id"); up.add_argument("--reason", required=True)
    up.add_argument("--sl", type=float); up.add_argument("--tp1", type=float); up.add_argument("--tp2", type=float)
    up.add_argument("--allow-widen", action="store_true", help="permit moving the stop AWAY from entry (recorded in the note)")
    up.add_argument("--no-notify", action="store_true")
    cn = sub.add_parser("cancel", help="cancel an open signal (appends a CANCELLED event; history is never edited)")
    cn.add_argument("signal_id", help="full id or unique prefix (>=4 hex chars)")
    cn.add_argument("--reason", required=True, help="why the signal is cancelled (shown to subscribers)")
    cn.add_argument("--no-notify", action="store_true", help="do not send the Telegram cancellation notice")
    sm = sub.add_parser("summary"); sm.add_argument("--period", choices=["daily", "weekly"], default="daily"); sm.add_argument("--send", action="store_true")
    args = p.parse_args(argv)

    load_env_file()
    cfg = load_config(args.config)
    setup_logging()
    from gbi.database.db import Database
    if args.cmd == "init-db":
        Database(cfg.db_path); print(f"database ready: {cfg.db_path}"); return 0
    if args.cmd == "drift":
        from gbi.monitoring.drift import render_drift
        print(render_drift(Database(cfg.db_path), args.min_live)); return 0
    if args.cmd == "research":
        from gbi.monitoring.drift import render_drift
        from gbi.research_engine.compare import run_comparison
        from gbi.research_engine.persist import save_comparison
        from gbi.research_engine.report import write_report
        raw, label, synth = _raw_frames(args, cfg)
        res = run_comparison(raw, cfg, label, news=_hist_news(args, cfg))
        out = write_report(res, Path(args.out_dir) / f"research_{pd.Timestamp.now(tz='UTC'):%Y%m%d}.md", synth)
        db = Database(cfg.db_path)
        ver = save_comparison(db, res, cfg, synth)
        with open(out, "a") as f:
            f.write("\n\n## Live monitoring snapshot\n\n```\n" + render_drift(db) + "\n```\n")
        for style, rec in res.recommendation.items():
            print(f"{style}: {rec}")
        print(f"report: {out}  params_version: {ver}  (baselines stored; nothing applied to production)")
        return 0
    if args.cmd == "signals":
        from gbi.signal_engine.admin import list_open
        lines = list_open(Database(cfg.db_path))
        print("\n".join(lines) if lines else "no open signals")
        return 0
    if args.cmd == "update":
        from gbi.signal_engine.admin import SignalAdminError, update_signal
        from gbi.telegram.notifier import TelegramNotifier
        try:
            res = update_signal(Database(cfg.db_path), TelegramNotifier(), args.signal_id, args.reason, args.sl, args.tp1,
                                args.tp2, args.allow_widen, notify=not args.no_notify)
        except SignalAdminError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        sent = "Telegram notice sent" if res.notified else ("notice not sent (no Telegram configured)" if not args.no_notify else "notice skipped")
        print(f"updated {res.signal_id}: {'; '.join(res.changes) or 'comment only'}; RR to TP2 now {res.rr_now:.2f}; {sent}")
        return 0
    if args.cmd == "cancel":
        from gbi.signal_engine.admin import SignalAdminError, cancel_signal
        from gbi.telegram.notifier import TelegramNotifier
        notifier = TelegramNotifier()
        try:
            res = cancel_signal(Database(cfg.db_path), notifier, args.signal_id, args.reason, notify=not args.no_notify)
        except SignalAdminError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        sent = "Telegram notice sent" if res.notified else ("notice not sent (no Telegram configured)" if not args.no_notify else "notice skipped")
        print(f"cancelled {res.signal_id}: {res.summary}; {sent}")
        return 0
    if args.cmd == "dashboard":
        from gbi.monitoring.dashboard import render_dashboard
        print(render_dashboard(Database(cfg.db_path))); return 0
    if args.cmd == "summary":
        from gbi.reports.summary import daily_summary, weekly_report
        from gbi.telegram.notifier import TelegramNotifier
        text = daily_summary(Database(cfg.db_path)) if args.period == "daily" else weekly_report(Database(cfg.db_path))
        print(text)
        if args.send:
            TelegramNotifier().send(text)
        return 0
    if args.cmd in ("compare", "backtest"):
        from gbi.research_engine.compare import run_comparison
        from gbi.research_engine.report import write_report
        raw, label, synth = _raw_frames(args, cfg)
        res = run_comparison(raw, cfg, label, news=_hist_news(args, cfg))
        path = write_report(res, args.out, synth)
        for style, rec in res.recommendation.items():
            print(f"{style}: {rec}")
        print(f"report: {path}")
        return 0
    if args.cmd == "walkforward":
        import json
        from gbi.core import Style
        from gbi.research_engine.walkforward import render_markdown, walk_forward_optimise
        from gbi.research_engine.regime_wf import regime_walk_forward, render_markdown as render_regime
        raw, label, synth = _raw_frames(args, cfg)
        if args.by_regime:
            r = regime_walk_forward(raw, cfg, args.model, Style(args.style.upper()), json.loads(args.grid) if args.grid else None,
                                    pd.Timedelta(days=args.train_days) if args.train_days else None,
                                    pd.Timedelta(days=args.test_days) if args.test_days else None, news=_hist_news(args, cfg))
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(render_regime(r, label, synth))
            print(f"{r.model}/{r.style} (regime-conditional): {r.verdict}\nreport: {args.out}")
            return 0
        r = walk_forward_optimise(raw, cfg, args.model, Style(args.style.upper()), json.loads(args.grid) if args.grid else None,
                                  pd.Timedelta(days=args.train_days) if args.train_days else None,
                                  pd.Timedelta(days=args.test_days) if args.test_days else None, news=_hist_news(args, cfg))
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(render_markdown(r, label, synth))
        print(f"{r.model}/{r.style}: {r.verdict}\nreport: {args.out}")
        return 0
    if args.cmd == "scan":
        from gbi.news_filter.calendar import build_news_filter
        from gbi.signal_engine.scanner import Scanner
        from gbi.telegram.notifier import TelegramNotifier
        from gbi.ai_analyst.analyst import build_analyst
        if args.csv:
            src = CSVSource(args.csv, Timeframe.parse(args.csv_tf), cfg.costs.spread_point)
        else:
            from gbi.data.sources import MT5Source
            src = MT5Source(cfg.instrument)
        news = build_news_filter(cfg.news)
        scanner = Scanner(cfg, src, Database(cfg.db_path), TelegramNotifier(), news, build_analyst())
        st = news.check(pd.Timestamp.now(tz="UTC"))
        print(f"news filter: {st.message}", file=sys.stderr)
        if not st.active:
            print("WARNING: news filter INACTIVE - news risk is NOT being checked", file=sys.stderr)
        while True:
            for line in scanner.run_once():
                print(line)
            if not args.loop:
                return 0
            time.sleep(args.interval)
    return 1


if __name__ == "__main__":
    sys.exit(main())
