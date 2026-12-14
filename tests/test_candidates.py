import pandas as pd
import pytest

from gbi.config.settings import CostConfig, LevelsConfig
from gbi.core import Direction
from gbi.indicators.sessions import add_session_columns
from gbi.signal_engine.levels import compute_levels, entry_cost
from gbi.signal_engine.lifecycle import open_trade


@pytest.mark.parametrize("direction", [Direction.BUY, Direction.SELL])
def test_floored_target_survives_entry_costs(direction):
    costs, s = CostConfig(), direction.sign
    lv, _ = compute_levels(direction, 2000.0, 2000.0 - 3 * s, 4.0, None, None, LevelsConfig(), rr_floor=True,
                           cost=entry_cost(direction, costs))
    assert open_trade(direction, 2000.0, lv.sl, lv.tp1, lv.tp2, costs, 2.0) is not None


def bars():
    idx = pd.date_range("2024-03-04 00:00", "2024-03-05 23:55", freq="5min", tz="UTC")  # GMT: London == UTC
    d = pd.DataFrame({"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1}, index=idx)
    d.loc["2024-03-05 09:00", ["high", "close"]] = [103.0, 102.0]  # breakout
    d.loc["2024-03-05 10:00", ["high", "close"]] = [103.0, 102.0]  # second one the same day
    d.loc["2024-03-05 11:00", "low"] = 95.0                        # sweep of yesterday's low
    return d


def test_session_levels_and_first_event_of_day():
    d = add_session_columns(bars())
    assert d.loc["2024-03-05 07:55", "asia_hi"] != d.loc["2024-03-05 07:55", "asia_hi"]  # not known yet
    assert d.loc["2024-03-05 08:00", "asia_hi"] == 101.0 and d.loc["2024-03-05 08:00", "pdl"] == 99.0
    assert list(d.index[d["asia_break_up"]]) == [pd.Timestamp("2024-03-05 09:00", tz="UTC")]
    assert list(d.index[d["sweep_pdl"]]) == [pd.Timestamp("2024-03-05 11:00", tz="UTC")]


def test_session_columns_do_not_depend_on_future_bars():
    full = add_session_columns(bars())
    part = add_session_columns(bars().loc[:"2024-03-05 09:30"])
    pd.testing.assert_frame_equal(part, full.loc[part.index])
