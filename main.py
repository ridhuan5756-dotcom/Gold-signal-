#!/usr/bin/env python
"""Gold BBMA Intelligence - SIGNAL-ONLY CLI. No command can place an order."""
from __future__ import annotations

import argparse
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
        s.add_argument("--data-dir", help="folder with mt5_<TF>.csv files written by `export`")
    ex = sub.add_parser("export", help="save MT5 candle history to CSV (read-only)")
    ex.add_argument("--dir", default="data"); ex.add_argument("--bars", type=int, default=99998)
    sc = sub.add_parser("scan", help="live scan (MT5 read-only market data)")
    sc.add_argument("--loop", action="store_true"); sc.add_argument("--interval", type=int, default=30)
    sc.add_argument("--csv", help="replay mode: use a CSV instead of MT5"); sc.add_argument("--csv-tf", default="M5")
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
    if args.cmd == "init-db":
        Database(cfg.db_path); print(f"database ready: {cfg.db_path}"); return 0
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
        news = NewsFilter(cfg.news)
        scanner = Scanner(cfg, src, Database(cfg.db_path), TelegramNotifier(), news, build_analyst())
        if not news.check(pd.Timestamp.now(tz="UTC")).active:
            print("WARNING: news filter INACTIVE (no calendar) - news risk is NOT being checked", file=sys.stderr)
        while True:
            for line in scanner.run_once():
                print(line)
            if not args.loop:
                return 0
            time.sleep(args.interval)
    return 1


if __name__ == "__main__":
    sys.exit(main())
