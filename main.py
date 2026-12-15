#!/usr/bin/env python
"""Gold BBMA Intelligence - SIGNAL-ONLY CLI. No command can place an order."""
from __future__ import annotations

import argparse
import dataclasses
import faulthandler
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

import pandas as pd

from gbi.config.settings import load_config, load_env_file
from gbi.core import Timeframe
from gbi.data.sources import CSVSource, resample_ohlcv, synthetic_xauusd, validate_ohlcv
from gbi.monitoring.logging_setup import setup_logging


def _raw_frames(args, cfg):
    tfs = {Timeframe.parse(t) for t in [cfg.scalping.base_tf, cfg.intraday.base_tf, *cfg.scalping.bias_tfs, *cfg.intraday.bias_tfs]}
    if args.data_dir:
        raw = {}
        for tf in tfs:
            d = pd.read_csv(Path(args.data_dir) / f"mt5_{tf.value}.csv")
            d["time"] = pd.to_datetime(d["time"], utc=True)
            raw[tf] = validate_ohlcv(d.set_index("time"))
        return raw, f"MT5 broker export ({Path(args.data_dir).name}/mt5_*.csv)", False
    if args.csv:
        src = CSVSource(args.csv, Timeframe.parse(args.csv_tf), cfg.costs.csv_spread_point)
        return {tf: src.candles(tf) for tf in tfs}, f"CSV {Path(args.csv).name}", False
    base = synthetic_xauusd(args.bars, args.seed)
    raw = {tf: (base if tf == Timeframe.M5 else resample_ohlcv(base, tf)) for tf in tfs if tf.minutes >= 5}
    return raw, f"SYNTHETIC seed={args.seed} bars={args.bars}", True


def _hist_news(args, cfg):
    """Historical calendar for backtests, only when --news-csv is given."""
    if not args.news_csv:
        return None
    from gbi.news_filter.calendar import NewsFilter
    return NewsFilter(cfg.news, events=NewsFilter.load_csv(args.news_csv))


log = logging.getLogger("gbi.main")


def _mt5_source(cfg):
    from gbi.data.sources import MT5Source
    return MT5Source(cfg.instrument, cfg.mt5_server_clock, os.environ.get("GBI_MT5_PATH", ""))


def main(argv: list[str] | None = None) -> int:
    if sys.stdout is None:  # pythonw (scheduled auto-start) has no console
        Path("logs").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open("logs/scanner.out", "a", buffering=1, encoding="utf-8")
    p = argparse.ArgumentParser(prog="gbi", description=__doc__)
    p.add_argument("--config", default="config/default.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("compare", "backtest", "research"):
        s = sub.add_parser(name)
        s.add_argument("--csv"); s.add_argument("--csv-tf", default="M5")
        s.add_argument("--bars", type=int, default=40000); s.add_argument("--seed", type=int, default=7)
        s.add_argument("--out", default="reports/comparison_report.md")
        s.add_argument("--models", help="comma-separated, overrides the config (e.g. A_BBMA,D_ASIA)")
        s.add_argument("--data-dir", help="folder with mt5_<TF>.csv files written by `export`")
        s.add_argument("--news-csv", help="historical calendar (time_utc,title,currency,impact) for backtest blackouts")
        if name == "research":
            s.add_argument("--out-dir", default="reports")
    ex = sub.add_parser("export", help="save MT5 candle history to CSV (read-only)")
    ex.add_argument("--dir", default="data"); ex.add_argument("--bars", type=int, default=99998)
    sc = sub.add_parser("scan", help="live scan (MT5 read-only market data)")
    sc.add_argument("--loop", action="store_true"); sc.add_argument("--interval", type=int, default=30)
    sc.add_argument("--csv", help="replay mode: use a CSV instead of MT5"); sc.add_argument("--csv-tf", default="M5")
    sc.add_argument("--models", help="comma-separated, overrides the config")
    sc.add_argument("--styles", help="SCALPING,INTRADAY (overrides the config)")
    sc.add_argument("--record", help="comma-separated models recorded and tracked but never sent to Telegram")
    sc.add_argument("--paper", action="store_true", help="label every Telegram signal as an unproven test")
    op = sub.add_parser("optimise", help="walk-forward re-optimisation (report only)")
    op.add_argument("--model", required=True); op.add_argument("--style", default="SCALPING")
    op.add_argument("--data-dir"); op.add_argument("--csv"); op.add_argument("--csv-tf", default="M5")
    op.add_argument("--bars", type=int, default=40000); op.add_argument("--seed", type=int, default=7)
    op.add_argument("--out", default="reports/walkforward.md")
    op.add_argument("--by-regime", action="store_true", help="choose parameters per market regime inside each window")
    op.add_argument("--train-days", type=float); op.add_argument("--test-days", type=float)
    op.add_argument("--news-csv", help="historical calendar for backtest blackouts")
    sub.add_parser("drift", help="compare live results with the last backtest")
    sub.add_parser("news-update", help="download the economic calendar now and show what is coming")
    sub.add_parser("signals", help="list open signals")
    cx = sub.add_parser("cancel", help="cancel an open signal"); cx.add_argument("id"); cx.add_argument("--note", default="cancelled by owner")
    cx.add_argument("--no-notify", action="store_true", help="do not send the Telegram notice")
    up = sub.add_parser("update", help="move the stop/targets of an open signal (history is kept)")
    up.add_argument("id"); up.add_argument("--reason", required=True)
    up.add_argument("--sl", type=float); up.add_argument("--tp1", type=float); up.add_argument("--tp2", type=float)
    up.add_argument("--allow-widen", action="store_true", help="permit moving the stop away from entry (recorded)")
    up.add_argument("--no-notify", action="store_true")
    nt = sub.add_parser("note", help="attach an update to a signal"); nt.add_argument("id"); nt.add_argument("text")
    sub.add_parser("telegram-setup", help="list chat ids that wrote to your bot")
    sub.add_parser("telegram-test", help="send one test message")
    sub.add_parser("dashboard"); sub.add_parser("init-db")
    sm = sub.add_parser("summary"); sm.add_argument("--period", choices=["daily", "weekly"], default="daily"); sm.add_argument("--send", action="store_true")
    fr = sub.add_parser("forward-report", help="weekly report of the recorded models (A_BBMA, A_BBMA_OA, H_DONCHIAN, I_LDN_NY) from the recorder database (read-only)")
    fr.add_argument("--db", default="data/forward_oa/gbi.db")
    fr.add_argument("--send", action="store_true", help="send it to Telegram")
    fr.add_argument("--env-file", help="where the Telegram token and chat id live, if not ./.env")
    args = p.parse_args(argv)

    if args.cmd == "forward-report":  # before anything that could open a database for writing
        from gbi.monitoring import forward
        from gbi.telegram.notifier import TelegramNotifier
        if args.env_file:
            load_env_file(args.env_file)
        load_env_file()
        notifier = TelegramNotifier() if args.send else None
        return forward.run(args.db, load_config(args.config).report_timezone, args.send, notifier)

    load_env_file()
    cfg = load_config(args.config)
    setup_logging()
    from gbi.database.db import Database
    if args.cmd == "export":
        src = _mt5_source(cfg)
        out = Path(args.dir)
        out.mkdir(parents=True, exist_ok=True)
        for name in sorted({cfg.scalping.base_tf, cfg.intraday.base_tf, *cfg.scalping.bias_tfs, *cfg.intraday.bias_tfs}):
            df = src.candles(Timeframe.parse(name), args.bars)
            df.rename_axis("time").to_csv(out / f"mt5_{name}.csv")
            print(f"{name}: {len(df)} bars {df.index[0]:%Y-%m-%d} -> {df.index[-1]:%Y-%m-%d} (UTC)")
        src.close()
        return 0
    if args.cmd == "drift":
        from gbi.monitoring.drift import drift_lines, grade_lines
        db = Database(cfg.db_path)
        print("\n".join(drift_lines(db) + grade_lines(db)) or "no closed live trades yet")
        return 0
    if args.cmd == "optimise":
        from gbi.core import Style
        from gbi.research_engine.walkforward import render, walk_forward_optimise
        raw, label, _ = _raw_frames(args, cfg)
        spans = dict(train=pd.Timedelta(days=args.train_days) if args.train_days else None,
                     test=pd.Timedelta(days=args.test_days) if args.test_days else None, news=_hist_news(args, cfg))
        if args.by_regime:
            from gbi.research_engine.regime_wf import regime_walk_forward, render as render_regime
            body = render_regime(regime_walk_forward(raw, cfg, args.model, Style(args.style), **spans))
        else:
            body = render(walk_forward_optimise(raw, cfg, args.model, Style(args.style), **spans))
        text = body + f"\n\nData: {label}\n"
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
        print(text)
        return 0
    if args.cmd == "news-update":
        from gbi.news_filter import provider
        from gbi.news_filter.calendar import NewsFilter
        if cfg.news.provider == "file":
            print(f"this copy only reads {cfg.news.calendar_path}; run news-update in the copy that downloads it")
            return 1
        if not provider.refresh(cfg.news.calendar_path):
            print("calendar download failed")
            return 1
        f = NewsFilter(cfg.news)
        now = pd.Timestamp.now(tz="UTC")
        for _, e in f.events[f.events["time_utc"] >= now].iterrows():
            if f._relevant(e["title"], e["currency"], e["impact"]):
                print(f"{e['time_utc'].tz_convert(cfg.report_timezone):%a %d/%m %H:%M}  {e['title']}")
        return 0
    if args.cmd in ("signals", "cancel", "note", "update"):
        from gbi.signal_engine import manage
        from gbi.telegram.notifier import TelegramNotifier
        db = Database(cfg.db_path)
        if args.cmd == "signals":
            print(manage.list_open(db, cfg.report_timezone))
            return 0
        now = pd.Timestamp.now(tz="UTC")
        if args.cmd == "update":
            ok, message = manage.update_levels(db, TelegramNotifier(tz=cfg.report_timezone), args.id, args.reason, now, args.sl, args.tp1,
                                               args.tp2, args.allow_widen, notify=not args.no_notify)
        elif args.cmd == "cancel":
            ok, message = manage.add_owner_event(db, TelegramNotifier(tz=cfg.report_timezone), args.id, "CANCELLED", args.note, now,
                                                 notify=not args.no_notify)
        else:
            ok, message = manage.add_owner_event(db, TelegramNotifier(tz=cfg.report_timezone), args.id, "UPDATED", args.text, now)
        print(message)
        return 0 if ok else 1
    if args.cmd in ("telegram-setup", "telegram-test"):
        from gbi.telegram.notifier import TelegramNotifier, recent_chats
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        if not token:
            print("Put TELEGRAM_BOT_TOKEN in .env first (get it from @BotFather).")
            return 1
        if args.cmd == "telegram-test":
            ok = TelegramNotifier().send("Gold signal bot: test message OK")
            print("sent" if ok else "NOT sent - check TELEGRAM_CHAT_ID and that you pressed Start in the bot chat")
            return 0 if ok else 1
        try:
            chats = recent_chats(token)
        except Exception as exc:  # never print the error text: it can contain the token
            print(f"Telegram request failed ({type(exc).__name__}) - check the token")
            return 1
        for chat_id, name in chats:
            print(f"TELEGRAM_CHAT_ID={chat_id}   ({name})")
        if not chats:
            print("No messages yet: open your bot in Telegram, press Start, send 'hi', then run this again.")
        return 0
    if args.cmd == "init-db":
        Database(cfg.db_path); print(f"database ready: {cfg.db_path}"); return 0
    if args.cmd == "dashboard":
        from gbi.monitoring.dashboard import render_dashboard
        print(render_dashboard(Database(cfg.db_path))); return 0
    if args.cmd == "summary":
        from gbi.reports.summary import build_report, current_period
        from gbi.telegram.notifier import TelegramNotifier
        first, last = current_period(args.period, pd.Timestamp.now(tz="UTC"))
        text = build_report(Database(cfg.db_path), first, last, cfg.report_timezone)
        print(text)
        if args.send:
            TelegramNotifier().send(text)
        return 0
    if args.cmd in ("compare", "backtest", "research"):
        from gbi.research_engine.compare import run_comparison
        from gbi.research_engine.report import write_report
        if args.models:
            cfg.enabled_models = args.models.split(",")
        raw, label, synth = _raw_frames(args, cfg)
        res = run_comparison(raw, cfg, label, news=_hist_news(args, cfg))
        out = args.out
        if args.cmd == "research":  # dated, so earlier research is kept
            out = Path(args.out_dir) / f"research_{pd.Timestamp.now(tz='UTC'):%Y%m%d}.md"
        path = write_report(res, out, synth)
        if not synth:  # baseline for the live-vs-backtest monitor
            db = Database(cfg.db_path)
            settings = dataclasses.asdict(cfg)
            version = "p-" + hashlib.sha1(json.dumps(settings, sort_keys=True, default=str).encode()).hexdigest()[:10]
            db.save_params(version, settings)  # which settings produced this baseline
            for cell in res.cells:
                db.save_backtest(cell.model, cell.style, label, {"params_version": version}, cell.seg["test"],
                                 cell.trades_all.to_dict("records"))
        for style, rec in res.recommendation.items():
            print(f"{style}: {rec}")
        if args.cmd == "research":
            from gbi.monitoring.drift import drift_lines, grade_lines
            db = Database(cfg.db_path)
            lines = drift_lines(db) + grade_lines(db) or ["no closed live trades yet"]
            with open(path, "a", encoding="utf-8") as f:
                f.write("\n\n## Live results against this research\n\n" + "\n".join(f"- {x}" for x in lines) + "\n")
        print(f"report: {path}")
        return 0
    if args.cmd == "scan":
        from gbi.news_filter.calendar import NewsFilter
        from gbi.signal_engine.scanner import Scanner
        from gbi.telegram.notifier import TelegramNotifier
        from gbi.ai_analyst.analyst import build_analyst
        from gbi.monitoring import health
        service = args.loop and not args.csv  # the unattended mode: one copy only, with alerts and a hang guard
        heartbeat = Path(cfg.db_path).with_name("heartbeat.txt")
        if service:
            lock = health.single_instance(heartbeat.with_name("scanner.lock"))
            if lock is None:
                print("another scanner is already running - not starting a second one")
                return 1
            Path("logs").mkdir(exist_ok=True)
            hang_log = open("logs/hang.log", "a")
        if args.models:
            cfg.enabled_models = args.models.split(",")
        if args.styles:
            cfg.enabled_styles = args.styles.split(",")
        banner = "UJIAN SAHAJA - strategi belum proven, jangan trade duit sebenar" if args.paper else ""
        news = NewsFilter(cfg.news)
        notifier = TelegramNotifier(banner=banner, tz=cfg.report_timezone)
        monitor = health.HealthMonitor(lambda text: notifier.send(text))
        if service:
            notifier.send(health.start_message(heartbeat, pd.Timestamp.now(tz="UTC")))
        if args.csv:
            src = CSVSource(args.csv, Timeframe.parse(args.csv_tf))
        else:
            while True:
                try:
                    src = _mt5_source(cfg)
                    break
                except Exception as exc:  # e.g. MT5 still starting after a reboot
                    if not args.loop:
                        raise
                    log.error("MT5 not ready (%s: %s) - retrying", type(exc).__name__, exc)
                    monitor.failed(pd.Timestamp.now(tz="UTC"), f"MT5: {exc}")
                    time.sleep(args.interval)
        from gbi.reports.summary import export_csv, send_due_reports
        db = Database(cfg.db_path)
        journal_csv = Path(cfg.db_path).with_name("trades.csv")
        record = tuple(args.record.split(",")) if args.record else ()
        scanner = Scanner(cfg, src, db, notifier, news, build_analyst(),
                          stale_after_bars=None if args.csv else 3, record_only=record)
        # fetch first: a fresh folder has no calendar file yet and would otherwise be reported inactive
        if not args.csv and news.refresh_if_due(pd.Timestamp.now(tz="UTC")):
            print("news calendar updated")
        if not news.check(pd.Timestamp.now(tz="UTC")).active:
            print("WARNING: news filter INACTIVE (no calendar) - news risk is NOT being checked", file=sys.stderr)
        print(f"scanning {','.join(scanner.strategies)} / {','.join(cfg.enabled_styles)} - signal only, no orders")
        if record:
            print(f"record only (never sent): {','.join(record)}")
        print(f"telegram: {'ON' if notifier.live else 'OFF (signals are only recorded; fill in .env)'}")
        while True:
            if service:  # a cycle stuck for 10 minutes kills the process; auto-start brings it back
                faulthandler.dump_traceback_later(600, exit=True, file=hang_log)
            if not args.csv and news.refresh_if_due(pd.Timestamp.now(tz="UTC")):
                print("news calendar updated")
            if not scanner.notifier.live:  # token added while running
                load_env_file()
                scanner.notifier = TelegramNotifier(banner=banner, tz=cfg.report_timezone)
                if scanner.notifier.live:
                    print("telegram: ON")
                    scanner.notifier.send("Gold signal scanner connected (record-only test mode).")
                    notifier = scanner.notifier
            try:
                for line in scanner.run_once():
                    print(f"{pd.Timestamp.now(tz='UTC'):%H:%M:%S}Z {line}")
                if not args.csv:  # reports follow the real clock, not replayed history
                    for line in send_due_reports(db, scanner.notifier, pd.Timestamp.now(tz="UTC"), cfg.report_timezone):
                        print(line)
                try:
                    export_csv(db, journal_csv, cfg.report_timezone)
                except PermissionError:
                    pass  # open in Excel; written again on the next cycle
                if service:
                    monitor.ok(pd.Timestamp.now(tz="UTC"), scanner.last_close)
            except Exception as exc:
                if not args.loop:
                    raise
                log.error("scan failed (%s: %s) - retrying", type(exc).__name__, exc)
                monitor.failed(pd.Timestamp.now(tz="UTC"), f"{type(exc).__name__}: {exc}")
                if hasattr(src, "reconnect"):
                    src.reconnect()
            if not args.loop:
                return 0
            if service:
                heartbeat.write_text(pd.Timestamp.now(tz="UTC").isoformat())
            sys.stdout.flush()
            time.sleep(args.interval)
    return 1


if __name__ == "__main__":
    sys.exit(main())
