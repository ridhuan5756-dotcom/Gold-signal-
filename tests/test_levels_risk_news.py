import pandas as pd
import pytest

from gbi.config.settings import LevelsConfig, NewsConfig, RiskConfig
from gbi.core import Direction, Grade, Signal, Style, Timeframe, grade_for
from gbi.news_filter.calendar import INACTIVE_MSG, NewsFilter
from gbi.risk_management.manager import RiskManager, position_size_lots
from gbi.signal_engine.levels import compute_levels

T = pd.Timestamp("2024-03-01 12:00", tz="UTC")


def mk(rr=2.5, conf=70):
    return Signal("A_BBMA", "XAUUSD", Style.INTRADAY, Direction.SELL, "MHV", Timeframe.M15, "H1", "x", "y", 100, 101, 99, 97.5, rr,
                  conf, grade_for(conf), T, T + pd.Timedelta(hours=1))


def test_levels_sell_rr_and_ordering():
    lv, why = compute_levels(Direction.SELL, 2000.0, 2002.0, 2.0, 1998.0, 1990.0, LevelsConfig())
    assert lv and lv.sl > 2000 > lv.tp1 > lv.tp2 and lv.rr >= 2


def test_levels_reject_low_rr_and_wide_stop():
    assert compute_levels(Direction.BUY, 2000, 1999, 2.0, None, 2002, LevelsConfig())[0] is None
    assert compute_levels(Direction.BUY, 2000, 1900, 2.0, None, 2200, LevelsConfig())[0] is None


def test_rr_floor_extends_target():
    lv, _ = compute_levels(Direction.BUY, 2000, 1998, 2.0, None, 2001, LevelsConfig(), rr_floor=True)
    assert lv and lv.rr >= 2.0


def test_grades():
    assert grade_for(85) is Grade.A_PLUS and grade_for(70) is Grade.A and grade_for(55) is Grade.B and grade_for(10) is Grade.NO_TRADE


def test_risk_filters():
    rm = RiskManager(RiskConfig(max_daily_signals=1))
    assert rm.check(mk(), T, 0.3, 3.0, 1.0).allowed
    rm.on_signal(T)
    assert "daily signal cap" in " ".join(rm.check(mk(), T, 0.3, 3.0, 1.0).reasons)
    assert not RiskManager(RiskConfig()).check(mk(), T, 2.0, 3.0, 1.0).allowed       # spread
    assert not RiskManager(RiskConfig()).check(mk(), T, 0.3, 3.0, 4.0).allowed       # volatility
    assert not RiskManager(RiskConfig()).check(mk(conf=20), T, 0.3, 3.0, 1.0).allowed  # confidence


def test_consecutive_loss_breaker_cools_off_next_day():
    rm = RiskManager(RiskConfig(max_consecutive_losses=2, max_daily_loss_r=99))
    rm.on_outcome(T, -1); rm.on_outcome(T, -1)
    assert not rm.check(mk(), T, 0.3, 3.0, 1.0).allowed
    assert rm.check(mk(), T + pd.Timedelta(days=1), 0.3, 3.0, 1.0).allowed


def test_position_size():
    assert position_size_lots(10000, 1, 5.0) == 0.2


def test_news_filter_never_pretends():
    st = NewsFilter(NewsConfig()).check(T)
    assert not st.active and not st.blocked and st.message == INACTIVE_MSG


def test_news_blackout():
    ev = pd.DataFrame({"time_utc": [T + pd.Timedelta(minutes=10)], "title": ["US CPI m/m"], "currency": ["USD"], "impact": ["high"]})
    f = NewsFilter(NewsConfig(), ev)
    assert f.check(T).blocked and f.check(T).active
    assert not f.check(T - pd.Timedelta(hours=3)).blocked
