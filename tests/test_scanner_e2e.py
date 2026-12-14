import pandas as pd

from gbi.config.settings import load_config
from gbi.core import Timeframe
from gbi.data.sources import DataSource, resample_ohlcv
from gbi.database.db import Database
from gbi.news_filter.calendar import NewsFilter
from gbi.signal_engine.scanner import Scanner
from gbi.telegram.notifier import TelegramNotifier


class Replay(DataSource):
    """Replays history up to a movable 'now' (closed bars only) - same interface as live MT5."""

    def __init__(self, m5):
        self.m5, self.upto = m5, len(m5)

    def candles(self, tf, count):
        d = self.m5.iloc[: self.upto]
        d = d if tf == Timeframe.M5 else resample_ohlcv(d, tf)
        return d.iloc[-count:]

    def spread(self):
        return 0.3


def test_scanner_replay_persists_notifies_and_tracks(m5):
    cfg = load_config("config/default.toml", {"risk": {"max_daily_signals": 50, "max_consecutive_losses": 50, "max_daily_loss_r": 99}})
    src, db, n = Replay(m5), Database(), TelegramNotifier(sender=None)
    sc = Scanner(cfg, src, db, n, NewsFilter(cfg.news), bars=900)
    lines = []
    for upto in range(3000, 7000, 12):  # advance the "clock" bar by bar
        src.upto = upto
        lines += sc.run_once()
    sigs = [l for l in lines if l.startswith("SIGNAL")]
    assert sigs, "expected at least one signal on the synthetic replay"
    total = db.con.execute("SELECT COUNT(*) FROM signals").fetchone()[0]
    assert total == len(sigs) == sum("GOLD BBMA INTELLIGENCE" in o and "TP" not in o[:30] for o in n.outbox if o.startswith("<b>GOLD"))
    assert all("NEWS FILTER INACTIVE" in r["news_status"] for r in db.con.execute("SELECT news_status FROM signals"))
    assert db.con.execute("SELECT COUNT(*) FROM ai_analysis_logs").fetchone()[0] == total
    assert db.con.execute("SELECT COUNT(*) FROM signal_outcomes").fetchone()[0] >= 1
