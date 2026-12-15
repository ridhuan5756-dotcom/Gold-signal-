"""Profile repo_v1 must reproduce the pre-oa_sop signals bar for bar.

The golden file was recorded from commit 9bf72b8, before any oa_sop code existed:
    python -m tests.test_repo_v1_parity          # re-record only when repo_v1 is MEANT to change
"""
import json
from pathlib import Path

from gbi.backtesting.engine import WARMUP, run_backtest
from gbi.config.settings import load_config
from gbi.core import Style, Timeframe
from gbi.data.sources import resample_ohlcv, synthetic_xauusd
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.models import build_strategy
from gbi.signal_engine.pipeline import prepare_frames

GOLDEN = Path(__file__).parent / "data" / "repo_v1_golden.json"


def collect() -> dict:
    cfg = load_config("config/default.toml")
    m5 = synthetic_xauusd(24000, seed=11)
    frames = prepare_frames({tf: (m5 if tf == Timeframe.M5 else resample_ohlcv(m5, tf))
                             for tf in (Timeframe.M5, Timeframe.M15, Timeframe.H1, Timeframe.H4)}, cfg)
    out = {}
    for style_name in ("SCALPING", "INTRADAY"):
        style = resolve_style(cfg, Style(style_name))
        base = frames[style.base_tf]
        for name in ("A_BBMA", "B_HYBRID"):
            strat = build_strategy(name, cfg)
            ctx = MarketContext(frames, instrument=cfg.instrument, spread=cfg.costs.spread)
            signals = []
            for i in range(WARMUP, len(base.df)):
                ctx.now = base.df.index[i] + style.base_tf.delta
                s = strat.evaluate(ctx, style)
                if s is not None:
                    signals.append([str(s.created_at), s.direction.value, s.setup, round(s.entry, 6),
                                    round(s.stop_loss, 6), round(s.tp1, 6), round(s.tp2, 6), s.confidence,
                                    list(s.reasons)])
            trades = [[str(t.signal_time), str(t.exit_time), t.direction, t.setup, t.exit_reason, round(t.r, 6)]
                      for t in run_backtest(build_strategy(name, cfg), style, frames, cfg)]
            out[f"{name}/{style_name}"] = {"signals": signals, "trades": trades}
    return out


def test_repo_v1_is_unchanged():
    want = json.loads(GOLDEN.read_text())
    got = json.loads(json.dumps(collect()))
    assert sum(len(v["signals"]) for v in want.values()) > 50, "golden file must actually exercise the rules"
    for key in want:
        assert got[key]["signals"] == want[key]["signals"], f"signals differ: {key}"
        assert got[key]["trades"] == want[key]["trades"], f"trades differ: {key}"


if __name__ == "__main__":
    GOLDEN.parent.mkdir(exist_ok=True)
    data = collect()
    GOLDEN.write_text(json.dumps(data, separators=(",", ":")))
    print({k: (len(v["signals"]), len(v["trades"])) for k, v in data.items()})
