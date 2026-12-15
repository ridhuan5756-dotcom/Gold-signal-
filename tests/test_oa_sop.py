"""One test per definition of profile oa_sop, on hand-made candles with fixed indicator lines.

Unless a test says otherwise: bands 90 / 103 / 110, MA5 High/Low 101 / 99, MA10 High/Low 102 / 98, EMA50 100.
A bar is (open, close) or a dict of the columns it changes.
"""
import dataclasses

import numpy as np
import pandas as pd
import pytest

from gbi.backtesting import engine
from gbi.bbma_engine.oa_sop import NAMES, detect_oa
from gbi.config.settings import load_config
from gbi.core import Direction, Style, Timeframe
from gbi.risk_management.manager import RiskManager
from gbi.signal_engine import scanner
from gbi.signal_engine.base import resolve_style
from gbi.signal_engine.context import MarketContext
from gbi.signal_engine.lifecycle import TradeState, open_trade, step, trade_rules
from gbi.signal_engine.models import build_strategy, model_a_oa
from gbi.signal_engine.scanner import Scanner
from tests.test_scanner_e2e import Replay

LINES = dict(bb_up=110.0, bb_mid=103.0, bb_lo=90.0, ma5h=101.0, ma5l=99.0, ma10h=102.0, ma10l=98.0,
             ma50=100.0, atr=2.0)
QUIET = (100.0, 100.0)
EXTREME = dict(open=106.0, close=108.0, ma5h=111.0, ma10h=105.0, ma5l=103.0, ma10l=102.0)
UP = dict(ma5h=111.0, ma10h=105.0, ma5l=103.0, ma10l=102.0)  # MA5 High still outside the band


def frame(bars, freq="5min", **lines):
    rows = []
    for b in bars:
        b = dict(zip(("open", "close"), b)) if isinstance(b, tuple) else dict(b)
        row = {**LINES, **lines, **b}
        row.setdefault("high", max(row["open"], row["close"]) + 0.5)
        row.setdefault("low", min(row["open"], row["close"]) - 0.5)
        rows.append(row)
    return pd.DataFrame(rows, index=pd.date_range("2026-01-05", periods=len(rows), freq=freq, tz="UTC"))


def events(bars, oa=None, freq="5min", **lines):
    cfg = load_config("config/default.toml", {"bbma": {"oa": oa or {}}}).bbma
    return detect_oa(frame(bars, freq, **lines), cfg)


def at(d, name, side="sell"):
    return list(np.flatnonzero(d[f"oa_{name}_{side}"].to_numpy()))


# ---------------------------------------------------------------- events
def test_extreme_is_the_ma5_outside_the_band_not_a_wick():
    d = events([QUIET] * 3 + [dict(open=106, close=108, high=115)] + [EXTREME])
    assert at(d, "extreme") == [4]
    assert at(d, "magic_extreme") == []
    assert at(d, "csm") == [] and at(d, "csm", "buy") == []  # the high pierced, no close did


def test_magic_extreme_needs_both_mas_outside():
    d = events([QUIET] * 3 + [dict(open=106, close=108, ma5h=112, ma10h=111)])
    assert at(d, "magic_extreme") == [3]


def test_extreme_then_reverse_then_retest():
    d = events([QUIET] * 5 + [EXTREME, {**UP, "open": 108, "close": 106}, {**UP, "open": 106, "close": 107}])
    assert at(d, "reverse") == [6]
    assert at(d, "retest") == [7]
    assert at(d, "extreme_entry") == [7]
    assert d["oa_stop_sell"].iloc[7] == pytest.approx(108.5)  # high of the reverse candle


def test_extreme_is_invalid_while_momentum_is_active():
    d = events([QUIET] * 5 + [EXTREME, {**UP, "open": 108, "close": 106}, {**UP, "open": 106, "close": 112},
                              {**UP, "open": 112, "close": 107}])
    assert at(d, "extreme_entry") == []  # the momentum candle cancelled the waiting reverse candle


MHV_START = [QUIET] * 5 + [EXTREME, {**UP, "open": 108, "close": 106}, {**UP, "open": 106, "close": 107},
                           dict(open=107, close=103, ma5h=104)]


def test_mhv_new_push_without_close_outside_then_reverse_and_retest():
    d = events(MHV_START + [dict(open=103, close=108, high=111, ma5h=104),  # wick through the band: allowed
                            dict(open=108, close=106, ma5h=104), dict(open=106, close=107, ma5h=104)])
    assert at(d, "mhv") == [10]
    assert at(d, "mhv_entry") == [11]


def test_push_that_closes_outside_is_not_mhv():
    d = events(MHV_START + [dict(open=103, close=111, ma5h=104), dict(open=111, close=106, ma5h=104),
                            dict(open=106, close=107, ma5h=104)])
    assert at(d, "mhv") == [] and at(d, "mhv_entry") == []


def test_mhv_require_csa_waits_for_the_direction_candle():
    tail = [dict(open=103, close=108, ma5h=104), dict(open=108, close=106, ma5h=104),
            dict(open=106, close=97), dict(open=97, close=99)]
    assert at(events(MHV_START + tail), "mhv_entry") == []
    d = events(MHV_START + tail, oa={"mhv_require_csa": True})
    assert at(d, "csa") == [11]
    assert at(d, "mhv_entry") == [12]


def test_csa_closes_past_ma5_and_ma10_once_per_swing():
    d = events([QUIET, dict(open=100, close=99.5, low=90), (100, 98.5), (100, 96), (96, 99), (99, 96),
                (96, 104), (104, 96)], bb_mid=95.0)
    assert at(d, "csa") == [3, 7]  # bar 1 only wicked through; bar 5 is the same swing
    assert at(d, "csak") == []     # never closed past mid-BB


def test_csak_is_the_first_close_past_ma5_ma10_and_mid_bb():
    d = events([QUIET, (100, 96), (96, 94), (94, 93)], bb_mid=95.0)
    assert at(d, "csa") == [1]
    assert at(d, "csak") == [2]


def test_csak_alone_never_enters():
    d = events([QUIET] * 3 + [(100, 96)] + [(96, 95)] * 5)
    assert at(d, "csak") == [3]
    assert not any(at(d, k) for k in ("reentry_entry", "mhv_entry", "extreme_entry", "momentum_entry"))


def test_csm_is_a_close_outside_the_band_not_a_wick():
    d = events([QUIET, dict(open=95, close=92, low=85), (92, 89)])
    assert at(d, "csm") == [2]


def test_zzl_is_a_trend_state():
    assert at(events([QUIET] * 3, ma50=120.0), "zzl") == [0, 1, 2]
    assert at(events([QUIET] * 3, ma50=100.0), "zzl") == []  # mid-BB is above EMA50
    assert at(events([(100, 103)], ma50=120.0), "zzl") == []  # closed above MA5/MA10 High


# ---------------------------------------------------------------- reentry
# CSAK at 5, new low at 6, pullback 7-8, zone at 9, second candle 10
PULLBACK = [QUIET] * 5 + [(100, 96), (96, 94), (94, 96), (96, 98), (98, 101.5), (101.5, 101)]


def test_reentry_second_candle_after_min_pullback_and_full_setup_only_first():
    again = [(101, 93), (93, 96), (96, 98), (98, 101.5), (101.5, 101)]
    d = events(PULLBACK + again)
    assert at(d, "reentry_entry") == [10, 15]
    assert at(d, "reentry_full") == [10]
    assert at(d, "reentry_midbb") == [10, 15]
    assert d["oa_stop_sell"].iloc[10] == pytest.approx(102.0)


def test_reentry_entry_candle_first_retest():
    assert at(events(PULLBACK, oa={"reentry_entry_candle": "first_retest"}), "reentry_entry") == [9]


def test_reentry_min_pullback_is_3_bars_and_2_from_daily():
    early = [QUIET] * 5 + [(100, 96), (96, 94), (94, 101.5), (101.5, 101.5), (101.5, 101)]
    assert at(events(early), "reentry_entry") == []  # zone reached 1 and 2 bars after the low
    assert at(events(early[:8] + [(101.5, 101.5), (101.5, 101)]), "reentry_entry") == []
    daily = [QUIET] * 5 + [(100, 96), (96, 94), (94, 98), (98, 101.5), (101.5, 101)]
    assert at(events(daily), "reentry_entry") == []
    assert at(events(daily, freq="1D"), "reentry_entry") == [9]


def test_reentry_void_after_a_close_through_the_mas():
    broken = PULLBACK[:9] + [(98, 103), (103, 101.5), (101.5, 101)]
    assert at(events(broken), "reentry_entry") == []


@pytest.mark.parametrize("prereq, csak_only, with_csm", [("csak", True, True), ("csm", False, True),
                                                         ("either", True, True), ("both", False, True)])
def test_reentry_prerequisite(prereq, csak_only, with_csm):
    with_momentum = PULLBACK[:6] + [(96, 89)] + PULLBACK[7:]
    oa = {"reentry_prereq": prereq}
    assert bool(at(events(PULLBACK, oa=oa), "reentry_entry")) is csak_only
    assert bool(at(events(with_momentum, oa=oa), "reentry_entry")) is with_csm


def test_reentry_zone_choices():
    assert at(events(PULLBACK, oa={"reentry_zone": "ma5_ma10_midbb"}, bb_mid=106.0), "reentry_entry") == []
    assert at(events(PULLBACK, oa={"reentry_zone": "ma5_ma10"}, bb_mid=106.0), "reentry_entry") == [10]
    low_mid = PULLBACK[:9] + [(98, 97.5), (97.5, 97.5)]
    assert at(events(low_mid, bb_mid=97.0), "reentry_entry") == []
    assert at(events(low_mid, oa={"reentry_zone": "midbb_only"}, bb_mid=97.0), "reentry_entry") == [10]


def test_reentry_only_in_zzl():
    oa = {"reentry_only_in_zzl": True}
    assert at(events(PULLBACK, oa=oa), "reentry_entry") == []
    assert at(events(PULLBACK, oa=oa, ma50=120.0), "reentry_entry") == [10]


# ---------------------------------------------------------------- momentum, flat band, mirroring
def test_momentum_entry_needs_an_expanding_band():
    steady = [QUIET] * 6 + [(95, 87)]
    widening = [QUIET] * 6 + [dict(open=95, close=87, bb_lo=88)]
    assert at(events(steady), "momentum_entry") == []
    assert at(events(steady, oa={"momentum_needs_expansion": False}), "momentum_entry") == [6]
    assert at(events(widening), "momentum_entry") == [6]


def test_flat_band_is_measured_against_atr():
    d = events(PULLBACK, atr=15.0)  # width 20 < 2 x 15
    assert d["oa_flat"].all() and at(d, "reentry_entry") == []
    assert not events(PULLBACK)["oa_flat"].any()


def test_buy_is_the_exact_mirror_of_sell():
    bars = PULLBACK + [(101, 93), (93, 89)] + MHV_START[5:]
    sell = events(bars)
    s = frame(bars)
    m = pd.DataFrame(index=s.index)
    for a, b in (("open", "open"), ("close", "close"), ("high", "low"), ("low", "high"), ("bb_up", "bb_lo"),
                 ("bb_lo", "bb_up"), ("bb_mid", "bb_mid"), ("ma5h", "ma5l"), ("ma5l", "ma5h"),
                 ("ma10h", "ma10l"), ("ma10l", "ma10h"), ("ma50", "ma50")):
        m[a] = 200 - s[b]
    m["atr"] = s["atr"]
    buy = detect_oa(m, load_config("config/default.toml").bbma)
    for name in NAMES:
        assert at(buy, name, "buy") == at(sell, name, "sell"), name
    np.testing.assert_allclose(buy["oa_stop_buy"], 200 - sell["oa_stop_sell"])


def test_events_never_look_ahead(frames, cfg):
    d = frames[Timeframe.M5].df
    cols = [c for c in d.columns if c.startswith("oa_")]
    part = detect_oa(d.drop(columns=cols).iloc[:4000], cfg.bbma)
    pd.testing.assert_frame_equal(part[cols], d[cols].iloc[:4000])


# ---------------------------------------------------------------- exits
def bar(high, low, close=None, **lines):
    return {"open": (high + low) / 2, "high": high, "low": low, "close": close or (high + low) / 2, **LINES, **lines}


def long_trade():
    return TradeState(Direction.BUY, 100.0, 95.0, 101.0, 101.0)


@pytest.mark.parametrize("rule, prev, candle, closed_at, tp1", [
    ("opp_ma5_touch", dict(ma5h=103), bar(103.5, 99.8), 103, True),
    ("opp_ma5_ma10", dict(ma5h=103, ma10h=104), bar(103.5, 99.8), None, True),
    ("opp_ma5_ma10", dict(ma5h=103, ma10h=104), bar(104.5, 99.8), 104, True),
    ("mid_bb_cap", dict(ma5h=103, ma10h=104, bb_mid=103.5), bar(103.7, 99.8), 103.5, True),
    ("mid_bb", dict(bb_mid=103), bar(102.9, 99.8), None, False),
    ("mid_bb", dict(bb_mid=103), bar(103.1, 99.8), 103, True),
])
def test_moving_targets(rule, prev, candle, closed_at, tp1, cfg):
    st = long_trade()
    step(st, rule, candle, {**LINES, **prev}, cfg.costs)
    assert st.tp1_hit is tp1
    assert st.closed is (closed_at is not None)
    if closed_at is not None:
        assert st.exit_price == pytest.approx(closed_at)


def test_hold_while_outside_rides_until_a_close_back_inside(cfg):
    st, prev = long_trade(), {**LINES, "bb_mid": 101.0, "bb_up": 104.0}
    step(st, "hold_while_outside", bar(106, 100, close=105, bb_up=104), prev, cfg.costs)
    assert not st.closed and st.tp1_hit and st.riding
    step(st, "hold_while_outside", bar(108, 104.5, close=107, bb_up=106), prev, cfg.costs)
    assert not st.closed
    step(st, "hold_while_outside", bar(107, 103, close=104, bb_up=106), prev, cfg.costs)
    assert st.closed and st.exit_price == 104


def test_stop_still_wins_on_a_moving_target_trade(cfg):
    st = long_trade()
    assert step(st, "opp_ma5_touch", bar(103.5, 94), {**LINES, "ma5h": 103}, cfg.costs) == ["SL"]


def test_rr_filter_and_exit_rule_come_from_the_setup_name(cfg):
    assert trade_rules("EXTREME", cfg) == ("", cfg.risk.min_rr)  # repo_v1 untouched
    assert trade_rules("OA-EXTREME", cfg) == ("opp_ma5_touch", 1.0)
    assert trade_rules("BBMA-OA-MHV+SMC", cfg) == ("mid_bb", 1.0)
    assert trade_rules("OA-REENTRY", cfg) == ("", cfg.risk.min_rr)
    strict = load_config("config/default.toml", {"bbma": {"oa": {"extreme_rr_filter": True}}})
    assert trade_rules("OA-MAGIC-EXTREME", strict) == ("opp_ma5_touch", strict.risk.min_rr)


class FixedRow:
    """Just enough of a context row to build one signal: every window repeats the current value."""
    close_time = pd.Timestamp("2026-01-05 10:05", tz="UTC")

    def __init__(self, values):
        self.values = values

    def __getitem__(self, key):
        return self.values[key]

    def window(self, key, n):
        return np.array([self.values[key]] * n)


@pytest.mark.parametrize("setup,target,magic", [("extreme", "ma5l", False), ("extreme", "ma5l", True),
                                                 ("mhv", "bb_mid", False)])
def test_extreme_and_mhv_need_rr_1_while_their_filter_is_off(setup, target, magic, cfg, monkeypatch):
    strategy = build_strategy("A_BBMA_OA", cfg)
    monkeypatch.setattr(strategy, "_direction", lambda *a: (True, 20, "aligned"))
    style = resolve_style(cfg, Style.SCALPING)
    # SELL at 100, highest high 104: the stop sits 0.25 ATR above it
    risk = 104.0 + cfg.levels.sl_atr_buffer * 2.0 - 100.0

    def build(rr):
        values = dict(close=100.0, high=104.0, low=99.5, atr=2.0, ma5h=101.0, ma10h=102.0, ma5l=99.0, ma10l=98.0,
                      bb_up=110.0, bb_mid=97.0, bb_lo=80.0, atr_ratio=1.0, er=0.3, bb_mid_slope=0.0,
                      oa_stop_sell=np.nan, oa_magic_extreme_sell=magic, oa_zzl_sell=False, oa_reentry_midbb_sell=False)
        values[target] = 100.0 - rr * risk
        ctx = type("Ctx", (), {"instrument": "XAUUSD"})()
        return strategy._build(ctx, style, FixedRow(values), Direction.SELL, setup)

    assert build(0.9) is None and "RR 0.90 below minimum 1.00" in strategy.last_reject
    sig = build(1.0)
    assert sig is not None and sig.rr == pytest.approx(1.0)

    # the same floor in the risk check and at the fill (live scanner and backtest both use these)
    _, floor = trade_rules(sig.setup, cfg)
    free = dataclasses.replace(cfg.costs, spread=0.0, slippage=0.0)
    for rr, ok in ((0.9, False), (1.0, True)):
        dec = RiskManager(cfg.risk).check(dataclasses.replace(sig, rr=rr), sig.created_at, None, None, None, floor)
        assert dec.allowed is ok
        fill = open_trade(Direction.SELL, 100.0, sig.stop_loss, sig.tp1, 100.0 - rr * risk, free, floor)
        assert (fill is not None) is ok


def test_scanner_backtest_and_model_share_trade_rules():
    assert engine.trade_rules is scanner.trade_rules is model_a_oa.trade_rules is trade_rules


# ---------------------------------------------------------------- strategy, config, scanner
def run(frames, name, overrides=None, style="SCALPING", start=600, stop=6000):
    cfg = load_config("config/default.toml", overrides)
    strat, st = build_strategy(name, cfg), resolve_style(cfg, Style(style))
    ctx = MarketContext(frames, instrument=cfg.instrument, spread=cfg.costs.spread)
    out = []
    for t in frames[st.base_tf].df.index[start:stop]:
        ctx.now = t + st.base_tf.delta
        sig = strat.evaluate(ctx, st)
        if sig:
            out.append(sig)
    return out


def test_profile_switch_routes_model_a_to_the_sop_rules(frames):
    sop = run(frames, "A_BBMA_OA")
    switched = run(frames, "A_BBMA", {"bbma": {"profile": "oa_sop"}})
    assert sop and all(s.setup.startswith("OA-") for s in sop)
    assert [(s.created_at, s.setup, s.stop_loss) for s in switched] == [(s.created_at, s.setup, s.stop_loss) for s in sop]
    assert {s.model for s in switched} == {"A_BBMA"}
    assert all(not s.setup.startswith("OA-") for s in run(frames, "A_BBMA"))


def test_sl_mode_reverse_candle(frames):
    a = {(s.created_at, s.setup): s.stop_loss for s in run(frames, "A_BBMA_OA")}
    b = {(s.created_at, s.setup): s.stop_loss for s in run(frames, "A_BBMA_OA", {"bbma": {"oa": {"sl_mode": "reverse_candle"}}})}
    both = set(a) & set(b)
    assert both and any(a[k] != b[k] for k in both)


def test_htf_zone_ltf_trigger_mode_needs_a_higher_timeframe_zone(frames):
    sigs = run(frames, "A_BBMA_OA", {"bbma": {"oa": {"mtf_mode": "htf_zone_ltf_trigger"}}})
    assert sigs
    assert all("reentry zone" in s.htf_bias or "ZZL" in s.htf_bias for s in sigs)
    assert {s.setup for s in sigs} <= {"OA-EXTREME", "OA-MAGIC-EXTREME", "OA-MHV", "OA-TRIGGER"}


def test_momentum_entry_is_off_by_default(frames):
    assert not any(s.setup == "OA-MOMENTUM" for s in run(frames, "A_BBMA_OA"))
    assert any(s.setup == "OA-MOMENTUM" for s in run(frames, "A_BBMA_OA", {"bbma": {"oa": {"momentum_entry": True}}}))


@pytest.mark.parametrize("bad", [{"profile": "oa"}, {"oa": {"extreme_tp": "rr2"}}, {"oa": {"entry_setups": ["momentum"]}}])
def test_unknown_config_values_are_rejected(bad):
    with pytest.raises(ValueError):
        load_config("config/default.toml", {"bbma": bad})


def test_default_profile_is_repo_v1(cfg):
    assert cfg.bbma.profile == "repo_v1"


class Recorder:
    live = True

    def __init__(self):
        self.sent = []

    def signal(self, sig):
        self.sent.append(sig.model)

    def event(self, signal_id, *a):
        self.sent.append(signal_id)


def test_record_only_model_is_stored_and_tracked_but_never_sent(m5, frames):
    from gbi.database.db import Database
    from gbi.news_filter.calendar import NewsFilter
    cfg = load_config("config/default.toml", {"risk": {"max_daily_signals": 50, "max_consecutive_losses": 50,
                                                       "max_daily_loss_r": 99}})
    cfg.enabled_models, cfg.enabled_styles = [], ["SCALPING"]
    src, db, n = Replay(m5), Database(), Recorder()
    sc = Scanner(cfg, src, db, n, NewsFilter(cfg.news), bars=900, record_only=("A_BBMA_OA",))
    for sig in run(frames, "A_BBMA_OA", start=1500)[:3]:  # replay only around moments that do signal
        pos = m5.index.searchsorted(sig.created_at)
        for upto in range(pos - 2, pos + 70, 2):
            src.upto = upto
            sc.run_once()
    assert db.con.execute("SELECT COUNT(*) FROM signals WHERE model='A_BBMA_OA'").fetchone()[0] > 0
    assert db.con.execute("SELECT COUNT(*) FROM signal_outcomes").fetchone()[0] > 0
    assert n.sent == []
