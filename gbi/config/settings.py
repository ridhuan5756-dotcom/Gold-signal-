"""Typed configuration. All strategy parameters are configurable; nothing is hard-wired.

Defaults for BBMA are ASSUMPTIONS (see docs/BBMA_RULES.md) and must be reviewed by the owner.
"""
from __future__ import annotations

import dataclasses
import os
import tomllib
import typing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


_CHOICES = {
    "extreme_tp": ("opp_ma5_touch", "opp_ma5_ma10", "mid_bb_cap"),
    "mhv_exit": ("mid_bb", "hold_while_outside"),
    "reentry_prereq": ("csak", "csm", "either", "both"),
    "reentry_zone": ("ma5_ma10", "ma5_ma10_midbb", "midbb_only"),
    "reentry_entry_candle": ("first_retest", "second"),
    "mtf_mode": ("bias", "htf_zone_ltf_trigger"),
    "sl_mode": ("bar5_atr", "reverse_candle"),
}


@dataclass
class OASopConfig:
    """Switches of profile oa_sop (docs/BBMA_RULES.md says which values are documented and which assumed)."""
    entry_setups: list[str] = field(default_factory=lambda: ["reentry", "mhv", "extreme"])
    extreme_tp: str = "opp_ma5_touch"
    extreme_rr_filter: bool = False
    mhv_require_csa: bool = False
    mhv_exit: str = "mid_bb"
    mhv_rr_filter: bool = False
    unfiltered_min_rr: float = 1.0  # minimum RR of Extreme / MHV while their rr_filter is off
    reentry_prereq: str = "either"
    reentry_zone: str = "ma5_ma10"
    reentry_entry_candle: str = "second"
    reentry_min_pullback: int = 3
    reentry_min_pullback_htf: int = 2  # D1 and above
    reentry_only_in_zzl: bool = False
    momentum_entry: bool = False
    momentum_needs_expansion: bool = True
    mtf_mode: str = "bias"
    sl_mode: str = "bar5_atr"
    flat_band_atr: float = 2.0  # band width below this many ATR = flat
    # thresholds no source states
    reverse_window: int = 3
    retest_window: int = 5
    mhv_push_frac: float = 0.5  # a "new push" closes at least this far from mid-BB to the outer band
    confluence_tol_atr: float = 0.5
    expansion_bars: int = 3

    def __post_init__(self) -> None:
        for name, allowed in _CHOICES.items():
            if getattr(self, name) not in allowed:
                raise ValueError(f"bbma.oa.{name} must be one of {allowed}, not {getattr(self, name)!r}")
        unknown = set(self.entry_setups) - {"reentry", "mhv", "extreme"}
        if unknown:
            raise ValueError(f"bbma.oa.entry_setups: unknown {sorted(unknown)} (momentum is switched by momentum_entry)")


@dataclass
class BBMAConfig:
    profile: str = "repo_v1"  # "repo_v1" (the original rules) | "oa_sop" (documented SOP)
    oa: OASopConfig = field(default_factory=OASopConfig)
    bb_period: int = 20
    bb_dev: float = 2.0
    ma_fast_period: int = 5  # MA5 high/low
    ma_fast_type: str = "lwma"  # sma | ema | lwma | smma
    ma_slow_period: int = 10  # MA10 high/low
    ma_slow_type: str = "lwma"
    ma50_period: int = 50
    ma50_type: str = "ema"
    atr_period: int = 14
    expansion_lookback: int = 20
    bias_slope_bars: int = 5
    # setup rules
    extreme_require_ma10: bool = False
    mhv_window: int = 10
    reentry_window: int = 30
    touch_tol_atr: float = 0.15
    momentum_body_atr: float = 0.5
    csak_veto: bool = False  # UNVERIFIED rule; off by default
    csak_veto_window: int = 3
    entry_setups: list[str] = field(default_factory=lambda: ["mhv", "reentry"])
    require_htf_alignment: bool = True

    def __post_init__(self) -> None:
        if self.profile not in ("repo_v1", "oa_sop"):
            raise ValueError(f"bbma.profile must be repo_v1 or oa_sop, not {self.profile!r}")


@dataclass
class SMCConfig:
    pivot_left: int = 3
    pivot_right: int = 3
    eq_tol_atr: float = 0.10
    sweep_window: int = 10
    # Model B confirmation requirements
    b_require_structure: bool = True
    b_require_location: bool = True
    b_require_sweep: bool = False
    b_location_threshold: float = 0.5  # premium/discount split of the swing range
    # Model C
    c_htf_alignment: str = "not_opposing"  # off | not_opposing | aligned
    c_allow_bos_entry: bool = False
    c_max_rr: float = 4.0


@dataclass
class LevelsConfig:
    sl_lookback: int = 5
    sl_atr_buffer: float = 0.25
    min_sl_atr: float = 0.5
    max_sl_atr: float = 4.0
    tp1_r: float = 1.0
    min_rr: float = 2.0


@dataclass
class StyleConfig:
    base_tf: str = "M15"
    bias_tfs: list[str] = field(default_factory=lambda: ["H1", "H4"])
    max_hold_bars: int = 96
    expiry_bars: int = 3


@dataclass
class RiskConfig:
    risk_pct_per_signal: float = 1.0
    min_rr: float = 2.0
    max_daily_signals: int = 5
    max_consecutive_losses: int = 3
    max_daily_loss_r: float = 3.0
    max_spread: float = 0.60  # price units (USD) for XAUUSD
    max_spread_atr_frac: float = 0.35
    min_atr_ratio: float = 0.5
    max_atr_ratio: float = 3.0
    min_confidence: float = 50.0


@dataclass
class CostConfig:
    # price value of one unit in a --csv `spread` column: 1.0 = already a price (what `export` writes), 0.01 = MT5 points
    csv_spread_point: float = 1.0
    spread: float = 0.30  # USD per ounce, applied identically to all models
    slippage: float = 0.05
    bar_spread_mult: float = 1.0  # scales the recorded per-bar spread, when the data has one


@dataclass
class NewsConfig:
    enabled: bool = True
    calendar_path: str = ""
    provider: str = "none"  # "forexfactory" downloads the weekly calendar into calendar_path
    refresh_hours: float = 6.0
    blackout_before_min: int = 30
    blackout_after_min: int = 30
    keywords: list[str] = field(default_factory=lambda: [
        "CPI", "PCE", "NFP", "Non-Farm", "FOMC", "Fed", "Federal Reserve", "Powell",
        "Unemployment", "GDP", "Interest Rate"])


@dataclass
class ResearchConfig:
    train_frac: float = 0.5
    val_frac: float = 0.2  # remainder = untouched test
    min_trades: int = 30
    alpha: float = 0.05
    bootstrap_n: int = 5000
    seed: int = 42


@dataclass
class AppConfig:
    instrument: str = "XAUUSD"
    db_path: str = "data/gbi.db"
    report_timezone: str = "Asia/Kuala_Lumpur"  # clock shown in reports and data/trades.csv
    mt5_server_clock: str = "NY+7"  # MT5 bar times use the broker server clock: "NY+7" or "UTC+<hours>"
    bbma: BBMAConfig = field(default_factory=BBMAConfig)
    smc: SMCConfig = field(default_factory=SMCConfig)
    levels: LevelsConfig = field(default_factory=LevelsConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    costs: CostConfig = field(default_factory=CostConfig)
    news: NewsConfig = field(default_factory=NewsConfig)
    research: ResearchConfig = field(default_factory=ResearchConfig)
    scalping: StyleConfig = field(default_factory=lambda: StyleConfig(
        base_tf="M5", bias_tfs=["M15", "H1"], max_hold_bars=48, expiry_bars=2))
    intraday: StyleConfig = field(default_factory=lambda: StyleConfig(
        base_tf="M15", bias_tfs=["H1", "H4"], max_hold_bars=96, expiry_bars=3))
    enabled_models: list[str] = field(default_factory=lambda: ["A_BBMA", "B_HYBRID", "C_SMC"])
    enabled_styles: list[str] = field(default_factory=lambda: ["SCALPING", "INTRADAY"])


def _build(cls: type, data: dict[str, Any]) -> Any:
    hints = typing.get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    valid = {f.name for f in dataclasses.fields(cls)}
    unknown = set(data) - valid
    if unknown:
        raise ValueError(f"Unknown config keys for {cls.__name__}: {sorted(unknown)}")
    for k, v in data.items():
        t = hints[k]
        kwargs[k] = _build(t, v) if dataclasses.is_dataclass(t) and isinstance(v, dict) else v
    return cls(**kwargs)


def load_config(path: str | Path | None = None, overrides: dict[str, Any] | None = None) -> AppConfig:
    data: dict[str, Any] = {}
    if path and Path(path).exists():
        data = tomllib.loads(Path(path).read_text())
    if overrides:
        data = _deep_merge(data, overrides)
    cfg = _build(AppConfig, data)
    env_db = os.environ.get("GBI_DB_PATH")
    if env_db:
        cfg.db_path = env_db
    shared = os.environ.get("GBI_SHARED_CALENDAR")
    if shared:  # another copy of the scanner downloads the news calendar; this one only reads it
        cfg.news.calendar_path, cfg.news.provider = shared, "file"
    return cfg


def _deep_merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def load_env_file(path: str | Path = ".env") -> None:
    """Minimal .env loader (no dependency). Never overrides real environment variables."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        v = v.strip().strip('"').strip("'")
        if v:  # an empty entry stays unset, so filling it in later is picked up on the next load
            os.environ.setdefault(k.strip(), v)
