#!/usr/bin/env python
"""Gold BBMA Intelligence - SIGNAL-ONLY CLI. No command can place an order."""
from __future__ import annotations

import argparse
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
        src = CSVSource(args.csv, Timeframe.parse(args.csv_tf))
        return {tf: src.candles(tf) for tf in tfs}, f"CSV {Path(args.csv).name}", False
    base = synthetic_xauusd(args.bars, args.seed)
    raw = {tf: (base if tf == Timeframe.M5 else resample_ohlcv(base, tf)) for tf in tfs if tf.minutes >= 5}
    return raw, f"SYNTHETIC seed={args.seed} bars={args.bars}", True


log = logging.getLogger("gbi.main")


def _mt5_source(cfg):
    from gbi.data.sources import MT5Source
    return MT5Source(cfg.instrument, cfg.mt5_server_clock, os.environ.get("GBI_MT5_PATH", ""))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gbi", description=__doc__)
    p.add_argument("--config", default="config/default.toml")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("compare", "backtest"):
        s = sub.add_parser(name)
        s.add_argument("--csv"); s.add_argument("--csv-tf", default="M5")
        s.add_argument("--bars", type=int, default=40000); s.add_argument("--seed", type=int, default=7)
        s.add_argument("--out", default="reports/comparison_report.md")
        s.add_argument("--models", help="comma-separated, overrides the config (e.g. A_BBMA,D_ASIA)")
        s.add_argument("--data-dir", help="folder with mt5_<TF>.csv files written by `export`")
    ex = sub.add_parser("export", help="save MT5 candle history to CSV (read-only)")
    ex.add_argument("--dir", default="data"); ex.add_argument("--bars", type=int, default=99998)
    sc = sub.add_parser("scan", help="live scan (MT5 read-only market data)")
    sc.add_argument("--loop", action="store_true"); sc.add_argument("--interval", type=int, default=30)
    sc.add_argument("--csv", help="replay mode: use a CSV instead of MT5"); sc.add_argument("--csv-tf", default="M5")
    sc.add_argument("--models", help="comma-separated, overrides the config")
    sc.add_argument("--styles", help="SCALPING,INTRADAY (overrides the config)")
    sc.add_argument("--paper", action="store_true", help="label every Telegram signal as an unproven test")
    sub.add_parser("telegram-setup", help="list chat ids that wrote to your bot")
    sub.add_parser("telegram-test", help="send one test message")
    sub.add_parser("dashboard"); sub.add_parser("init-db")
    sm = sub.add_parser("summary"); sm.add_argument("--period", choices=["daily", "weekly"], default="daily"); sm.add_argument("--send", action="store_true")
    args = p.parse_args(argv)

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
    if args.cmd in ("compare", "backtest"):
        from gbi.research_engine.compare import run_comparison
        from gbi.research_engine.report import write_report
        if args.models:
            cfg.enabled_models = args.models.split(",")
        raw, label, synth = _raw_frames(args, cfg)
        res = run_comparison(raw, cfg, label)
        path = write_report(res, args.out, synth)
        for style, rec in res.recommendation.items():
            print(f"{style}: {rec}")
        print(f"report: {path}")
        return 0
    if args.cmd == "scan":
        from gbi.news_filter.calendar import NewsFilter
        from gbi.signal_engine.scanner import Scanner
        from gbi.telegram.notifier import TelegramNotifier
        from gbi.ai_analyst.analyst import build_analyst
        if args.csv:
            src = CSVSource(args.csv, Timeframe.parse(args.csv_tf))
        else:
            src = _mt5_source(cfg)
        if args.models:
            cfg.enabled_models = args.models.split(",")
        if args.styles:
            cfg.enabled_styles = args.styles.split(",")
        banner = "UJIAN SAHAJA - strategi belum proven, jangan trade duit sebenar" if args.paper else ""
        news = NewsFilter(cfg.news)
        notifier = TelegramNotifier(banner=banner)
        from gbi.reports.summary import export_csv, send_due_reports
        db = Database(cfg.db_path)
        journal_csv = Path(cfg.db_path).with_name("trades.csv")
        scanner = Scanner(cfg, src, db, notifier, news, build_analyst(),
                          stale_after_bars=None if args.csv else 3)
        if not news.check(pd.Timestamp.now(tz="UTC")).active:
            print("WARNING: news filter INACTIVE (no calendar) - news risk is NOT being checked", file=sys.stderr)
        print(f"scanning {','.join(cfg.enabled_models)} / {','.join(cfg.enabled_styles)} - signal only, no orders")
        print(f"telegram: {'ON' if notifier.live else 'OFF (signals are only recorded; fill in .env)'}")
        while True:
            if not scanner.notifier.live:  # token added while running
                load_env_file()
                scanner.notifier = TelegramNotifier(banner=banner)
                if scanner.notifier.live:
                    print("telegram: ON")
                    scanner.notifier.send("Gold signal scanner connected (record-only test mode).")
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
            except Exception as exc:
                if not args.loop:
                    raise
                log.error("scan failed (%s: %s) - retrying", type(exc).__name__, exc)
                if hasattr(src, "reconnect"):
                    src.reconnect()
            if not args.loop:
                return 0
            sys.stdout.flush()
            time.sleep(args.interval)
    return 1


if __name__ == "__main__":
    sys.exit(main())
